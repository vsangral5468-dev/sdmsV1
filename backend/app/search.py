"""OpenSearch-powered document search API for SmartDMS."""

from __future__ import annotations

import logging
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.auth import get_current_user, get_db
from app.services.opensearch_service import health_check, search_documents

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/search", tags=["Search"])




def _allowed_document_ids(db: Session, user: Any) -> list[str] | None:
    """Return the SQL-authorised search corpus; None means admin-wide access."""
    is_admin = db.execute(
        text("""
            SELECT EXISTS (
                SELECT 1 FROM public.users u
                WHERE u.id = :uid AND u.is_active = TRUE
                  AND lower(u.role) IN ('admin', 'system_admin', 'super_admin')
            ) OR EXISTS (
                SELECT 1
                FROM public.user_roles ur
                JOIN public.app_roles r ON r.id = ur.role_id AND r.is_active = TRUE
                WHERE ur.user_id = :uid
                  AND upper(r.role_code) IN ('ADMIN', 'SYSTEM_ADMIN', 'SUPER_ADMIN')
            )
        """),
        {"uid": user.id},
    ).scalar_one()
    if is_admin:
        return None

    rows = db.execute(
        text("""
            SELECT DISTINCT scoped.asset_id
            FROM (
                SELECT da.id::text AS asset_id
                FROM public.document_assets da
                WHERE da.created_by_user_id::text = :uid

                UNION

                SELECT da.id::text AS asset_id
                FROM public.document_assets da
                JOIN public.central_documents cd ON cd.id::text = da.id::text
                JOIN public.document_receipts dr
                  ON upper(COALESCE(cd.context_type, da.source_type)) = 'DAK'
                 AND dr.id::text = cd.context_id::text
                WHERE (
                    dr.created_for_user_id::text = :uid
                    OR EXISTS (
                        SELECT 1 FROM public.user_post_assignments upa
                        WHERE upa.user_id::text = :uid
                          AND upa.post_id::text = dr.assigned_post_id::text
                          AND upa.valid_to IS NULL
                    )
                )

                UNION

                SELECT cd.id::text AS asset_id
                FROM public.central_documents cd
                LEFT JOIN public.work_task_notes tn
                  ON upper(COALESCE(cd.context_type, '')) = 'TASK_NOTE'
                 AND tn.id::text = cd.context_id::text
                LEFT JOIN public.work_tasks wt
                  ON (
                       upper(COALESCE(cd.context_type, '')) = 'TASK'
                       AND wt.id::text = cd.context_id::text
                     )
                     OR (
                       upper(COALESCE(cd.context_type, '')) = 'TASK_NOTE'
                       AND wt.id = tn.task_id
                     )
                WHERE cd.uploaded_by_user_id::text = :uid
                   OR wt.assigned_to_user_id::text = :uid
                   OR (
                       upper(COALESCE(cd.context_type, '')) = 'DAK'
                       AND EXISTS (
                           SELECT 1
                           FROM public.work_tasks assigned
                           WHERE assigned.receipt_id::text = cd.context_id::text
                             AND assigned.assigned_to_user_id::text = :uid
                       )
                   )
            ) scoped
            WHERE scoped.asset_id IS NOT NULL
        """),
        {"uid": str(user.id)},
    ).scalars().all()
    return [str(value) for value in rows]

def _perform_search(
    *,
    user: Any,
    query: str,
    limit: int,
    section_id: str | None,
    category_id: str | None,
    subcategory_id: str | None,
    document_type: str | None,
    context_type: str | None,
    mime_type: str | None,
    retention_type: str | None,
    pertains_to_type: str | None,
    pertains_to_name: str | None,
    office_file_id: str | None,
    mode: str,
    db: Session,
) -> dict:
    """Execute a validated document search and shape its API response."""
    clean_query = query.strip()

    filters = {
        "allowed_document_ids": _allowed_document_ids(db, user),
        "section_id": section_id,
        "category_id": category_id,
        "subcategory_id": subcategory_id,
        "document_type": document_type,
        "context_type": context_type,
        "mime_type": mime_type,
        "retention_type": retention_type,
        "pertains_to_type": pertains_to_type,
        "pertains_to_name": pertains_to_name,
        "office_file_id": office_file_id,
    }

    filters = {
        key: value.strip() if isinstance(value, str) else value
        for key, value in filters.items()
        if value is not None and (not isinstance(value, str) or value.strip())
    }

    if not clean_query and not filters:
        return {"query": "", "count": 0, "items": []}

    try:
        results = search_documents(
            clean_query,
            filters=filters,
            limit=limit,
            mode=mode,
        )
    except Exception as exc:
        logger.exception("Document search failed.")
        raise HTTPException(
            status_code=503,
            detail="Document search is temporarily unavailable.",
        ) from exc

    return {
        "query": clean_query,
        "count": len(results),
        "items": results,
    }


@router.get("/documents")
def search_docs(
    user: Annotated[Any, Depends(get_current_user)],
    query: str = Query("", max_length=500, description="Search terms"),
    limit: int = Query(20, ge=1, le=100),
    section_id: str | None = Query(None),
    category_id: str | None = Query(None),
    subcategory_id: str | None = Query(None),
    document_type: str | None = Query(None),
    context_type: str | None = Query(None),
    mime_type: str | None = Query(None),
    retention_type: str | None = Query(None, pattern="^(TEMP|PERM)$"),
    pertains_to_type: str | None = Query(None, pattern="^(EXTERNAL|INTERNAL)$"),
    pertains_to_name: str | None = Query(None, max_length=255),
    office_file_id: str | None = Query(None),
    mode: str = Query("all", pattern="^(all|and|phrase|fuzzy)$"),
    db: Session = Depends(get_db),
):
    """
    Search document titles, extracted text, metadata candidates,
    and indexed chunks.

    Existing frontend route:
    /api/search/documents?query=...
    """
    return _perform_search(
        user=user,
        query=query,
        limit=limit,
        section_id=section_id,
        category_id=category_id,
        subcategory_id=subcategory_id,
        document_type=document_type,
        context_type=context_type,
        mime_type=mime_type,
        retention_type=retention_type,
        pertains_to_type=pertains_to_type,
        pertains_to_name=pertains_to_name,
        office_file_id=office_file_id,
        mode=mode,
        db=db,
    )


@router.get("")
def search_root(
    user: Annotated[Any, Depends(get_current_user)],
    q: str = Query("", max_length=500, description="Search terms"),
    limit: int = Query(20, ge=1, le=100),
    section_id: str | None = Query(None),
    category_id: str | None = Query(None),
    subcategory_id: str | None = Query(None),
    document_type: str | None = Query(None),
    context_type: str | None = Query(None),
    mime_type: str | None = Query(None),
    pertains_to_type: str | None = Query(None, pattern="^(EXTERNAL|INTERNAL)$"),
    pertains_to_name: str | None = Query(None, max_length=255),
    office_file_id: str | None = Query(None),
    mode: str = Query("all", pattern="^(all|and|phrase|fuzzy)$"),
    db: Session = Depends(get_db),
):
    """
    Compatibility search route for Swagger and existing callers.

    Existing route:
    /api/search?q=...
    """
    return _perform_search(
        user=user,
        query=q,
        limit=limit,
        section_id=section_id,
        category_id=category_id,
        subcategory_id=subcategory_id,
        document_type=document_type,
        context_type=context_type,
        mime_type=mime_type,
        retention_type=None,
        pertains_to_type=pertains_to_type,
        pertains_to_name=pertains_to_name,
        office_file_id=office_file_id,
        mode=mode,
        db=db,
    )


@router.get("/health")
def opensearch_health(
    user: Annotated[Any, Depends(get_current_user)],
):
    """Return OpenSearch connectivity status."""
    result = health_check()

    if result.get("status") != "connected":
        raise HTTPException(
            status_code=503,
            detail="OpenSearch is not connected.",
        )

    return result