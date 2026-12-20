from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import time
import urllib.parse
import urllib.request
import uuid
from pathlib import Path

APP_DIR = Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "SmartDMSOfficeBridge"
CONFIG_PATH = APP_DIR / "config.json"
SUPPORTED = {".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx"}


def load_config() -> dict:
    try:
        return json.loads(CONFIG_PATH.read_text(encoding="utf-8-sig"))
    except (OSError, json.JSONDecodeError):
        raise RuntimeError(f"SmartDMS Office Bridge is not configured. Run install.ps1. Config: {CONFIG_PATH}")


def safe_filename(value: str) -> str:
    name = Path(value.replace("\\", "/")).name
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", name).strip(" .")
    return name or f"SmartDMS-{uuid.uuid4().hex}.docx"


def read_request(uri: str) -> tuple[str, str, str]:
    parsed = urllib.parse.urlparse(uri)
    if parsed.scheme.lower() != "smartdms" or parsed.netloc.lower() != "open":
        raise ValueError("Unsupported SmartDMS link.")
    query = urllib.parse.parse_qs(parsed.query)
    ticket = query.get("ticket", [""])[0]
    document_id = query.get("documentId", [""])[0]
    filename = query.get("filename", [""])[0]
    if not ticket or not document_id or not filename:
        raise ValueError("The SmartDMS link is incomplete.")
    return ticket, document_id, safe_filename(filename)


def download_document(api_base: str, ticket: str, document_id: str, filename: str) -> Path:
    base = api_base.rstrip("/")
    if not base.startswith(("http://", "https://")):
        raise ValueError("The configured SmartDMS API URL must use HTTP or HTTPS.")
    url = f"{base}/api/office-open/content/{urllib.parse.quote(ticket, safe='')}"
    request = urllib.request.Request(url, headers={"Accept": "application/octet-stream"})
    cache = APP_DIR / "cache"
    cache.mkdir(parents=True, exist_ok=True)
    suffix = Path(filename).suffix.lower()
    if suffix not in SUPPORTED:
        raise ValueError(f"{suffix or 'This file type'} is not supported by desktop Office opening.")
    destination = cache / f"{re.sub(r'[^A-Za-z0-9_-]', '', document_id)}-{uuid.uuid4().hex[:8]}{suffix}"
    with urllib.request.urlopen(request, timeout=120) as response, destination.open("xb") as target:
        while True:
            chunk = response.read(1024 * 1024)
            if not chunk:
                break
            target.write(chunk)
    return destination


def state_path(document_id: str) -> Path:
    key = re.sub(r"[^A-Za-z0-9_-]", "", document_id)
    return APP_DIR / "locations" / f"{key}.json"


def read_location(document_id: str) -> dict:
    try:
        value = json.loads(state_path(document_id).read_text(encoding="utf-8"))
        return value if isinstance(value, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def save_location(document_id: str, value: dict) -> None:
    path = state_path(document_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(value), encoding="utf-8")
    temp.replace(path)


def run_microsoft_office(path: Path, document_id: str) -> bool:
    suffix = path.suffix.lower()
    app = None
    try:
        import pythoncom
        import win32com.client

        pythoncom.CoInitialize()
        location = read_location(document_id)
        if suffix in {".doc", ".docx"}:
            app = win32com.client.DispatchEx("Word.Application")
            app.Visible = True
            app.DisplayAlerts = 0
            document = app.Documents.Open(str(path), ReadOnly=False, AddToRecentFiles=True)
            page = int(location.get("page", 1) or 1)
            if page > 1:
                app.Selection.GoTo(What=1, Which=1, Count=page)
            while app.Documents.Count:
                try:
                    current_page = int(app.Selection.Information(3))
                    save_location(document_id, {"page": max(1, current_page)})
                except Exception:
                    pass
                pythoncom.PumpWaitingMessages()
                time.sleep(2)
        elif suffix in {".xls", ".xlsx"}:
            app = win32com.client.DispatchEx("Excel.Application")
            app.Visible = True
            app.DisplayAlerts = False
            workbook = app.Workbooks.Open(str(path), ReadOnly=False, UpdateLinks=0)
            sheet_name = str(location.get("sheet", "") or "")
            cell = str(location.get("cell", "A1") or "A1")
            if sheet_name:
                try:
                    workbook.Worksheets(sheet_name).Activate()
                except Exception:
                    pass
            try:
                app.Range(cell).Select()
            except Exception:
                pass
            while app.Workbooks.Count:
                try:
                    active_book = app.ActiveWorkbook
                    if active_book is not None and str(active_book.FullName).lower() == str(path).lower():
                        save_location(document_id, {
                            "sheet": str(app.ActiveSheet.Name),
                            "cell": str(app.ActiveCell.Address(False, False)),
                        })
                except Exception:
                    pass
                pythoncom.PumpWaitingMessages()
                time.sleep(2)
        else:
            app = win32com.client.DispatchEx("PowerPoint.Application")
            app.Visible = True
            presentation = app.Presentations.Open(str(path), WithWindow=True)
            slide = int(location.get("slide", 1) or 1)
            try:
                app.ActiveWindow.View.GotoSlide(max(1, slide))
            except Exception:
                pass
            while app.Presentations.Count:
                try:
                    current = int(app.ActiveWindow.View.Slide.SlideIndex)
                    save_location(document_id, {"slide": max(1, current)})
                except Exception:
                    pass
                pythoncom.PumpWaitingMessages()
                time.sleep(2)
        return True
    except ImportError:
        return False
    except Exception:
        if app is not None:
            try:
                app.Quit()
            except Exception:
                pass
        return False


def find_libreoffice() -> str | None:
    roots = [
        Path(os.environ.get("PROGRAMFILES", r"C:\Program Files")) / "LibreOffice" / "program" / "soffice.exe",
        Path(os.environ.get("PROGRAMFILES(X86)", r"C:\Program Files (x86)")) / "LibreOffice" / "program" / "soffice.exe",
    ]
    for candidate in roots:
        if candidate.is_file():
            return str(candidate)
    return None


def open_with_other_office(path: Path) -> None:
    soffice = find_libreoffice()
    if soffice:
        suffix = path.suffix.lower()
        mode = "--writer" if suffix in {".doc", ".docx"} else "--calc" if suffix in {".xls", ".xlsx"} else "--impress"
        subprocess.Popen([soffice, mode, "--nologo", str(path)], close_fds=True)
        return

    candidates = [
        Path(os.environ.get("PROGRAMFILES", r"C:\Program Files")) / "ONLYOFFICE" / "DesktopEditors" / "DesktopEditors.exe",
        Path(os.environ.get("PROGRAMFILES", r"C:\Program Files")) / "Kingsoft" / "WPS Office" / "office6" / "wps.exe",
        Path(os.environ.get("PROGRAMFILES(X86)", r"C:\Program Files (x86)")) / "Kingsoft" / "WPS Office" / "office6" / "wps.exe",
    ]
    for candidate in candidates:
        if candidate.is_file():
            subprocess.Popen([str(candidate), str(path)], close_fds=True)
            return

    os.startfile(str(path))


def main() -> int:
    if os.name != "nt":
        raise RuntimeError("SmartDMS Office Bridge currently supports Windows desktop clients.")
    if len(sys.argv) < 2:
        raise RuntimeError("No SmartDMS open link was supplied.")
    ticket, document_id, filename = read_request(sys.argv[1])
    config = load_config()
    path = download_document(str(config.get("api_base", "")), ticket, document_id, filename)
    if not run_microsoft_office(path, document_id):
        open_with_other_office(path)
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as error:
        import ctypes
        ctypes.windll.user32.MessageBoxW(0, str(error), "SmartDMS Office Bridge", 0x10)
        raise SystemExit(1)
