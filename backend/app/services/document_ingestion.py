import logging

import pandas as pd
from docx import Document
from elasticsearch import Elasticsearch
from pypdf import PdfReader

from app.config import settings

_auth = (
    (settings.opensearch_user, settings.opensearch_password)
    if settings.opensearch_user and settings.opensearch_password
    else None
)
ES_CLIENT = Elasticsearch(
    hosts=[{
        "host": settings.opensearch_host,
        "port": settings.opensearch_port,
        "scheme": "https" if settings.opensearch_use_ssl else "http",
    }],
    basic_auth=_auth,
    verify_certs=settings.opensearch_verify_certs,
    request_timeout=120,
)
INDEX_NAME = settings.opensearch_index_documents
CHUNK_SIZE = 1500
logger = logging.getLogger(__name__)


def _chunk_text(text: str, location: str, chunks: list[dict]) -> None:
    if not text.strip():
        return
    for i in range(0, len(text), CHUNK_SIZE):
        chunks.append(
            {
                "chunk_index": len(chunks),
                "location": location,
                "text": text[i : i + CHUNK_SIZE].strip(),
            }
        )


def extract_and_chunk_file(file_path: str, mime_type: str) -> list[dict]:
    """Format-aware extraction. PDFs/Excel keep page/sheet/row metadata."""
    chunks: list[dict] = []
    try:
        if "pdf" in mime_type:
            reader = PdfReader(file_path)
            for page_num, page in enumerate(reader.pages, start=1):
                _chunk_text(page.extract_text() or "", f"Page {page_num}", chunks)

        elif "wordprocessingml" in mime_type or "msword" in mime_type:
            doc = Document(file_path)
            body = "\n".join(p.text for p in doc.paragraphs)
            # include tables so contract terms are searchable
            for t_idx, table in enumerate(doc.tables, start=1):
                for row in table.rows:
                    cells = [c.text.strip() for c in row.cells if c.text.strip()]
                    if cells:
                        _chunk_text(" | ".join(cells), f"Table {t_idx}", chunks)
            _chunk_text(body, "Document Body", chunks)

        elif "spreadsheet" in mime_type or "excel" in mime_type:
            sheets = pd.read_excel(file_path, sheet_name=None)
            for sheet_name, df in sheets.items():
                for row_idx, row in df.iterrows():
                    line = " | ".join(
                        f"{col}: {val}" for col, val in row.items() if pd.notna(val)
                    )
                    _chunk_text(line, f"Sheet '{sheet_name}' Row {row_idx + 2}", chunks)

        elif "csv" in mime_type:
            df = pd.read_csv(file_path)
            for row_idx, row in df.iterrows():
                line = " | ".join(
                    f"{col}: {val}" for col, val in row.items() if pd.notna(val)
                )
                _chunk_text(line, f"Row {row_idx + 2}", chunks)

        elif "text" in mime_type or "plain" in mime_type:
            with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
                _chunk_text(f.read(), "File", chunks)

        else:
            chunks.append(
                {
                    "chunk_index": 0,
                    "location": "Binary",
                    "text": f"[Binary file of type {mime_type} â€” text extraction not supported]",
                }
            )
    except Exception as e:
        logger.error(f"Extraction failed for {file_path}: {e}")
        chunks.append(
            {"chunk_index": 0, "location": "Error", "text": f"[Extraction failed: {e}]"}
        )

    return chunks


def index_document_in_elasticsearch(
    asset_id: str,
    original_filename: str,
    mime_type: str,
    file_size: int,
    user_id: str,
    context_type: str,
    context_id: str,
    chunks: list[dict],
) -> bool:
    """One ES document per chunk, linked by asset_id. Returns True on success."""
    ok = True
    for chunk in chunks:
        doc = {
            "asset_id": asset_id,
            "original_filename": original_filename,
            "mime_type": mime_type,
            "context_type": context_type,
            "context_id": context_id or "",
            "chunk_index": chunk["chunk_index"],
            "location_info": chunk["location"],
            "extracted_text": chunk["text"],
            "file_size_bytes": file_size,
            "uploaded_by": user_id,
            "uploaded_at": "now",
        }
        try:
            ES_CLIENT.index(
                index=INDEX_NAME,
                id=f"{asset_id}_chunk_{chunk['chunk_index']}",
                document=doc,
                refresh="wait_for",  # makes docs immediately searchable
            )
        except Exception as e:
            ok = False
            logger.error(
                f"ES indexing failed for {asset_id} chunk {chunk['chunk_index']}: {e}"
            )

    logger.info(
        f"{'âœ…' if ok else 'âš ï¸'} Indexed {len(chunks)} chunks for asset {asset_id}."
    )
    return ok
