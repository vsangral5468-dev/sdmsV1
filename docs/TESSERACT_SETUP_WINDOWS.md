# SmartDMS local OCR setup

SmartDMS uses native PDF text extraction first, then Tesseract for scanned
pages and raster images. When Tesseract output is empty or below the quality
threshold, PaddleOCR can run a second pass.

## 1. Install backend Python dependencies

From the backend directory, use the existing SmartDMS virtual environment:

```powershell
.\\.venv\\Scripts\\python.exe -m pip install -e .
```

The `pytesseract` package is only a Python wrapper. It does not install the
Tesseract OCR executable.

## 2. Install Tesseract on Windows

1. Install the Windows 64-bit Tesseract distribution:
   https://github.com/UB-Mannheim/tesseract/wiki
2. Ensure the directory containing `tesseract.exe` is on Windows PATH.
3. Open a new PowerShell window and verify:

   ```powershell
   tesseract --version
   ```

## 3. Optional isolated PaddleOCR second-pass engine

PaddleOCR is called only when Tesseract output is judged low quality. It is
not required for SmartDMS startup or normal Tesseract processing.

For Windows development where the API environment and Paddle environment use
different Python versions, configure the Paddle interpreter explicitly:

```powershell
$env:SMARTDMS_PADDLE_PYTHON = "E:\\SmartDMS\\backend\\.venv-paddle\\Scripts\\python.exe"
$env:SMARTDMS_PADDLE_OCR_ENABLED = "true"
```

Set these variables in the backend process environment (or the backend
`.env` file) before starting/restarting the API. The configured interpreter
runs `app/services/paddle_ocr_worker.py` as a subprocess. The API sends a
PNG image over stdin and receives a JSON text/confidence result over stdout.
Paddle model/runtime logs are captured separately. The subprocess has a
180-second timeout. The Paddle environment must have PaddlePaddle CPU,
PaddleOCR 3.x, Pillow, NumPy, and OpenCV dependencies installed.

The isolated environment used for local validation was Python 3.13.17,
PaddlePaddle 3.2.2 CPU, and PaddleOCR 3.x. This is a developer-machine record,
not proof of production compatibility. Install compatible CPU wheels for
the target production OS/Python version using the official instructions:
https://www.paddleocr.ai/latest/en/version3.x/paddlepaddle_installation.html

To disable the second pass:

```powershell
$env:SMARTDMS_PADDLE_OCR_ENABLED = "false"
```

If no `SMARTDMS_PADDLE_PYTHON` is configured, the adapter retains its
same-process behavior and expects PaddleOCR to be installed in the API
environment. If the subprocess fails or times out, Tesseract output is kept
and the page is marked review-required in the extracted provenance marker.

PaddleOCR uses PaddlePaddle's CPU inference backend. ONNX Runtime is not
wired into this adapter.

## 4. OCR behavior

- PDF selectable text is extracted page by page without OCR.
- Scanned PDF pages are rendered and sent to Tesseract.
- Raster images (PNG, JPG/JPEG, TIFF, BMP) are sent to Tesseract.
- Empty text, low average Tesseract confidence, or suspicious characters
  trigger PaddleOCR.
- PaddleOCR replaces Tesseract only when its confidence/text ranking is higher.
- Mixed PDFs are evaluated page by page.
- Original uploaded bytes remain unchanged and are the download source.

## 5. Operational limitations

- The OCR confidence threshold is an initial default and must be calibrated
  against representative SmartDMS documents.
- The current subprocess worker starts PaddleOCR for each low-quality image
  invocation. This is safe isolation but adds model startup overhead; a
  persistent dedicated worker service/queue is future optimization.
- OCR currently runs synchronously inside the existing extraction path.
  A durable, resource-limited queue and per-page retry policy remain
  production-hardening work.
- The current OCR review flag is embedded in extracted text provenance;
  it is not yet a durable structured human-review workflow.
- Real DAK scan accuracy, multilingual accuracy, and production deployment
  compatibility still require testing.
