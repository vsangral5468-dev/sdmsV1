# Local OCR Setup Record

This file records the Windows development setup used to validate the SmartDMS OCR prerequisites. It is a setup note, not a production deployment manifest.

## Verified on 2026-12-15

### Tesseract OCR

- Executable: `%LOCALAPPDATA%\Tesseract-OCR\tesseract.exe`
- Version: `5.5.3.20260724`
- Language data detected: `eng`, `hin`, `osd`
- CPU features reported include AVX2, AVX, FMA, and SSE4.1.
- Direct executable invocation and `--list-langs` succeeded.
- Tesseract is installed separately from Python; `pytesseract` is the Python wrapper.

### Python environments

- Existing SmartDMS environment: `backend/.venv` (Python 3.14.7; keep separate).
- Isolated Paddle environment: `backend/.venv-paddle` (Python 3.13.17).
- Python 3.13 executable: `%LOCALAPPDATA%\Programs\Python\Python313\python.exe`.
- pip in the isolated environment: `26.3.1`.

### PaddlePaddle CPU

- Package: `paddlepaddle 3.2.2`.
- Installed in: `backend/.venv-paddle/Lib/site-packages`.
- Installed from the PaddlePaddle stable CPU package index.
- `import paddle` succeeded; `paddle.utils.run_check()` reported: `PaddlePaddle works well on 1 CPU` and `PaddlePaddle is installed successfully!`.
- A non-fatal PIR graph-mode warning appeared during the check.

### PaddleOCR

- Installed in the isolated `.venv-paddle` environment with `paddleocr>=3,<4`.
- `import paddleocr` succeeded.
- Real inference test succeeded on a generated high-resolution test image.
- Recognized text: `SMARTDMS OCR TEST 2026`.
- Recognition confidence reported: approximately `0.99988`.
- PaddleOCR printed repeated `ReduceMeanCheckIfOneDNNSupport` messages during inference; despite these messages, the test completed and returned the expected text.
- A first test using a small default PIL font recognized only `6`; a larger Arial-font test then recognized the full expected phrase. Treat the successful result as a controlled synthetic-image smoke test, not a benchmark of real scanned DAK documents.

## Next validation and integration steps

1. Test Tesseract and PaddleOCR on representative real scanned PDFs and images, including low-quality and Hindi/English samples.
2. Check the current SmartDMS OCR adapter and extraction callers before changing code.
3. Confirm how the main SmartDMS Python 3.14 environment can invoke the isolated Python 3.13 PaddleOCR runtime safely. Do not assume packages installed in `.venv-paddle` are importable from `.venv`.
4. Implement and test the secondary-engine handoff only after defining a robust process boundary or a compatible runtime strategy.
5. Preserve OCR provenance, confidence, and review-required state; do not claim a durable human-review workflow unless it is actually persisted and exposed.
6. Run regression tests for existing DAK registration and upload paths.

## Scope and limitations

- This record documents one Windows development machine; it does not establish production-server compatibility.
- The PaddleOCR smoke test used a generated synthetic image, not real DAK files.
- SmartDMS application integration, fallback routing, and end-to-end DAK tests are **not yet confirmed**.
- The main SmartDMS environment remains separate; do not install Paddle dependencies into it without a reviewed compatibility decision.
- Do not commit virtual-environment folders, model caches, generated test images, or DAK sample documents.
