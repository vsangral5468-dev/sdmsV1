"""One-shot PaddleOCR worker for an isolated Python environment."""

from __future__ import annotations

import json
import sys

import cv2
import numpy as np
from paddleocr import PaddleOCR

MARKER = "SMARTDMS_PADDLE_RESULT="


def main() -> int:
    image_bytes = sys.stdin.buffer.read()
    image = cv2.imdecode(np.frombuffer(image_bytes, dtype=np.uint8), cv2.IMREAD_COLOR)
    if image is None:
        raise ValueError("PaddleOCR worker received an invalid image.")

    engine = PaddleOCR(
        use_doc_orientation_classify=False,
        use_doc_unwarping=False,
        use_textline_orientation=False,
        device="cpu",
    )
    results = engine.predict(input=image)
    texts: list[str] = []
    scores: list[float] = []

    for result in results:
        payload = result.json
        if callable(payload):
            payload = payload()
        if isinstance(payload, dict):
            payload = payload.get("res", payload)
        if not isinstance(payload, dict):
            continue
        texts.extend(
            str(value).strip()
            for value in payload.get("rec_texts", [])
            if str(value).strip()
        )
        for value in payload.get("rec_scores", []):
            try:
                scores.append(float(value) * 100.0)
            except (TypeError, ValueError):
                continue

    print(MARKER + json.dumps({
        "text": "\n".join(texts),
        "confidence": sum(scores) / len(scores) if scores else None,
    }))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"PaddleOCR worker failed: {type(exc).__name__}: {exc}", file=sys.stderr)
        raise SystemExit(1)
