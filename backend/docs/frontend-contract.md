# Frontend contract

`GET /api/receipts` returns `{ items, count, limit, offset }`. Each item includes receipt identity, title/subject, sender snapshots, dates/status, and joined labels for communication type, delivery mode, section, and security classification.

`GET /api/receipts/{id}` returns `{ receipt, attachments, movements }`.

Master endpoint keys currently allow: `communication-types`, `delivery-modes`, `sender-types`, `security-classifications`, `languages`, `organization-units`, `subject-categories`, `priorities`, `recipient-types`.

The current UI's labels such as `Normal`, `Hand delivery`, and `Establishment` must be replaced with IDs returned by the masters endpoint. Do not send labels as foreign keys. Do not upload file metadata without storing the bytes securely and computing the required hash.
