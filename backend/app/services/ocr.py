"""Local OCR adapters with confidence-based PaddleOCR recovery."""

from __future__ import annotations

import io
import json
import logging
import os
import re
import subprocess
import sys
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

TESSERACT_CONFIDENCE_THRESHOLD = 70.0
PADDLE_WORKER_TIMEOUT_SECONDS = 180
PADDLE_RESULT_MARKER = "SMARTDMS_PADDLE_RESULT="


@dataclass(frozen=True)
class OCRResult:
    text: str
    confidence: float | None
    engine: str
    review_required: bool = False


def _average_confidence(values: list[Any]) -> float | None:
    scores = []
    for value in values:
        try:
            score = float(value)
        except (TypeError, ValueError):
            continue
        if score >= 0:
            scores.append(score)
    return sum(scores) / len(scores) if scores else None


def _tesseract(image) -> OCRResult:
    import pytesseract
    from pytesseract import Output

    data = pytesseract.image_to_data(image, output_type=Output.DICT)
    words = [
        str(word).strip()
        for word in data.get("text", [])
        if str(word).strip()
    ]
    text = " ".join(words)
    return OCRResult(
        text=text,
        confidence=_average_confidence(data.get("conf", [])),
        engine="tesseract",
    )


def _paddle_via_worker(image, interpreter: str) -> OCRResult:
    """Run PaddleOCR in its own Python process and exchange PNG/JSON over stdio."""
    worker = Path(__file__).with_name("paddle_ocr_worker.py")
    if not worker.is_file():
        raise RuntimeError("PaddleOCR worker script is missing.")

    buffer = io.BytesIO()
    image.convert("RGB").save(buffer, format="PNG")
    completed = subprocess.run(
        [interpreter, str(worker)],
        input=buffer.getvalue(),
        capture_output=True,
        timeout=PADDLE_WORKER_TIMEOUT_SECONDS,
        check=False,
    )
    if completed.returncode != 0:
        detail = completed.stderr.decode("utf-8", errors="replace")[-2000:]
        raise RuntimeError(f"PaddleOCR worker exited unsuccessfully: {detail}")

    stdout = completed.stdout.decode("utf-8", errors="replace")
    payload_line = next(
        (
            line[len(PADDLE_RESULT_MARKER):]
            for line in reversed(stdout.splitlines())
            if line.startswith(PADDLE_RESULT_MARKER)
        ),
        None,
    )
    if payload_line is None:
        raise RuntimeError("PaddleOCR worker returned no result payload.")

    payload = json.loads(payload_line)
    return OCRResult(
        text=str(payload.get("text") or ""),
        confidence=(
            float(payload["confidence"])
            if payload.get("confidence") is not None else None
        ),
        engine="paddleocr",
    )


def _paddle(image) -> OCRResult:
    """Use a separate Paddle Python when configured; otherwise use this runtime."""
    interpreter = os.getenv("SMARTDMS_PADDLE_PYTHON", "").strip()
    if interpreter:
        return _paddle_via_worker(image, interpreter)

    # Backward-compatible same-process mode for deployments with Paddle installed
    # in the API environment. Windows dev can point to its isolated Python 3.13.
    import numpy as np
    from paddleocr import PaddleOCR

    engine = _paddle_engine(PaddleOCR)
    result = engine.predict(input=np.asarray(image.convert("RGB")))
    texts, scores = _paddle_payload(result)
    return OCRResult(
        text="\n".join(texts),
        confidence=_average_confidence(scores),
        engine="paddleocr",
    )


@lru_cache(maxsize=1)
def _paddle_engine(paddle_ocr_class):
    """Create PaddleOCR only when a page needs a second OCR pass."""
    try:
        return paddle_ocr_class(
            use_doc_orientation_classify=False,
            use_doc_unwarping=False,
            use_textline_orientation=False,
            device="cpu",
        )
    except TypeError:
        return paddle_ocr_class(use_angle_cls=False, use_gpu=False)


def _paddle_payload(result: Any) -> tuple[list[str], list[float]]:
    """Normalize PaddleOCR 2.x/3.x result structures."""
    texts: list[str] = []
    scores: list[float] = []

    def consume(value: Any) -> None:
        if value is None:
            return
        if hasattr(value, "json"):
            value = value.json
            if callable(value):
                value = value()
        if isinstance(value, dict):
            nested = value.get("res", value)
            if isinstance(nested, dict):
                raw_texts = nested.get("rec_texts", [])
                raw_scores = nested.get("rec_scores", [])
                texts.extend(
                    str(item).strip() for item in raw_texts if str(item).strip()
                )
                for item in raw_scores:
                    try:
                        scores.append(float(item) * 100.0)
                    except (TypeError, ValueError):
                        continue
                if texts:
                    return
            for item in value.values():
                if isinstance(item, (dict, list, tuple)):
                    consume(item)
        elif isinstance(value, (list, tuple)) or (
            not isinstance(value, (str, bytes)) and hasattr(value, "__iter__")
        ):
            for item in value:
                if (
                    isinstance(item, (list, tuple))
                    and len(item) >= 2
                    and isinstance(item[1], (list, tuple))
                    and len(item[1]) >= 2
                ):
                    text, score = item[1][0], item[1][1]
                    if str(text).strip():
                        texts.append(str(text).strip())
                        scores.append(float(score) * 100.0)
                else:
                    consume(item)

    consume(result)
    return texts, scores


def _quality_is_low(result: OCRResult) -> bool:
    if not result.text.strip():
        return True
    if result.confidence is not None and result.confidence < TESSERACT_CONFIDENCE_THRESHOLD:
        return True
    visible = max(len(result.text), 1)
    suspicious = len(re.findall(r"[�\x00-\x08]", result.text))
    return suspicious / visible > 0.01


def _result_rank(result: OCRResult) -> tuple[float, int]:
    confidence = result.confidence if result.confidence is not None else -1.0
    return confidence, len(result.text.strip())


def recognize_image(image) -> OCRResult:
    """Run Tesseract first, then PaddleOCR only when quality is insufficient."""
    first = _tesseract(image)
    if not _quality_is_low(first):
        return first

    enabled = os.getenv("SMARTDMS_PADDLE_OCR_ENABLED", "true").strip().lower()
    if enabled not in {"1", "true", "yes", "on"}:
        return OCRResult(first.text, first.confidence, first.engine, True)

    try:
        second = _paddle(image)
    except ImportError:
        logger.warning(
            "Tesseract quality is low, but PaddleOCR is not installed; "
            "keeping Tesseract output."
        )
        return OCRResult(first.text, first.confidence, first.engine, True)
    except Exception:
        logger.exception("PaddleOCR recovery failed; keeping Tesseract output.")
        return OCRResult(first.text, first.confidence, first.engine, True)

    selected = second if _result_rank(second) > _result_rank(first) else first
    return OCRResult(
        selected.text,
        selected.confidence,
        selected.engine,
        _quality_is_low(selected),
    )
