"""Shared OpenSearch client, indexing, and full-text search for SmartDMS."""

from __future__ import annotations

import logging
from pathlib import Path

from opensearchpy import OpenSearch, RequestsHttpConnection

from app.config import settings

logger = logging.getLogger(__name__)

_client: OpenSearch | None = None


def get_client() -> OpenSearch:
    """Return the shared OpenSearch client."""
    global _client

    if _client is None:
        auth = None
        if settings.opensearch_user or settings.opensearch_password:
            auth = (
                settings.opensearch_user,
                settings.opensearch_password,
            )

        _client = OpenSearch(
            hosts=[
                {
                    "host": settings.opensearch_host,
                    "port": settings.opensearch_port,
                }
            ],
            http_auth=auth,
            use_ssl=settings.opensearch_use_ssl,
            verify_certs=settings.opensearch_verify_certs,
            ssl_show_warn=False,
            connection_class=RequestsHttpConnection,
            timeout=60,
            max_retries=3,
            retry_on_timeout=True,
        )

    return _client


def ensure_indexes() -> None:
    """Create the SmartDMS document and chunk indexes when missing."""
    client = get_client()

    docs_index = settings.opensearch_index_documents
    chunks_index = settings.opensearch_index_chunks

    if not client.indices.exists(index=docs_index):
        client.indices.create(
            index=docs_index,
            body={
                "mappings": {
                    "dynamic": True,
                    "properties": {
                        "document_id": {"type": "keyword"},
                        "title": {
                            "type": "text",
                            "analyzer": "standard",
                            "fields": {
                                "keyword": {"type": "keyword"}
                            },
                        },
                        "content": {
                            "type": "text",
                            "analyzer": "standard",
                        },
                        "document_type": {"type": "keyword"},
                        "section_id": {"type": "keyword"},
                        "category_id": {"type": "keyword"},
                        "subcategory_id": {"type": "keyword"},
                        "file_extension": {"type": "keyword"},
                        "uploaded_by": {"type": "keyword"},
                        "chunk_count": {"type": "integer"},
                        "created_at": {"type": "date"},
                    },
                }
            },
        )

    if not client.indices.exists(index=chunks_index):
        client.indices.create(
            index=chunks_index,
            body={
                "settings": {
                    "number_of_shards": 1,
                    "number_of_replicas": 0,
                },
                "mappings": {
                    "dynamic": True,
                    "properties": {
                        "document_id": {"type": "keyword"},
                        "chunk_index": {"type": "integer"},
                        "chunk_text": {"type": "text"},
                        "ingestion_run": {"type": "keyword"},
                        "created_at": {"type": "date"},
                    },
                },
            },
        )


def extract_text_from_file(file_path: str | Path) -> str:
    """Compatibility wrapper for existing callers."""
    from app.services.extraction import extract_text

    return extract_text(Path(file_path))


def chunk_text(
    text: str,
    chunk_size: int = 1000,
    overlap: int = 200,
) -> list[str]:
    """Split text into overlapping word chunks."""
    if not text:
        return []

    if chunk_size < 1:
        raise ValueError("chunk_size must be greater than zero.")

    if overlap < 0 or overlap >= chunk_size:
        raise ValueError("overlap must be less than chunk_size.")

    words = text.split()
    if not words:
        return []

    if len(words) <= chunk_size:
        return [text]

    chunks = []
    step = chunk_size - overlap

    for start in range(0, len(words), step):
        part = words[start:start + chunk_size]
        if not part:
            break
        chunks.append(" ".join(part))
        if start + chunk_size >= len(words):
            break

    return chunks


def index_document(
    document_id: str,
    document_type: str,
    title: str,
    file_path: str,
    metadata: dict | None = None,
) -> dict:
    """Index a document and its chunks using the shared pipeline."""
    from app.services.extraction import (
        extract_document_metadata,
        iter_text_chunks,
    )

    ensure_indexes()
    client = get_client()
    metadata = metadata or {}
    path = Path(file_path)

    if not path.is_file():
        raise FileNotFoundError(f"Document not found: {path}")

    extracted_metadata = extract_document_metadata(path)
    chunks = list(iter_text_chunks(path))

    # This compatibility helper is intended for moderate-size files.
    # Large uploads should use indexing_worker.process_asset().
    full_text_sample = "\n".join(chunks)[:50_000]

    client.index(
        index=settings.opensearch_index_documents,
        id=document_id,
        body={
            "document_id": document_id,
            "document_type": document_type,
            "title": title,
            "content": full_text_sample,
            "section_id": metadata.get("section_id"),
            "category_id": metadata.get("category_id"),
            "subcategory_id": metadata.get("subcategory_id"),
            "uploaded_by": metadata.get("uploaded_by"),
            "file_extension": path.suffix.lower(),
            "file_size_bytes": path.stat().st_size,
            "tags": metadata.get("tags", []),
            "extracted_metadata": extracted_metadata,
            "chunk_count": len(chunks),
            "created_at": metadata.get("created_at"),
        },
        refresh=False,
    )

    for index, chunk in enumerate(chunks):
        client.index(
            index=settings.opensearch_index_chunks,
            id=f"{document_id}_compat_{index}",
            body={
                "document_id": document_id,
                "chunk_index": index,
                "chunk_text": chunk,
                "ingestion_run": "compat",
                "created_at": metadata.get("created_at"),
            },
            refresh=False,
        )

    client.indices.refresh(index=settings.opensearch_index_documents)
    client.indices.refresh(index=settings.opensearch_index_chunks)

    return {
        "document_id": document_id,
        "chunk_count": len(chunks),
        "metadata_candidates": extracted_metadata,
    }


def _exact_filter_clause(field: str, value: str) -> dict:
    """Match both explicitly-keyword and dynamically-mapped string fields."""
    return {
        "bool": {
            "should": [
                {"term": {field: value}},
                {"term": {f"{field}.keyword": value}},
            ],
            "minimum_should_match": 1,
        }
    }


def _build_filters(filters: dict | None) -> list[dict]:
    clauses = []
    values = filters or {}

    for key in (
        "section_id",
        "document_type",
        "office_file_id",
        "receipt_id",
        "task_id",
        "retention_type",
        "context_type",
        "mime_type",
        "pertains_to_type",
    ):
        value = values.get(key)
        if not value:
            continue
        if key == "context_type" and value == "DIRECT_UPLOAD":
            # Keep previously indexed direct uploads searchable; older records
            # used MANUAL_UPLOAD before the context name was standardized.
            clauses.append({
                "bool": {
                    "should": [
                        _exact_filter_clause(key, "DIRECT_UPLOAD"),
                        _exact_filter_clause(key, "MANUAL_UPLOAD"),
                    ],
                    "minimum_should_match": 1,
                }
            })
        else:
            clauses.append(_exact_filter_clause(key, value))

    # Ordinary-user ACL is resolved from SQL and applied to the document index.
    # An empty list deliberately matches nothing (deny by default).
    allowed_document_ids = values.get("allowed_document_ids")
    if allowed_document_ids is not None:
        if not allowed_document_ids:
            clauses.append({"match_none": {}})
        else:
            clauses.append({"terms": {"document_id": allowed_document_ids}})

    # Names are user-entered and should support a phrase/partial-name search,
    # while retaining exact matching for keyword-only mappings.
    name = values.get("pertains_to_name")
    if name:
        clauses.append({
            "bool": {
                "should": [
                    {"match_phrase": {"pertains_to_name": name}},
                    {"term": {"pertains_to_name.keyword": name}},
                ],
                "minimum_should_match": 1,
            }
        })

    # DAK indexing preserves original subject-master IDs alongside the
    # normalized repository IDs. Match either representation and support
    # both keyword and dynamically-mapped versions of each field.
    for key, alternate in (
        ("category_id", "dak_category_id"),
        ("subcategory_id", "dak_subcategory_id"),
    ):
        value = values.get(key)
        if value:
            clauses.append({
                "bool": {
                    "should": [
                        _exact_filter_clause(key, value),
                        _exact_filter_clause(alternate, value),
                    ],
                    "minimum_should_match": 1,
                }
            })

    return clauses

def search_documents(
    query: str,
    filters: dict | None = None,
    limit: int = 20,
    mode: str = "all",
) -> list[dict]:
    """
    Search document records, extracted metadata, and all indexed chunks.

    Results are grouped by document so a document matching many chunks
    appears once, with matching chunk excerpts included.
    """
    limit = max(1, min(int(limit), 100))
    ensure_indexes()
    client = get_client()

    docs_index = settings.opensearch_index_documents
    chunks_index = settings.opensearch_index_chunks
    filter_clauses = _build_filters(filters)
    if mode not in {"all", "and", "phrase", "fuzzy"}:
        raise ValueError("Search mode must be all, and, phrase, or fuzzy.")

    if not query or not query.strip():
        if not filter_clauses:
            return []
        document_query = {"match_all": {}}
        chunk_query = {"match_all": {}}
    else:
        clean_query = query.strip()
        # Search complete filename values with substring matching. Older
        # index mappings may not have a .keyword multi-field, so try both the
        # keyword field and the analyzed title field.
        escaped_filename_query = clean_query.replace("\\", "\\\\").replace("*", "\\*").replace("?", "\\?")
        filename_queries = [
            {"match": {"title": {"query": clean_query, "boost": 5}}},
            {"match_phrase": {"title": {"query": clean_query, "boost": 7}}},
            {"wildcard": {"title.keyword": {"value": f"*{escaped_filename_query}*", "case_insensitive": True, "boost": 12}}},
            {"wildcard": {"title": {"value": f"*{escaped_filename_query}*", "case_insensitive": True, "boost": 10}}},
            {"wildcard": {"filename.keyword": {"value": f"*{escaped_filename_query}*", "case_insensitive": True, "boost": 12}}},
            {"wildcard": {"original_filename.keyword": {"value": f"*{escaped_filename_query}*", "case_insensitive": True, "boost": 12}}},
        ]
        if mode == "phrase":
            document_query = {"bool": {"should": filename_queries + [
                {"multi_match": {"query": clean_query, "fields": ["content^2", "tags^3"], "type": "phrase"}}
            ], "minimum_should_match": 1}}
            chunk_query = {"match_phrase": {"chunk_text": clean_query}}
        elif mode == "fuzzy" and len(clean_query) >= 4:
            document_query = {"bool": {"should": filename_queries + [
                {"multi_match": {"query": clean_query, "fields": ["content^2", "tags^3"], "fuzziness": "AUTO", "prefix_length": 1}}
            ], "minimum_should_match": 1}}
            chunk_query = {"match": {"chunk_text": {"query": clean_query, "operator": "or", "fuzziness": "AUTO", "prefix_length": 1}}}
        else:
            operator = "and" if mode == "and" else "or"
            document_query = {"bool": {"should": filename_queries + [
                {"multi_match": {"query": clean_query, "fields": ["content^2", "tags^3"], "operator": operator}}
            ], "minimum_should_match": 1}}
            chunk_query = {"match": {"chunk_text": {"query": clean_query, "operator": operator}}}

    # Search the document's title, sampled content, tags, and metadata.
    document_body = {
        "query": {
            "bool": {
                "must": [
                    document_query
                ],
                "filter": filter_clauses,
            }
        },
        "highlight": {
            "fields": {
                "title": {},
                "content": {"fragment_size": 220, "number_of_fragments": 3},
                "extracted_metadata.*": {
                    "fragment_size": 180,
                    "number_of_fragments": 3,
                },
            },
            "pre_tags": ["<mark>"],
            "post_tags": ["</mark>"],
        },
        "size": limit,
    }

    # Existing chunk records created before metadata propagation may not
    # contain section/category/identity fields. Resolve eligible document IDs
    # from the document index first, then search chunks and restrict results
    # to those IDs. This keeps filters working for both old and new uploads.
    eligible_document_ids: set[str] | None = None
    if filter_clauses:
        eligible_response = client.search(
            index=docs_index,
            body={
                "query": {"bool": {"filter": filter_clauses}},
                "_source": ["document_id"],
                "size": 10000,
            },
        )
        eligible_document_ids = {
            str(hit.get("_source", {}).get("document_id") or hit.get("_id"))
            for hit in eligible_response.get("hits", {}).get("hits", [])
        }
        if not eligible_document_ids:
            return []

    # Search every text chunk, including content beyond the document sample.
    # Filter eligibility is applied after chunk search for compatibility with
    # older chunk documents that lack the filter metadata fields.
    chunk_body = {
        "query": {
            "bool": {
                "must": [
                    chunk_query
                ],
            }
        },
        "highlight": {
            "fields": {
                "chunk_text": {
                    "fragment_size": 260,
                    "number_of_fragments": 2,
                }
            },
            "pre_tags": ["<mark>"],
            "post_tags": ["</mark>"],
        },
        "size": min(limit * 10, 500),
    }

    try:
        document_response = client.search(
            index=docs_index,
            body=document_body,
        )
        chunk_response = client.search(
            index=chunks_index,
            body=chunk_body,
        )
    except Exception:
        logger.exception("OpenSearch document search failed.")
        raise

    grouped: dict[str, dict] = {}

    for hit in document_response.get("hits", {}).get("hits", []):
        source = hit.get("_source", {})
        document_id = str(source.get("document_id") or hit.get("_id"))

        grouped[document_id] = {
            "document_id": document_id,
            "title": source.get("title") or source.get("filename") or document_id,
            "filename": source.get("filename") or source.get("original_filename") or source.get("title") or document_id,
            "document_type": source.get("document_type"),
            "mime_type": source.get("mime_type"),
            "file_size_bytes": source.get("file_size_bytes"),
            "score": hit.get("_score") or 0,
            "highlights": hit.get("highlight", {}),
            "section_id": source.get("section_id"),
            "category_id": source.get("category_id"),
            "subcategory_id": source.get("subcategory_id"),
            "office_file_id": source.get("office_file_id"),
            "pertains_to_type": source.get("pertains_to_type"),
            "pertains_to_name": source.get("pertains_to_name"),
            "pertains_to_rank": source.get("pertains_to_rank"),
            "pertains_to_organization": source.get("pertains_to_organization"),
            "receipt_id": source.get("receipt_id"),
            "task_id": source.get("task_id"),
            "context_type": source.get("context_type"),
            "context_id": source.get("context_id"),
            "retention_type": source.get("retention_type"),
            "file_extension": source.get("file_extension"),
            "chunk_count": source.get("chunk_count", 0),
            "extracted_metadata": source.get("extracted_metadata", {}),
            "matched_chunks": [],
        }

    for hit in chunk_response.get("hits", {}).get("hits", []):
        source = hit.get("_source", {})
        document_id = str(source.get("document_id") or "")
        if not document_id:
            continue
        if eligible_document_ids is not None and document_id not in eligible_document_ids:
            continue

        result = grouped.setdefault(
            document_id,
            {
                "document_id": document_id,
                "title": document_id,
                "filename": document_id,
                "document_type": None,
                "mime_type": None,
                "file_size_bytes": None,
                "score": 0,
                "highlights": {},
                "section_id": None,
                "category_id": None,
                "subcategory_id": None,
                "office_file_id": None,
                "receipt_id": None,
                "task_id": None,
                "context_type": None,
                "context_id": None,
                "retention_type": None,
                "file_extension": None,
                "chunk_count": 0,
                "extracted_metadata": {},
                "matched_chunks": [],
            },
        )

        score = hit.get("_score") or 0
        result["score"] = max(result["score"], score)

        fragments = hit.get("highlight", {}).get("chunk_text", [])
        if fragments:
            result["matched_chunks"].extend(fragments)
        else:
            result["matched_chunks"].append(
                source.get("chunk_text", "")[:260]
            )

    # Fetch document details for results that matched chunks only.
    missing_details = [
        document_id
        for document_id, result in grouped.items()
        if result["title"] == document_id
    ]

    if missing_details:
        try:
            response = client.mget(
                index=docs_index,
                body={"ids": missing_details},
            )
            for item in response.get("docs", []):
                if not item.get("found"):
                    continue

                source = item.get("_source", {})
                document_id = str(source.get("document_id") or item["_id"])
                result = grouped.get(document_id)
                if result is None:
                    continue

                result.update({
                    "title": source.get("title") or source.get("filename") or document_id,
                    "filename": source.get("filename") or source.get("original_filename") or source.get("title") or document_id,
                    "document_type": source.get("document_type"),
                    "mime_type": source.get("mime_type"),
                    "file_size_bytes": source.get("file_size_bytes"),
                    "section_id": source.get("section_id"),
                    "category_id": source.get("category_id"),
                    "subcategory_id": source.get("subcategory_id"),
                    "office_file_id": source.get("office_file_id"),
                    "pertains_to_type": source.get("pertains_to_type"),
                    "pertains_to_name": source.get("pertains_to_name"),
                    "pertains_to_rank": source.get("pertains_to_rank"),
                    "pertains_to_organization": source.get("pertains_to_organization"),
                    "receipt_id": source.get("receipt_id"),
                    "task_id": source.get("task_id"),
                    "context_type": source.get("context_type"),
                    "context_id": source.get("context_id"),
                    "retention_type": source.get("retention_type"),
                    "file_extension": source.get("file_extension"),
                    "chunk_count": source.get("chunk_count", 0),
                    "extracted_metadata": source.get("extracted_metadata", {}),
                })
        except Exception:
            logger.exception("Could not retrieve document details for chunk results.")

    results = list(grouped.values())
    results.sort(key=lambda item: item["score"], reverse=True)

    for result in results:
        result["matched_chunks"] = list(dict.fromkeys(
            value for value in result["matched_chunks"] if value
        ))[:5]

    return results[:limit]


def health_check() -> dict:
    """Return OpenSearch cluster connectivity information."""
    try:
        client = get_client()
        info = client.info()

        return {
            "status": "connected",
            "cluster_name": info.get("cluster_name"),
            "version": info.get("version", {}).get("number"),
            "documents_index": settings.opensearch_index_documents,
            "chunks_index": settings.opensearch_index_chunks,
        }
    except Exception:
        logger.exception("OpenSearch health check failed.")
        return {"status": "disconnected"}

