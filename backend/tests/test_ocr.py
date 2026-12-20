from app.services import ocr


class FakeImage:
    def convert(self, _mode):
        return self


def test_good_tesseract_result_skips_paddle(monkeypatch):
    monkeypatch.setattr(
        ocr, "_tesseract",
        lambda _image: ocr.OCRResult("Readable document text", 92.0, "tesseract"),
    )
    monkeypatch.setattr(
        ocr, "_paddle",
        lambda _image: (_ for _ in ()).throw(AssertionError("Paddle should not run")),
    )

    result = ocr.recognize_image(FakeImage())

    assert result.engine == "tesseract"
    assert result.review_required is False


def test_low_tesseract_result_uses_better_paddle_result(monkeypatch):
    monkeypatch.setattr(
        ocr, "_tesseract",
        lambda _image: ocr.OCRResult("Poor text", 42.0, "tesseract"),
    )
    monkeypatch.setattr(
        ocr, "_paddle",
        lambda _image: ocr.OCRResult("Recovered text", 91.0, "paddleocr"),
    )

    result = ocr.recognize_image(FakeImage())

    assert result.engine == "paddleocr"
    assert result.text == "Recovered text"
    assert result.review_required is False


def test_unresolved_low_quality_requires_review(monkeypatch):
    monkeypatch.setattr(
        ocr, "_tesseract",
        lambda _image: ocr.OCRResult("Poor text", 42.0, "tesseract"),
    )
    monkeypatch.setattr(
        ocr, "_paddle",
        lambda _image: ocr.OCRResult("Still poor", 51.0, "paddleocr"),
    )

    result = ocr.recognize_image(FakeImage())

    assert result.engine == "paddleocr"
    assert result.review_required is True


def test_missing_paddle_keeps_tesseract_and_requires_review(monkeypatch):
    monkeypatch.setattr(
        ocr, "_tesseract",
        lambda _image: ocr.OCRResult("Poor text", 42.0, "tesseract"),
    )

    def missing_engine(_image):
        raise ImportError("PaddleOCR is not installed")

    monkeypatch.setattr(ocr, "_paddle", missing_engine)

    result = ocr.recognize_image(FakeImage())

    assert result.engine == "tesseract"
    assert result.review_required is True


def test_paddle_worker_uses_configured_python(monkeypatch):
    from PIL import Image

    calls = {}

    class Completed:
        returncode = 0
        stdout = (
            b"runtime log\n"
            + ocr.PADDLE_RESULT_MARKER.encode()
            + b'{"text":"Recovered text","confidence":99.0}\n'
        )
        stderr = b""

    def fake_run(args, **kwargs):
        calls["args"] = args
        calls["kwargs"] = kwargs
        return Completed()

    monkeypatch.setattr(ocr.subprocess, "run", fake_run)
    result = ocr._paddle_via_worker(Image.new("RGB", (20, 20), "white"), "C:/paddle/python.exe")

    assert calls["args"][0] == "C:/paddle/python.exe"
    assert calls["kwargs"]["timeout"] == ocr.PADDLE_WORKER_TIMEOUT_SECONDS
    assert calls["kwargs"]["input"].startswith(b"\x89PNG")
    assert result.text == "Recovered text"
    assert result.confidence == 99.0
    assert result.engine == "paddleocr"
