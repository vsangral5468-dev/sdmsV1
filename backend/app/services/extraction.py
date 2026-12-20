"""Text extraction, streaming chunks, and metadata candidates for SmartDMS."""

from __future__ import annotations

import csv
import re
from collections import Counter
from pathlib import Path
from typing import Iterator

from app.services.ocr import recognize_image

DEFAULT_CHUNK_WORDS = 1000
DEFAULT_OVERLAP_WORDS = 150
METADATA_SAMPLE_LIMIT = 500_000

SUPPORTED_EXTENSIONS = {
    ".pdf", ".docx", ".xlsx", ".xls", ".csv",
    ".pptx", ".txt", ".md", ".png", ".jpg", ".jpeg",
    ".tif", ".tiff", ".bmp",
}


def _ocr_image(path: Path) -> str:
    """OCR a raster image using the locally installed Tesseract engine."""
    try:
        import pytesseract
        from PIL import Image, ImageSequence
    except ImportError as exc:
        raise RuntimeError(
            "Image OCR requires pytesseract and Pillow. Install backend dependencies."
        ) from exc

    try:
        page_text = []
        with Image.open(path) as image:
            for page_number, frame in enumerate(ImageSequence.Iterator(image), start=1):
                result = recognize_image(frame)
                if result.text.strip():
                    page_text.append(
                        f"[Image page {page_number}; OCR: {result.engine}; "
                        f"confidence: {result.confidence}; "
                        f"review_required: {result.review_required}]\n{result.text}"
                    )
        return "\n\n".join(page_text)
    except pytesseract.TesseractNotFoundError as exc:
        raise RuntimeError(
            "Tesseract OCR is not installed or is missing from PATH. "
            "See docs/TESSERACT_SETUP_WINDOWS.md."
        ) from exc


def _ocr_pdf_page(page) -> str:
    """Render and OCR one scanned PDF page; called only when text is absent."""
    try:
        import fitz
        import pytesseract
        from PIL import Image
        from io import BytesIO
    except ImportError as exc:
        raise RuntimeError(
            "Scanned PDF OCR requires PyMuPDF, pytesseract, and Pillow."
        ) from exc

    pixmap = page.get_pixmap(matrix=fitz.Matrix(2, 2), alpha=False)
    with Image.open(BytesIO(pixmap.tobytes("png"))) as image:
        try:
            result = recognize_image(image)
            if not result.text.strip():
                return ""
            return (
                f"[OCR: {result.engine}; confidence: {result.confidence}; "
                f"review_required: {result.review_required}]\n"
                f"{result.text}"
            )
        except pytesseract.TesseractNotFoundError as exc:
            raise RuntimeError(
                "Tesseract OCR is not installed or is missing from PATH. "
                "See docs/TESSERACT_SETUP_WINDOWS.md."
            ) from exc


STOP_WORDS = {
    "about", "after", "again", "against", "also", "among", "been",
    "being", "between", "both", "could", "does", "each", "from",
    "have", "into", "more", "most", "other", "over", "same",
    "should", "some", "such", "than", "that", "their", "them",
    "then", "there", "these", "they", "this", "those", "through",
    "under", "very", "were", "what", "when", "where", "which",
    "while", "will", "with", "would", "your", "shall", "hereby",
    "thereof", "therein", "pursuant", "regarding", "subject",
    "office", "department", "government", "please", "kindly",
    "copy", "dated", "reference", "number", "enclosed",
}


def _iter_blocks(file_path: Path) -> Iterator[str]:
    """Yield extracted text blocks without loading the entire file."""

    path = Path(file_path)
    ext = path.suffix.lower()

    if not path.is_file():
        raise FileNotFoundError(f"Document not found: {path}")

    if ext not in SUPPORTED_EXTENSIONS:
        raise ValueError(f"Unsupported document extension: {ext or '(none)'}")

    if ext in {".txt", ".md"}:
        with path.open("r", encoding="utf-8-sig", errors="replace") as stream:
            for line in stream:
                if line.strip():
                    yield line.strip()
        return

    if ext == ".csv":
        with path.open(
            "r",
            encoding="utf-8-sig",
            errors="replace",
            newline="",
        ) as stream:
            reader = csv.reader(stream)
            for row in reader:
                values = [str(value).strip() for value in row if value is not None]
                if values:
                    yield " | ".join(values)
        return

    if ext == ".pdf":
        try:
            from pypdf import PdfReader
        except ImportError:
            try:
                from PyPDF2 import PdfReader
            except ImportError as exc:
                raise RuntimeError(
                    "PDF extraction requires pypdf or PyPDF2."
                ) from exc

        reader = PdfReader(str(path), strict=False)
        for page_number, page in enumerate(reader.pages, start=1):
            page_text = page.extract_text() or ""
            if not page_text.strip():
                try:
                    import fitz
                except ImportError as exc:
                    raise RuntimeError(
                        "Scanned PDF OCR requires PyMuPDF. Install backend dependencies."
                    ) from exc
                with fitz.open(str(path)) as rendered_pdf:
                    page_text = _ocr_pdf_page(rendered_pdf[page_number - 1])
            if page_text.strip():
                yield f"[Page {page_number}]\n{page_text}"
        return

    if ext in {".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp"}:
        image_text = _ocr_image(path)
        if image_text:
            yield f"[Image: {path.name}]\n{image_text}"
        return

    if ext == ".docx":
        try:
            from docx import Document
        except ImportError as exc:
            raise RuntimeError("DOCX extraction requires python-docx.") from exc

        document = Document(str(path))
        for paragraph in document.paragraphs:
            if paragraph.text.strip():
                yield paragraph.text.strip()

        for table_number, table in enumerate(document.tables, start=1):
            yield f"[Table {table_number}]"
            for row in table.rows:
                values = [cell.text.strip() for cell in row.cells]
                if any(values):
                    yield " | ".join(values)
        return

    if ext == ".xlsx":
        try:
            from openpyxl import load_workbook
        except ImportError as exc:
            raise RuntimeError("XLSX extraction requires openpyxl.") from exc

        workbook = load_workbook(
            filename=str(path),
            read_only=True,
            data_only=True,
        )
        try:
            for worksheet in workbook.worksheets:
                yield f"[Sheet: {worksheet.title}]"
                for row in worksheet.iter_rows(values_only=True):
                    values = [
                        str(value).strip()
                        for value in row
                        if value is not None
                    ]
                    if values:
                        yield " | ".join(values)
        finally:
            workbook.close()
        return

    if ext == ".xls":
        try:
            import xlrd
        except ImportError as exc:
            raise RuntimeError(
                "XLS extraction requires xlrd. Install a compatible xlrd version."
            ) from exc

        workbook = xlrd.open_workbook(str(path), on_demand=True)
        try:
            for worksheet in workbook.sheets():
                yield f"[Sheet: {worksheet.name}]"
                for row_index in range(worksheet.nrows):
                    values = [
                        str(value).strip()
                        for value in worksheet.row_values(row_index)
                        if value not in ("", None)
                    ]
                    if values:
                        yield " | ".join(values)
        finally:
            workbook.release_resources()
        return

    if ext == ".pptx":
        try:
            from pptx import Presentation
        except ImportError as exc:
            raise RuntimeError("PPTX extraction requires python-pptx.") from exc

        presentation = Presentation(str(path))
        for slide_number, slide in enumerate(presentation.slides, start=1):
            yield f"[Slide {slide_number}]"
            for shape in slide.shapes:
                if getattr(shape, "has_text_frame", False):
                    value = shape.text.strip()
                    if value:
                        yield value
                if getattr(shape, "has_table", False):
                    for row in shape.table.rows:
                        values = [
                            cell.text.strip()
                            for cell in row.cells
                            if cell.text.strip()
                        ]
                        if values:
                            yield " | ".join(values)
        return


def iter_text_chunks(
    file_path: Path,
    chunk_words: int = DEFAULT_CHUNK_WORDS,
    overlap_words: int = DEFAULT_OVERLAP_WORDS,
) -> Iterator[str]:
    """
    Stream extracted text as overlapping word chunks.

    Only a bounded word buffer is retained while reading the source.
    """
    if chunk_words < 1:
        raise ValueError("chunk_words must be greater than zero.")

    if overlap_words < 0 or overlap_words >= chunk_words:
        raise ValueError("overlap_words must be between zero and chunk_words - 1.")

    buffer: list[str] = []
    step = chunk_words - overlap_words

    for block in _iter_blocks(Path(file_path)):
        words = block.split()
        if not words:
            continue

        buffer.extend(words)

        while len(buffer) >= chunk_words:
            yield " ".join(buffer[:chunk_words])
            buffer = buffer[step:]

    if buffer:
        yield " ".join(buffer)


def extract_text(file_path: Path) -> str:
    """
    Backwards-compatible full-text extractor.

    Prefer iter_text_chunks() for large files and background indexing.
    """
    return "\n\n".join(iter_text_chunks(Path(file_path)))


def _unique_matches(pattern: str, text: str, flags: int = re.IGNORECASE) -> list[str]:
    values = []
    seen = set()

    for match in re.finditer(pattern, text, flags):
        value = " ".join(match.group(1).strip().split())
        key = value.casefold()

        if value and key not in seen:
            seen.add(key)
            values.append(value)

    return values


def extract_metadata_candidates(
    text: str,
    *,
    filename: str | None = None,
) -> dict:
    """
    Identify possible government-document metadata from extracted text.

    These are search/indexing candidates, not verified official records.
    """
    sample = (text or "")[:METADATA_SAMPLE_LIMIT]
    lines = [line.strip() for line in sample.splitlines() if line.strip()]

    reference_patterns = (
        r"\b(?:Ref(?:erence)?(?:\s*(?:No\.?|Number))?\.?|File\s*(?:No\.?|Number)|"
        r"Letter\s*(?:No\.?|Number)|Diary\s*(?:No\.?|Number)|"
        r"Memo(?:randum)?\s*(?:No\.?|Number))\s*[:#\-]?\s*"
        r"([A-Z0-9][A-Z0-9./()_\-]{2,})"
    )

    date_patterns = (
        r"\b((?:0?[1-9]|[12][0-9]|3[01])"
        r"[./\-](?:0?[1-9]|1[0-2])[./\-](?:19|20)?\d{2})\b",
        r"\b((?:19|20)\d{2}[./\-](?:0?[1-9]|1[0-2])"
        r"[./\-](?:0?[1-9]|[12][0-9]|3[01]))\b",
        r"\b((?:0?[1-9]|[12][0-9]|3[01])\s+"
        r"(?:January|February|March|April|May|June|July|August|"
        r"September|October|November|December)\s+(?:19|20)\d{2})\b",
    )

    references = _unique_matches(reference_patterns, sample)
    dates = []
    for pattern in date_patterns:
        dates.extend(_unique_matches(pattern, sample))

    dates = list(dict.fromkeys(dates))

    def labelled_values(labels: str) -> list[str]:
        pattern = (
            rf"^\s*(?:{labels})\s*[:\-]\s*(.{{2,250}})$"
        )
        return _unique_matches(pattern, "\n".join(lines), re.IGNORECASE | re.MULTILINE)

    subjects = labelled_values(
        r"Subject|Sub(?:ject)?|Regarding|à¤µà¤¿à¤·à¤¯"
    )
    senders = labelled_values(
        r"From|Sender|Issued\s+by|Issuing\s+Authority|Issuing\s+Office"
    )
    recipients = labelled_values(
        r"To|Recipient|Addressed\s+to"
    )
    originating_offices = labelled_values(
        r"Issuing\s+Office|Office|Department|Ministry|Directorate|Division|Branch"
    )

    # Capitalized multi-word phrases are surfaced as candidates only.
    # They may be people, places, institutions, titles, or sentence headings.
    name_source = re.sub(
        r"(?im)^\s*(?:Reference\s+Number|Ref(?:erence)?|File\s+Number|"
        r"Letter\s+Number|Diary\s+Number|Memo(?:randum)?|Date|Subject|"
        r"Sub(?:ject)?|From|Sender|Issued\s+by|Issuing\s+Authority|"
        r"Issuing\s+Office|To|Recipient|Office|Department|Ministry|"
        r"Directorate|Division|Branch)\s*[:#-].*$",
        "",
        sample,
    )
    name_candidates = _unique_matches(
        r"\b([A-Z][a-zA-Z.'â€™-]+"
        r"(?:\s+(?:[A-Z][a-zA-Z.'â€™-]+|of|for|and|the)){1,5})\b",
        name_source,
        re.MULTILINE,
    )

    # Frequent meaningful terms provide a lightweight keyword signal.
    tokens = re.findall(r"[A-Za-z][A-Za-z0-9'-]{2,}", sample.lower())
    terms = [
        word for word in tokens
        if word not in STOP_WORDS and not word.isdigit()
    ]
    important_terms = [
        word for word, _count in Counter(terms).most_common(40)
    ]

    return {
        "metadata_extraction_version": 1,
        "metadata_is_verified": False,
        "source_filename": filename,
        "reference_number_candidates": references[:30],
        "date_candidates": dates[:30],
        "subject_candidates": subjects[:20],
        "sender_or_issuing_authority_candidates": senders[:20],
        "recipient_candidates": recipients[:20],
        "originating_office_candidates": originating_offices[:20],
        "name_and_organization_candidates": name_candidates[:50],
        "important_term_candidates": important_terms,
        "sampled_characters": len(sample),
        "metadata_sample_truncated": len(text or "") > len(sample),
    }


def extract_document_metadata(file_path: Path) -> dict:
    """
    Extract metadata candidates from a bounded sample of document text.

    This avoids loading a large document fully into memory just to identify
    likely reference numbers, dates, offices, names, and search terms.
    """
    sample_parts: list[str] = []
    sampled = 0

    for block in _iter_blocks(Path(file_path)):
        remaining = METADATA_SAMPLE_LIMIT - sampled
        if remaining <= 0:
            break

        part = block[:remaining]
        sample_parts.append(part)
        sampled += len(part)

        if len(part) < len(block):
            break

    sample = "\n".join(sample_parts)
    metadata = extract_metadata_candidates(
        sample,
        filename=Path(file_path).name,
    )
    metadata["metadata_sample_truncated"] = sampled >= METADATA_SAMPLE_LIMIT
    return metadata


