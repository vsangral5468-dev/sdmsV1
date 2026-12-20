# SmartDMS Golden DAK, Document Intelligence, and Search Specification

**Status:** Approved product direction; implementation and runtime verification pending  
**Target:** SmartDMS  
**Scope:** DAK registration and attachments, extraction/OCR, metadata, OpenSearch indexing, search, previews, deep links, downloads, and future RAG/vector integration.

This document is the durable acceptance specification for the next SmartDMS implementation phase. Do not treat a feature as complete merely because a route or UI control exists. It is complete only after the acceptance tests in this document pass against the running application.

## 1. Non-negotiable workflow principles

1. Preserve the existing working DAK registration and Office File association workflow.
2. Preserve every original uploaded file byte-for-byte. Extraction, OCR, previews, indexing, and re-indexing must never modify the source file.
3. A DAK and each of its attachments must retain stable identifiers and relationships to the DAK, Office File, task (when applicable), uploader, retention class, and audit history.
4. Do not silently discard an attachment when extraction or indexing fails. Keep the original, expose a useful processing status and error, and allow a safe retry.
5. Use one canonical ingestion pipeline for DAK attachments, task attachments, and direct uploads. Existing entry points may call the shared pipeline; they must not implement competing extraction/indexing logic.
6. Do not claim OCR, search, or preview support until it is demonstrated with representative files and tested.
7. No destructive database migration, data rewrite, index deletion, or production reindex without a reviewed migration/recovery plan and explicit approval.

## 2. DAK registration and accepted files

The DAK registration flow must continue to:
- Create the DAK record with the existing mandatory fields and validations.
- Associate it with the selected active Office File and preserve section/category constraints.
- Accept multiple original attachments in one registration.
- Support PDF, DOCX, XLSX, CSV, and common scanned image formats (at minimum PNG, JPG/JPEG, TIFF; additional formats only when their decoder is installed and tested).
- Preserve the original filename, MIME type, extension, size, SHA-256 checksum, uploader, upload timestamp, and storage location.
- Show each attachment and its processing status in the DAK details view.
- Keep DAK creation and attachment processing failure states explicit. A failed index must not falsely report that indexing succeeded.

The registration UX should not block for long OCR/indexing work. Persist the file safely, enqueue processing, and show queued/processing/indexed/failed states. The DAK remains registered even if background extraction or indexing needs a retry.

## 3. Canonical document ingestion pipeline

All upload paths must converge on one service with idempotent, retry-safe stages:

1. Validate extension, MIME/signature, size, and file integrity; perform malware scanning before making a file available to other users.
2. Store the original in the vault using a generated storage name; never trust a user-supplied path.
3. Persist attachment/document metadata and context links.
4. Detect actual format from file content as well as extension.
5. Extract text and structural locations using the format-specific extractor.
6. OCR image-only pages or images when needed.
7. Normalize text while preserving source-location metadata.
8. Extract metadata candidates and clearly mark their provenance/confidence/verification state.
9. Chunk text with overlap while retaining page/sheet/row/paragraph location.
10. Index document metadata and chunks into OpenSearch.
11. Mark processing successful only after both document and chunk records are searchable/committed; otherwise record a failure and preserve the previous successful index version.
12. Record processing version, timestamps, OCR engine/language, warnings, errors, and counts for audit and support.

Use a background worker/queue suitable for long-running OCR. A FastAPI in-process background task is not a durable queue: it may be acceptable for a first local prototype, but production reliability requires a persistent job mechanism, retries, timeouts, and visibility into stuck jobs.

## 4. Extraction and OCR requirements

### PDF
- Extract selectable text page by page.
- Detect pages with no/very little usable text and OCR those pages.
- Preserve page number on every extracted text block/chunk.
- Support mixed PDFs containing both text and scanned pages.
- Record OCR confidence and page-level extraction status.

### Scanned images
- OCR PNG, JPG/JPEG, and TIFF images.
- Preserve image dimensions, page/image number, OCR engine/version, language, and confidence where available.
- Keep original image unchanged.

### DOCX
- Extract paragraphs, headings, tables, and useful document structure.
- Preserve paragraph/table/row/cell location sufficiently to navigate to the relevant area in preview.
- Preview should render a faithful read-only document representation; original download remains available.

### XLSX
- Extract workbook and worksheet names, cell values, formulas where useful, and row/column coordinates.
- Preserve exact worksheet and cell references (for example, `Budget!D18`).
- Respect hidden sheets/rows/cells as data if present, but do not expose them outside the caller's authorization.
- Preview must open the exact workbook and worksheet and navigate/highlight the matched cell or range.

### CSV
- Extract headers and rows while preserving row number and column/header association.
- Preview as a table with headers and navigate to the matching row/cell.
- Handle encoding, quoting, delimiters, and large files safely.

### Metadata
- Keep system metadata (file name, size, MIME, checksum, uploader, dates, DAK/Office File/task links) separate from extracted candidate metadata.
- Candidate metadata may include reference/file numbers, dates, subject, sender/issuing authority, recipient, office/department, names/organizations, and keywords.
- Every candidate must carry provenance (page/sheet/row/paragraph), extraction method, and confidence when available.
- Never silently promote a guessed candidate to verified official metadata. Allow authorized users to confirm/correct it.

## 5. OpenSearch index strategy

Use **two shared logical indexes**, not one index per file extension:

- Document index: one record per attachment/document. Holds identifiers, title, context links, access-filter fields, file metadata, verified/candidate metadata, processing state/version, and a bounded content preview/sample.
- Chunk index: many records per document. Holds chunk text, stable chunk ID, document ID, ordinal, source location (page/sheet/cell/row/paragraph/image), extraction/OCR provenance, and access-filter fields.

File format is a filter field (`file_extension` / normalized `mime_type`), not a reason to create separate indexes. This keeps cross-format search consistent and makes filtering straightforward.

Use explicit, version-controlled mappings. Use keyword fields for IDs, exact filters, extensions, context types, retention and status; text fields for analyzed content; date/numeric/boolean fields for typed metadata. Do not rely on unrestricted dynamic mappings for important fields.

Shard and replica counts must be selected for the actual deployment topology and measured data volume. For a single-node development OpenSearch instance, one primary shard and zero replicas is a reasonable starting point; production sizing must be based on data size, query load, and node count. Do not create one shard per file type.

Index writes must be idempotent and version-aware. Reindex into a new ingestion run/version, verify success, then clean up old chunks. Search results must not mix stale and current chunk generations.

## 6. Search tab: required search modes

The Search tab should provide one coherent interface across authorized documents and their chunks.

### Lexical search
- Single word.
- Exact phrase search.
- Multiple words in one query.
- All-terms / AND mode and any-terms / OR mode.
- Optional phrase and field-specific filters.
- Highlight matching text in result snippets and preview.
- Search metadata fields as well as extracted body text.

### Fuzzy search
- Allow typo-tolerant matching with configurable/controlled fuzziness.
- Keep exact matches ranked above fuzzy-only matches.
- Display that a result was a fuzzy match where useful.
- Avoid making short IDs, diary numbers, and reference numbers dangerously fuzzy by default.

### Filters and sorting
- DAK, Office File, task, and direct-upload context.
- Section, category, subcategory, retention class, uploader, date range, file type, and processing status, subject to permissions.
- Sort by relevance and useful date fields.
- Paginate results and show total counts accurately.

### Vector / semantic search and RAG readiness
- Design for hybrid retrieval: lexical (BM25) plus vector similarity, with a configurable fusion/reranking strategy.
- Store embedding model/provider, model version, vector dimension, chunk ID, document ID, and embedding timestamp with each vector.
- Do not hard-code a single embedding provider or model. Embeddings may be generated by the SmartDMS service or by the future AI/RAG application.
- Establish a stable, documented export/API contract for authorized document chunks and metadata so the RAG application can consume them without scraping OpenSearch internals.
- Keep vectors in a dedicated vector field/index strategy compatible with the selected OpenSearch version and deployment. Do not generate vectors until model choice, dimensions, and ownership of embedding generation are agreed.
- Apply the same authorization filters to lexical, fuzzy, vector, hybrid, preview, and download operations. Never leak a chunk because it matched semantically.
- Provide a mode selector: Keyword, Phrase, Fuzzy, Semantic, and Hybrid. Semantic/Hybrid may be disabled until embeddings exist; do not show fake results.

## 7. Search results and preview experience

Search results should be a readable table with columns such as:
- File / document title and type.
- DAK diary/reference and Office File association where applicable.
- Context and section/category.
- Matched text snippet with highlighted terms.
- Source location (PDF page, DOCX section/paragraph, XLSX sheet/cell, CSV row/column).
- File size, processing state, and relevant date.
- Actions: Preview, Download, and open related DAK/Office File (subject to permissions).

### Preview modal
- Open in a modal or side panel with its own vertical scroll bar.
- Preserve the original file download action.
- Highlight all query terms and phrase matches in the preview.
- Show page/sheet/row/cell location for each match.
- Provide previous/next match navigation.
- Keep the preview responsive for large files; render pages/sheets on demand rather than loading huge documents into the browser at once.
- Do not render untrusted document HTML directly. Sanitize or use safe renderers.

### Deep linking to the exact match
- PDF: open the exact page (and highlight/scroll to the matching text when the viewer supports it).
- DOCX: open the document preview at the matched heading/paragraph/table location. Browser rendering may not reproduce Word's pagination exactly; do not claim page-accurate navigation unless a reliable conversion/rendering pipeline provides it.
- XLSX: open the exact workbook, worksheet, and cell/range (for example, `Sheet2!G14`) and visibly select/highlight it.
- CSV: open the correct table and scroll to/highlight the matched row and column.
- Images: open the correct image/page and show OCR text/location overlay or an adjacent highlighted OCR transcript.
- Deep links must use stable document IDs and source locations, not temporary filesystem paths.

### Download
- Download the untouched original attachment with the original filename.
- Enforce the same authorization and retention rules as preview/search.
- Log download access where required by the audit policy.

## 8. Authorization, privacy, and retention

- Apply authorization at query time and again when opening previews/downloading originals.
- Employees may search only documents they are allowed to access through their DAK/task/Office File permissions.
- Administrators may search according to their assigned RBAC permissions; do not rely on legacy role strings as a permission bypass.
- Do not index private notes or restricted attachments into a broadly searchable scope without explicit access filters.
- TEMP/PERM retention metadata must be carried into document and chunk records. Retention cleanup must remove all related index records and embeddings only when the approved lifecycle event occurs, while preserving audit records.
- Avoid logging extracted sensitive document text, credentials, or secrets.

## 9. Reliability, operations, and security

- Remove hardcoded credentials from source and rotate any credential that was committed if it was real or active.
- Keep OpenSearch credentials and endpoints in environment configuration / secret management.
- Declare all runtime extraction/OCR dependencies explicitly and pin compatible versions.
- Validate file signatures, protect against archive bombs (DOCX/XLSX are ZIP containers), enforce file/page/time/memory limits, and scan for malware.
- Use safe temporary files and path containment checks.
- Provide worker health, queue depth, retries, processing errors, reindex status, and last successful run.
- Support safe retry and idempotent reindex without duplicate chunks.
- Back up original files, relational metadata, OpenSearch indexes/mappings, and embedding data according to a documented recovery plan.

## 10. Acceptance tests (must pass before calling this complete)

Use a representative test pack with:
- Text PDF, scanned PDF, and mixed text/scanned PDF.
- DOCX with headings, paragraphs, and tables.
- XLSX with multiple sheets, formulas, hidden sheet, and a known target cell.
- CSV with headers, quoted values, Unicode, and a known target row.
- PNG/JPG/TIFF with readable text.

For each file:
1. Register a new DAK and attach the file through the real DAK registration UI.
2. Confirm original file is preserved and downloadable with matching SHA-256.
3. Confirm processing status transitions and useful errors/retry behavior.
4. Confirm extraction/OCR text and source locations.
5. Confirm metadata candidates and verification flags.
6. Confirm document record and expected chunks are indexed exactly once in the correct shared indexes.
7. Search a single word, exact phrase, multiple terms (AND/OR), and a deliberate typo (fuzzy).
8. Confirm result snippets and preview highlights.
9. Open preview and verify exact page/paragraph/sheet-cell/CSV-row navigation.
10. Download the original.
11. Confirm a user without access cannot find, preview, or download the document through any search mode.

For semantic/hybrid search, additionally verify embeddings have the expected model/version/dimension, relevant paraphrases retrieve the right chunks, and authorization filters are enforced before results are returned.

## 11. Implementation sequence

1. Baseline and protect the existing DAK registration workflow with tests/fixtures before changing it.
2. Audit all current upload paths, database links, OpenSearch mappings, search API, and UI callers. Select one canonical ingestion service without deleting compatibility routes prematurely.
3. Implement robust format-aware extraction, scanned-page/image OCR, and source-location metadata.
4. Add/repair durable processing status, retry, idempotency, and safe reindex behavior.
5. Consolidate OpenSearch document/chunk mappings and query behavior.
6. Implement search modes (keyword, phrase, multi-term, fuzzy) and permission-safe filters.
7. Implement result table, preview modal, highlighted text, source navigation, and original download.
8. Add embedding generation/integration only after the embedding model/provider and RAG handoff contract are agreed.
9. Run the full acceptance suite and regression-test the original DAK registration and task workflows.
10. Merge only after review and verified tests; retain rollback instructions.

## 12. Current repository observations to validate during implementation

The source inspection found:
- `backend/app/services/extraction.py` has extractors for PDF, DOCX, XLSX, XLS, CSV, PPTX, TXT, and Markdown, but its PDF path uses text extraction and has no scanned-page OCR stage.
- `backend/app/services/indexing_worker.py` streams chunks and writes document/chunk records to the configured shared indexes.
- `backend/app/ingestion.py` has an upload-and-index path that extracts synchronously and writes to OpenSearch directly.
- `backend/app/documents.py` has another upload path that queues `process_asset`.
- `frontend/src/pages/DakRegister.tsx` uploads DAK attachments using `uploadAndIndexFile`.
- `frontend/src/pages/SearchOCR.tsx` provides search controls/results, but is not itself an OCR processing interface.
- `backend/pyproject.toml` must be audited against actual imports; the inspected dependency list did not declare all format/OpenSearch extraction packages used by the service code.
- A legacy `backend/app/services/document_ingestion.py` contains a hardcoded Elasticsearch credential and a separate Elasticsearch client/index implementation. It must be quarantined/removed from active use after callers are audited, and any real credential committed there must be rotated.

These are source-level observations, not runtime test results. Re-check current branch contents before relying on them.

## 13. Delivery and change-control rules

- Work on a feature branch; do not modify `main` directly.
- Make small, reviewable commits.
- Before modifying a file, inspect its current full contents and all callers.
- Do not replace entire pages/services when a targeted change is sufficient.
- Do not remove existing routes, fields, UI behavior, or data relationships without documenting the reason and a regression test.
- Do not make database schema changes or destructive OpenSearch changes without a reviewed plan and explicit approval.
- Report exactly what changed, what was tested, what was not tested, and known risks. Never state that a test passed unless it was actually run.
