"""Streaming background extraction and OpenSearch indexing."""

import logging
from pathlib import Path
from uuid import uuid4

from sqlalchemy import create_engine, text

from app.config import settings
from app.services.extraction import (
    extract_document_metadata,
    iter_text_chunks,
)
from app.services.opensearch_service import ensure_indexes, get_client

logger = logging.getLogger(__name__)

DOCUMENT_CONTENT_SAMPLE_LIMIT = 50_000


def _set_asset_status(
    connection,
    asset_id: str,
    status: str,
    *,
    chunk_count: int = 0,
    error: str | None = None,
) -> None:
    connection.execute(
        text("""
            UPDATE public.document_assets
            SET ocr_status = :status,
                chunk_count = :chunk_count,
                os_document_id = CASE
                    WHEN :status = 'INDEXED' THEN :asset_id
                    ELSE os_document_id
                END,
                indexed_at = CASE
                    WHEN :status = 'INDEXED' THEN now()
                    ELSE indexed_at
                END,
                ocr_error = :error
            WHERE id::text = :asset_id
        """),
        {
            "status": status,
            "chunk_count": chunk_count,
            "asset_id": asset_id,
            "error": error,
        },
    )
    # Keep the legacy DAK/central-document status surfaces in sync with the
    # canonical document_assets status so every screen reports one result.
    connection.execute(
        text("""
            UPDATE public.central_documents
            SET es_index_status = :status,
                es_error_message = :error,
                updated_at = now()
            WHERE id::text = :asset_id
        """),
        {"status": status, "error": error, "asset_id": asset_id},
    )
    connection.execute(
        text("""
            UPDATE public.receipt_attachments
            SET ocr_status = :status
            WHERE storage_key = (
                SELECT storage_key FROM public.document_assets
                WHERE id::text = :asset_id
            )
        """),
        {"status": status, "asset_id": asset_id},
    )


def _delete_chunks_for_run(client, index_name: str, run_id: str) -> None:
    if client.indices.exists(index=index_name):
        client.delete_by_query(
            index=index_name,
            body={
                "query": {
                    "term": {
                        "ingestion_run": run_id
                    }
                }
            },
            conflicts="proceed",
            refresh=False,
        )


def _delete_old_chunks(
    client,
    index_name: str,
    asset_id: str,
    current_run: str,
) -> None:
    """Remove previous chunks only after the new indexing run succeeds."""
    if not client.indices.exists(index=index_name):
        return

    client.delete_by_query(
        index=index_name,
        body={
            "query": {
                "bool": {
                    "filter": [
                        {"term": {"document_id": asset_id}}
                    ],
                    "must_not": [
                        {"term": {"ingestion_run": current_run}}
                    ],
                }
            }
        },
        conflicts="proceed",
        refresh=False,
    )


def process_asset(asset_id: str) -> None:
    """Stream a document through extraction and OpenSearch indexing."""
    engine = create_engine(settings.database_url, pool_pre_ping=True)
    run_id = str(uuid4())
    client = None
    chunks_index = settings.opensearch_index_chunks
    documents_index = settings.opensearch_index_documents

    try:
        with engine.connect() as connection:
            row = connection.execute(
                text("""
                    SELECT da.id, da.original_filename, da.storage_key,
                           da.extension, da.mime_type, da.source_type,
                           COALESCE(da.section_id::text, dr.section_id::text) AS section_id,
                           da.category_id::text AS category_id,
                           da.subcategory_id::text AS subcategory_id,
                           COALESCE(da.office_file_id::text, dr.office_file_id::text,
                                    ofile.id::text) AS office_file_id,
                           COALESCE(da.pertains_to_type, ofile.pertains_to_type) AS pertains_to_type,
                           COALESCE(da.pertains_to_name_snapshot, ofile.pertains_to_name_snapshot) AS pertains_to_name_snapshot,
                           COALESCE(da.pertains_to_rank_snapshot, ofile.pertains_to_rank_snapshot) AS pertains_to_rank_snapshot,
                           COALESCE(da.pertains_to_org_snapshot, ofile.pertains_to_org_snapshot) AS pertains_to_org_snapshot,
                           da.created_by_user_id,
                           COALESCE(cd.context_type, da.source_type) AS context_type,
                           COALESCE(
                               cd.context_id::text,
                               CASE
                                   WHEN upper(COALESCE(cd.context_type, da.source_type)) = 'DAK'
                                       THEN ra.receipt_id::text
                                   WHEN upper(COALESCE(cd.context_type, da.source_type)) = 'TASK'
                                       THEN COALESCE(ta.task_id::text, wt.id::text)
                                   WHEN upper(COALESCE(cd.context_type, da.source_type)) = 'TASK_NOTE'
                                       THEN ta.note_id::text
                                   ELSE NULL
                               END
                           ) AS context_id,
                           cd.retention_type,
                           COALESCE(cd.index_in_search, TRUE) AS index_in_search,
                           COALESCE(cd.attachment_role, ra.attachment_role) AS attachment_role,
                           dr.id::text AS receipt_id,
                           COALESCE(wt.id::text, ta.task_id::text) AS task_id,
                           dr.category_id::text AS dak_category_id,
                           sc.category_name AS dak_category_name,
                           dr.subcategory_id::text AS dak_subcategory_id,
                           ss.subcategory_name AS dak_subcategory_name,
                           ofile.retention_category_id::text AS retention_category_id
                    FROM public.document_assets da
                    LEFT JOIN public.central_documents cd
                      ON cd.id::text = da.id::text
                    LEFT JOIN LATERAL (
                        SELECT ra.receipt_id, ra.attachment_role
                        FROM public.receipt_attachments ra
                        WHERE ra.storage_key = da.storage_key
                           OR (da.sha256_hash IS NOT NULL
                               AND ra.sha256_hash = da.sha256_hash)
                        ORDER BY (ra.storage_key = da.storage_key) DESC,
                                 ra.uploaded_at DESC
                        LIMIT 1
                    ) ra ON TRUE
                    LEFT JOIN public.task_attachments ta
                      ON ta.document_asset_id::text = da.id::text
                    LEFT JOIN public.work_task_notes tn
                      ON upper(COALESCE(cd.context_type, da.source_type)) = 'TASK_NOTE'
                     AND tn.id::text = COALESCE(cd.context_id::text, ta.note_id::text)
                    LEFT JOIN public.work_tasks wt
                      ON (
                           upper(COALESCE(cd.context_type, da.source_type)) = 'TASK'
                           AND wt.id::text = COALESCE(cd.context_id::text, ta.task_id::text)
                         )
                         OR (
                           upper(COALESCE(cd.context_type, da.source_type)) = 'TASK_NOTE'
                           AND wt.id = COALESCE(tn.task_id, ta.task_id)
                         )
                    LEFT JOIN public.document_receipts dr
                      ON dr.id::text = COALESCE(
                           CASE
                               WHEN upper(COALESCE(cd.context_type, da.source_type)) = 'DAK'
                                 THEN cd.context_id::text
                               ELSE NULL
                           END,
                           wt.receipt_id::text,
                           ra.receipt_id::text
                         )
                    LEFT JOIN public.subject_categories sc
                      ON sc.id = dr.category_id
                    LEFT JOIN public.subject_subcategories ss
                      ON ss.id = dr.subcategory_id
                    LEFT JOIN public.office_files ofile
                      ON ofile.id::text = COALESCE(da.office_file_id::text, dr.office_file_id::text)
                    WHERE da.id::text = :asset_id
                """),
                {"asset_id": asset_id},
            ).mappings().first()

            if row is None:
                logger.error("Document asset %s was not found.", asset_id)
                return

            vault_root = Path(settings.vault_root).resolve()
            file_path = (vault_root / row["storage_key"]).resolve()

            try:
                file_path.relative_to(vault_root)
            except ValueError:
                with engine.begin() as update_connection:
                    _set_asset_status(
                        update_connection,
                        asset_id,
                        "FAILED",
                        error="Invalid storage path.",
                    )
                logger.error("Asset %s has an invalid storage path.", asset_id)
                return

            if not file_path.is_file():
                with engine.begin() as update_connection:
                    _set_asset_status(
                        update_connection,
                        asset_id,
                        "FAILED",
                        error="File missing from vault.",
                    )
                logger.error("File for asset %s is missing.", asset_id)
                return

            # Keep the database connection short-lived during extraction.
            row_data = dict(row)

        if not row_data["index_in_search"]:
            with engine.begin() as connection:
                _set_asset_status(connection, asset_id, "NOT_INDEXED", error=None)
            logger.info("Asset %s saved without search indexing by user choice.", asset_id)
            return

        with engine.begin() as connection:
            _set_asset_status(
                connection,
                asset_id,
                "PROCESSING",
                error=None,
            )

        ensure_indexes()
        client = get_client()

        # Candidate metadata is bounded to a sample of the source document.
        metadata = extract_document_metadata(file_path)

        chunk_count = 0
        content_sample = ""

        # Stream chunks directly to OpenSearch. Do not build a full-text
        # string or a complete in-memory chunk list for large documents.
        for chunk in iter_text_chunks(file_path):
            if not content_sample:
                content_sample = chunk[:DOCUMENT_CONTENT_SAMPLE_LIMIT]
            elif len(content_sample) < DOCUMENT_CONTENT_SAMPLE_LIMIT:
                remaining = DOCUMENT_CONTENT_SAMPLE_LIMIT - len(content_sample)
                content_sample += "\n" + chunk[:remaining]

            client.index(
                index=chunks_index,
                id=f"{asset_id}_{run_id}_{chunk_count}",
                body={
                    "document_id": asset_id,
                    "chunk_index": chunk_count,
                    "chunk_text": chunk,
                    "title": row_data["original_filename"],
                    "mime_type": row_data["mime_type"],
                    "context_type": row_data["context_type"],
                    "document_type": "DOCUMENT",
                    "office_file_id": row_data["office_file_id"],
                    "receipt_id": row_data["receipt_id"],
                    "task_id": row_data["task_id"],
                    "context_id": row_data["context_id"],
                    "retention_type": row_data["retention_type"],
                    "retention_category_id": row_data["retention_category_id"],
                    "attachment_role": row_data["attachment_role"],
                    "dak_category_id": row_data["dak_category_id"],
                    "dak_category_name": row_data["dak_category_name"],
                    "dak_subcategory_id": row_data["dak_subcategory_id"],
                    "dak_subcategory_name": row_data["dak_subcategory_name"],
                    "section_id": (
                        str(row_data["section_id"]) if row_data["section_id"] else None
                    ),
                    "category_id": (
                        str(row_data["category_id"]) if row_data["category_id"] else None
                    ),
                    "subcategory_id": (
                        str(row_data["subcategory_id"]) if row_data["subcategory_id"] else None
                    ),
                    "pertains_to_type": row_data["pertains_to_type"],
                    "pertains_to_name": row_data["pertains_to_name_snapshot"],
                    "pertains_to_rank": row_data["pertains_to_rank_snapshot"],
                    "pertains_to_organization": row_data["pertains_to_org_snapshot"],
                    "file_extension": row_data["extension"],
                    "ingestion_run": run_id,
                },
                refresh=False,
            )
            chunk_count += 1

        # Publish the document record after all its chunks have been indexed.
        client.index(
            index=documents_index,
            id=asset_id,
            body={
                "document_id": asset_id,
                "title": row_data["original_filename"],
                "content": content_sample,
                "document_type": "DOCUMENT",
                "context_type": row_data["context_type"],
                "context_id": row_data["context_id"],
                "receipt_id": row_data["receipt_id"],
                "task_id": row_data["task_id"],
                "retention_type": row_data["retention_type"],
                "retention_category_id": row_data["retention_category_id"],
                "attachment_role": row_data["attachment_role"],
                "dak_category_id": row_data["dak_category_id"],
                "dak_category_name": row_data["dak_category_name"],
                "dak_subcategory_id": row_data["dak_subcategory_id"],
                "dak_subcategory_name": row_data["dak_subcategory_name"],
                "mime_type": row_data["mime_type"],
                "file_size_bytes": file_path.stat().st_size,
                "section_id": (
                    str(row_data["section_id"])
                    if row_data["section_id"] else None
                ),
                "category_id": (
                    str(row_data["category_id"])
                    if row_data["category_id"] else None
                ),
                "subcategory_id": (
                    str(row_data["subcategory_id"])
                    if row_data["subcategory_id"] else None
                ),
                "office_file_id": row_data["office_file_id"],
                "pertains_to_type": row_data["pertains_to_type"],
                "pertains_to_name": row_data["pertains_to_name_snapshot"],
                "pertains_to_rank": row_data["pertains_to_rank_snapshot"],
                "pertains_to_organization": row_data["pertains_to_org_snapshot"],
                "uploaded_by": str(row_data["created_by_user_id"]),
                "file_extension": row_data["extension"],
                "extracted_metadata": metadata,
                "chunk_count": chunk_count,
                "ingestion_run": run_id,
            },
            refresh=False,
        )

        # New document and chunks are now indexed. Old chunks can be removed.
        try:
            _delete_old_chunks(
                client,
                chunks_index,
                asset_id,
                run_id,
            )
        except Exception:
            logger.exception(
                "New index succeeded, but old chunks could not be cleaned "
                "up for asset %s.",
                asset_id,
            )

        client.indices.refresh(index=documents_index)
        client.indices.refresh(index=chunks_index)

        with engine.begin() as connection:
            _set_asset_status(
                connection,
                asset_id,
                "INDEXED",
                chunk_count=chunk_count,
                error=None,
            )

        logger.info(
            "Indexed asset %s successfully: %s chunks, run %s.",
            asset_id,
            chunk_count,
            run_id,
        )

    except Exception:
        logger.exception("Indexing failed for asset %s.", asset_id)

        # Remove only chunks from this failed attempt. Previous indexed
        # chunks are preserved for a later retry.
        if client is not None:
            try:
                _delete_chunks_for_run(client, chunks_index, run_id)
            except Exception:
                logger.exception(
                    "Could not clean up failed indexing run %s.",
                    run_id,
                )

        try:
            with engine.begin() as connection:
                _set_asset_status(
                    connection,
                    asset_id,
                    "FAILED",
                    chunk_count=0,
                    error="Document extraction or OpenSearch indexing failed. "
                          "Check backend logs.",
                )
        except Exception:
            logger.exception(
                "Could not update failure status for asset %s.",
                asset_id,
            )

    finally:
        engine.dispose()