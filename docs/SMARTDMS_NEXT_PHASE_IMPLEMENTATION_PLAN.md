# SmartDMS — Next Phase Implementation Plan

**Status:** Partially implemented; most acceptance items remain open  
**Target branch:** `feature/search-preview-download`  
**Purpose:** Preserve every requested fix in one tracked specification so implementation and testing can be completed systematically.  
**Important:** This document records requirements. It does not mean the features are already implemented or tested. Do not merge PR #1 as part of this planning step.

---

## Confirmed product decision

- Ordinary users may use AI question-answering only within documents and tasks assigned to them (or otherwise explicitly authorised by backend permissions). They must not search or inspect organisation-wide documents or another user's task/conversation. Admin access remains governed by administrative permissions. This decision does not mean the AI access controls have already been implemented.

## 0. Implementation principles

1. Treat this document as the acceptance checklist for this phase.
2. Inspect the current code, schema, permissions, and existing workflows before changing them.
3. Preserve working behaviour: DAK registration, file numbering, attachment upload, indexing, search, Office File links, Pertains To snapshots, approvals, and existing task workflows.
4. SQL is the system of record for business data and permissions. OpenSearch is a derived search index and must be rebuildable from SQL plus stored files.
5. Do not manually insert per-file business metadata into SQL or OpenSearch as an operational workaround. Metadata must flow through supported application workflows.
6. Never silently swallow indexing, notification, assignment, or approval failures. Record actionable errors and expose them to authorised users.
7. Make changes in small, reviewable commits. Run backend tests, frontend build/tests, migration checks, and end-to-end workflow tests after each relevant phase.
8. Do not delete operational data, reset indexes, run destructive migrations, or backfill production records without explicit approval and a verified backup.
9. Keep PR #1 open and unmerged unless the repository owner explicitly asks otherwise.
10. Update this document's checkboxes and implementation notes as work is completed. A checkbox may be checked only after evidence-based testing.

## 1. DAK attachment metadata propagation and indexing

### Observed issue

Files uploaded as multiple attachments in one DAK register can be indexed successfully, but some attachments show missing Subject Category and Subject Subcategory metadata in Documents and/or search filters. Example observed rows include a populated Section and Pertains To identity, but Category and Subcategory display as `—`.

### Required behaviour

- [ ] Every DAK attachment inherits the DAK's selected Section.
- [ ] Every DAK attachment inherits the DAK's Subject Category.
- [ ] Every DAK attachment inherits the DAK's Subject Subcategory, when selected.
- [ ] All attachments in a single DAK registration receive the same applicable DAK classification metadata, while retaining their own filename, MIME type, extension, size, hash, extracted content, and attachment identity.
- [ ] Preserve Office File linkage and Pertains To snapshots (external contact, internal officer/staff, or internal office/department) independently from DAK sender identity.
- [ ] Preserve retention selection (TEMP/PERM) and attachment role.
- [ ] Validate that category/subcategory values belong to the selected section and are active/valid.
- [ ] Persist canonical business metadata in SQL before queuing indexing.
- [ ] Propagate metadata to the OpenSearch document record and searchable chunk records, with stable parent document identifiers.
- [ ] Keep `document_assets`, `central_documents`, `receipt_attachments`, and task attachment status/links consistent where those records represent the same asset.
- [ ] Indexing must start automatically after a successful upload; users must not need to click Retry for normal uploads.
- [ ] Show PENDING/QUEUED, PROCESSING, INDEXED, and FAILED accurately. FAILED must expose a useful, safe error message and backend logs must retain diagnostic detail.
- [ ] Retry must be idempotent: no duplicate chunks, stale metadata, or duplicate attachment links.
- [ ] Do not mark a file INDEXED if extraction produced no usable content or OpenSearch writes failed; define and test the expected handling for legitimate empty/scanned files separately.

### Existing-record repair

- [ ] Provide a safe repair/backfill operation for already indexed DAK attachments with missing section/category/subcategory or identity metadata.
- [ ] Reconstruct metadata from authoritative SQL relationships (DAK/receipt, Office File, attachment, and document asset records); do not guess values.
- [ ] Reindex affected documents/chunks without requiring users to upload the same files again.
- [ ] Report repaired, skipped, and failed counts with per-record reasons.
- [ ] Support dry-run/report mode before applying changes.
- [ ] Preserve existing document IDs and attachment relationships.

## 2. Search and metadata filters

### Required behaviour

- [ ] Search supports full text, exact filename, partial filename, and fuzzy matching as distinct, documented modes.
- [ ] Partial filename searches work for substrings such as `example`, `XLSX_5000`, and `file_example`, not only the full filename.
- [ ] Search results display the original filename reliably, including when results are returned from chunk matches.
- [ ] Filters work independently with an empty text query (metadata-only search).
- [ ] Filters work in combination using clearly documented AND/OR semantics.
- [ ] Verify Section, Subject Category, Subject Subcategory, MIME/file type, DAK/Office File context, Pertains To type/name, retention, and status filters where exposed by the UI.
- [ ] Resolve eligible parent documents from authoritative indexed document metadata, then constrain chunk results to those document IDs so older chunks missing metadata do not disappear incorrectly.
- [ ] Ensure document and chunk index mappings support the required exact/keyword, analyzed, and partial filename queries.
- [ ] Avoid wildcard queries that cause unbounded expensive scans; use a suitable normalized filename field or n-gram mapping if needed, with a controlled reindex plan.
- [ ] Make filter controls actually submit their selected values to the API; reset/clear controls must update state and results consistently.
- [ ] Display active filters, result count, empty-state guidance, and API errors.
- [ ] Add automated tests for every filter alone and important combinations, including legacy records.

### Search acceptance tests

- [ ] Search `example` finds `file_example_XLSX_5000.xlsx`.
- [ ] Search `XLSX_5000` finds the same file.
- [ ] Search a unique phrase in each supported file type finds the correct parent document.
- [ ] Clear text and select only Section: matching documents appear.
- [ ] Clear text and select only Category: matching documents appear.
- [ ] Clear text and select only Subcategory: matching documents appear.
- [ ] Combine Section + Category + Subcategory: only matching documents appear.
- [ ] Pertains To internal officer, internal office, and external contact filters return the correct files.
- [ ] Results show the original filename, DAK/Office File context, Pertains To metadata, and a useful content snippet.

## 3. Role-based access control and interface separation

### Admin interface

- [ ] Admin can access authorised DAK registration, document management, task assignment/reassignment, approval, user management, master data, reports, indexing diagnostics, and audit information.
- [ ] Admin can see authorised organisation-wide task and workflow information.
- [ ] Admin can inspect assigned user, task status, deadlines, submitted response, attachments, and task-related messages.

### Ordinary user interface

- [ ] Ordinary users see only their permitted work queue and task details.
- [ ] Users can update/perform assigned work, submit responses, and upload permitted task attachments.
- [ ] Users can view their own deadlines, reminders, progress, history, and task-related communication.
- [ ] Users cannot see administrative navigation, user management, master-data administration, global reports, or approval controls unless a specific permission grants access.
- [ ] Users cannot access another user's tasks, attachments, messages, or AI conversation by changing a URL, identifier, or API request.

### Security requirements

- [ ] Enforce role and permission checks in backend APIs; hiding frontend navigation is not security.
- [ ] Apply object-level ownership/assignment checks to every task, attachment, message, and document endpoint.
- [ ] Use deny-by-default permission handling for sensitive actions.
- [ ] Preserve existing roles and permission assignments; do not grant broad access as a workaround.
- [ ] Add automated positive and negative tests for admin and ordinary-user accounts.
- [ ] Audit sensitive administrative actions and permission denials where appropriate.

## 4. Admin Approval workflow

### Observed issue

Admin Approval page displays an empty state such as “No post is assigned to this user yet” even though work has been assigned/submitted and should be visible for review.

### Required behaviour

- [ ] Diagnose and correct the data source, assignment relationship, status transition, and API filters used by the approval page.
- [ ] Display work submitted by users and awaiting admin action.
- [ ] Display assigned user, assigning admin, DAK/task reference, submission timestamp, due date, current status, response, and attachments.
- [ ] Support Approve, Reject, and Return for Correction actions according to permissions.
- [ ] Require a reason/comment for rejection and return.
- [ ] Record reviewer, decision, reason, and timestamp in the audit/history.
- [ ] Notify the relevant user after approval, rejection, or return.
- [ ] Refresh the approval queue and task status after an action.
- [ ] Distinguish Assigned, In Progress, Submitted for Approval, Approved, Rejected, Returned for Correction, and Overdue.
- [ ] Do not show a misleading empty state when matching records exist; surface API errors separately.

## 5. Task assignment, lifecycle, and progress

- [ ] Establish one consistent task lifecycle and allowed state transitions.
- [ ] Track assignment, acceptance/start, progress, submission, review, return, approval, and completion timestamps.
- [ ] Support reassignment with an audit trail and correct notification to the new assignee.
- [ ] Prevent ordinary users from changing assignment ownership or approving their own work unless explicitly authorised by policy.
- [ ] Keep task state and DAK state relationships explicit; do not infer task completion merely from file indexing or attachment upload.
- [ ] Provide accurate pending, in-progress, submitted, completed/approved, and overdue counts.

## 6. User and Admin overview dashboards

### User overview

- [ ] Total assigned tasks.
- [ ] Pending/not started tasks.
- [ ] In-progress tasks.
- [ ] Completed/approved tasks.
- [ ] Tasks due today.
- [ ] Upcoming deadlines.
- [ ] Overdue tasks.
- [ ] Tasks awaiting admin response/review.
- [ ] Recent admin messages and notifications.
- [ ] Personal completion percentage calculated from actual task records.

### Admin overview

- [ ] Total assigned tasks.
- [ ] Pending and in-progress tasks.
- [ ] Completed tasks.
- [ ] Overdue tasks.
- [ ] Tasks awaiting approval.
- [ ] User-wise task and progress summaries.
- [ ] Tasks awaiting user response.
- [ ] Tasks awaiting admin response.
- [ ] Unanswered messages and overdue replies.
- [ ] Timely response performance and average response time.
- [ ] Drill-down links from every metric to the underlying authorised records.

### Dashboard quality

- [ ] Counts must come from backend aggregate queries and respect permissions.
- [ ] Avoid hard-coded/demo counts.
- [ ] Define date/time zone handling consistently.
- [ ] Provide loading, empty, and error states.
- [ ] Ensure responsive and accessible UI.

## 7. Deadline reminders, due-today alerts, and overdue notifications

### Required events

- [ ] Notify the assigned user when a task is assigned.
- [ ] Send configured upcoming-deadline reminders.
- [ ] Show a due-today notification on the due date.
- [ ] Mark an incomplete task Overdue after its due date/time.
- [ ] Send repeat overdue reminders at configured intervals, without spamming.
- [ ] Notify the assigning admin when the user submits work.
- [ ] Notify the user when admin returns, approves, or rejects work.
- [ ] Notify both relevant admin and user about overdue work according to permissions.

### Rules

- [ ] A reminder must not automatically change a task to Completed.
- [ ] An In Progress task may also be Overdue; represent deadline state separately from workflow state where appropriate.
- [ ] Prevent duplicate notifications for the same event and schedule window.
- [ ] Store notification event, recipient, task reference, scheduled time, sent time, delivery status, and error.
- [ ] Use a reliable scheduled worker/automation, not only frontend timers.
- [ ] Respect configured time zone and due-time semantics.
- [ ] Allow authorised configuration of reminder intervals and escalation rules.
- [ ] Provide in-app notification history and read/unread state.

## 8. DAK Register due-date behaviour

- [ ] Capture and persist due date and, where required, due time during DAK registration/assignment.
- [ ] Display the due date on DAK details, task details, user work queue, and admin overview.
- [ ] Notify the assigned user when the DAK is assigned.
- [ ] Show an in-app due-date popup/notification on the due date.
- [ ] Mark overdue when the DAK/task remains incomplete after its deadline.
- [ ] Notify the assigning admin and assigned user about overdue status.
- [ ] Avoid duplicate due-date popups/notifications.
- [ ] Preserve due-date history if the deadline is changed; audit who changed it and why.
- [ ] Define whether a DAK without an assignee or due date is permitted and how it appears in the UI.

## 9. Messages, task communication, and AI response visibility

- [ ] Associate task-related user/admin messages with the correct task/DAK and participants.
- [ ] Allow authorised admins to view relevant user messages and task-related communication.
- [ ] Show when a user asks a question, submits a response, or sends an attachment.
- [ ] Show timestamps and sender identity.
- [ ] Show AI-generated responses in the relevant task conversation/activity view where permitted.
- [ ] Distinguish AI-generated content from human-authored messages.
- [ ] Keep conversation history scoped to the correct user/task and enforce access checks.
- [ ] Do not expose one user's private conversation or documents to another user.
- [ ] Define retention/audit rules for messages and AI conversation references.
- [ ] Notify the appropriate participant about new messages and unanswered requests.

## 10. Timely response monitoring

Admin overview should calculate:

- [ ] Awaiting user response: admin requested information and user has not replied.
- [ ] Awaiting admin response: user sent a message/question and admin has not replied.
- [ ] Responded on time: response received within the configured response target.
- [ ] Late response: response received after the configured target.
- [ ] Average response time.
- [ ] Unanswered messages.
- [ ] Response SLA compliance by task, user, and relevant team where authorised.

Rules:

- [ ] Base metrics on actual message and response timestamps.
- [ ] Define the response clock start/end events and target duration.
- [ ] Handle weekends/holidays only if an explicit business-calendar policy is configured.
- [ ] Exclude system-generated notifications from human response-time calculations.
- [ ] Make metric definitions visible so the dashboard is not misleading.

## 11. Documents page and file operations

- [ ] Retain and complete the Documents page visual redesign as a separate acceptance item.
- [ ] Provide a clear upload panel, metadata fields, status summary, searchable/filterable document table, and responsive layout.
- [ ] Show original filename, format, Section, Category, Subcategory, Pertains To, size, upload date, indexing status, searchable chunk count, and error details where available.
- [ ] Keep individual Preview, Download, and Open in Office actions according to file type and permissions.
- [ ] Ensure stored-file paths resolve correctly for direct uploads and DAK/TASK ingestion assets.
- [ ] Do not report “stored document file is missing” when the authoritative storage path exists.
- [ ] Make retry/reindex actions available to authorised users and show progress/results.
- [ ] Do not promise inline XLSX/CSV preview unless implemented; Office opening/download must still work.
- [ ] For PDF search previews, open the matching page when page markers are available.
- [ ] Keep DOCX/TXT page navigation as a separate capability decision; do not invent page numbers where extraction cannot provide them.

## 12. Office Bridge compatibility

- [ ] Verify Windows protocol registration and bridge executable path.
- [ ] Verify installer parameter handling and document the exact PowerShell command.
- [ ] Test Chrome, Edge, and Brave separately; browser external-protocol prompts may require user approval.
- [ ] Confirm the backend URL configured in the bridge is reachable from the same Windows machine.
- [ ] Verify DAK/TASK ingestion storage paths as well as direct Documents storage paths.
- [ ] Ensure the bridge receives a valid, short-lived, user-authorised ticket and rechecks permissions.
- [ ] Confirm original DOCX/XLSX files open in installed Office-compatible software.
- [ ] Report actionable errors if browser protocol handling, bridge process launch, ticket validation, or file retrieval fails.
- [ ] Document that editing a local working copy does not automatically save changes back to SmartDMS unless a supported upload/version workflow is used.

## 13. Notifications and activity centre

- [ ] Provide a central notification list for task assignments, due dates, overdue events, submissions, approvals, returns, messages, and relevant indexing failures.
- [ ] Support read/unread state and navigation to the related task/document.
- [ ] Enforce recipient visibility and permissions.
- [ ] Make notification generation idempotent.
- [ ] Record delivery failures and allow safe retry.
- [ ] Avoid sending duplicate notifications after worker restarts or repeated API requests.

## 14. Database, migrations, and data integrity

- [ ] Review current schema and migrations before changing tables.
- [ ] Add only necessary migrations; do not re-stamp or recreate existing migrations.
- [ ] Add appropriate foreign keys, indexes, uniqueness constraints, and status checks.
- [ ] Keep SQL as source of truth for assignments, task state, deadlines, messages, permissions, and business metadata.
- [ ] Treat OpenSearch as a derived index with a documented rebuild/repair process.
- [ ] Ensure background jobs use independent database sessions/connections safely.
- [ ] Add transaction boundaries so failed uploads do not leave orphaned metadata or broken attachment links.
- [ ] Keep audit records for assignment, deadline changes, approval decisions, and permission-sensitive actions.
- [ ] Back up before any bulk repair or data migration.

## 15. Testing and release acceptance checklist

### DAK and indexing
- [ ] Register one DAK with Section, Category, Subcategory, Pertains To, assignee, and due date.
- [ ] Attach multiple files of different formats in the same DAK.
- [ ] Verify each attachment has the correct classification and identity metadata.
- [ ] Verify automatic indexing without clicking Retry.
- [ ] Verify all status surfaces agree.
- [ ] Verify searchable chunk counts and useful error messages.
- [ ] Run dry-run and then approved repair against legacy records with missing metadata.

### Search
- [ ] Test full and partial filename search.
- [ ] Test content search for PDF, DOCX, XLSX, CSV, TXT, and supported formats.
- [ ] Test every filter individually with empty text.
- [ ] Test combinations of filters.
- [ ] Test internal officer, internal office, and external contact filtering.
- [ ] Verify filenames and metadata in results.

### Roles and task lifecycle
- [ ] Test with a separate admin account and ordinary user account.
- [ ] Verify user sees only assigned/authorised work.
- [ ] Verify direct API access to admin functions is denied to ordinary users.
- [ ] Assign, start, submit, return, approve, reject, and complete a task.
- [ ] Verify approval queue shows the submitted work.
- [ ] Verify audit history and notifications.

### Deadlines and communication
- [ ] Test assignment notification.
- [ ] Test upcoming and due-today reminders.
- [ ] Test overdue transition and repeat reminder policy.
- [ ] Test user-to-admin and admin-to-user communication.
- [ ] Test AI response visibility according to the final access policy.
- [ ] Verify timely response metrics against known timestamps.

### UI, bridge, and release
- [ ] Review Documents page at desktop and mobile widths.
- [ ] Test preview/download and missing-file handling.
- [ ] Test Office Bridge on Windows with Chrome, Edge, and Brave.
- [ ] Run backend tests and static checks.
- [ ] Run frontend build and tests.
- [ ] Run migration validation against a backed-up test database.
- [ ] Run end-to-end tests against test SQL and OpenSearch.
- [ ] Review CI results and resolve failures before declaring completion.
- [ ] Do not merge PR #1 until explicitly authorised.

## 16. Implementation order and dependencies

1. **Phase A — DAK metadata and indexing integrity:** repair propagation, automatic indexing status, and legacy metadata repair.
2. **Phase B — Search correctness:** partial filenames, metadata-only filters, combined filters, legacy chunk compatibility.
3. **Phase C — Role and permission security:** backend enforcement first, then role-specific navigation and screens.
4. **Phase D — Task assignment and approval lifecycle:** reliable assignment, submission, review, return, approval, and audit history.
5. **Phase E — User and admin dashboards:** accurate task aggregates and drill-downs.
6. **Phase F — Deadline and notification engine:** assignment, upcoming, due-today, overdue, and escalation notifications.
7. **Phase G — Communication and AI visibility:** task-scoped messages, AI response visibility, and notifications.
8. **Phase H — Timely response analytics:** SLA definitions and timestamp-based metrics.
9. **Phase I — Documents UI and Office Bridge verification:** finish visual acceptance and test browser/Windows integration.
10. **Phase J — Full regression and release review:** execute all acceptance tests and document evidence.

Do not start a dependent phase by assuming an earlier phase is correct; verify its acceptance tests first.

## 17. Decisions to confirm before implementation

- [ ] **AI access for ordinary users:** Should users be able to use AI question-answer/search only against documents and tasks they are authorised to access, or should AI be admin-only?
- [ ] **Reminder schedule:** Confirm default reminder intervals (for example, one day before, on due date, and daily after overdue) and whether admins can configure them.
- [ ] **Due time:** Confirm whether deadlines use date-only or date-and-time semantics, and the organisation's configured time zone.
- [ ] **Approval policy:** Confirm which task/DAK categories require admin approval and who is authorised to approve.
- [ ] **Response SLA:** Confirm the target response time for admin and user messages and whether business hours/weekends apply.
- [ ] **Admin visibility:** Confirm whether admins can see all task-linked AI conversations or only conversations attached to work they administer.

---

## Change log

| Date | Change |
|---|---|
| 2026-12-17 | Initial consolidated implementation plan created from the user's reported DAK metadata, role separation, approval, dashboard, reminder, due-date, messaging, AI visibility, and response-monitoring requirements. |
| 2026-12-17 | Fixed the frontend CI purity errors in session timer initialization and documented the evidence below. |

## Implementation log

### Initial safe fixes applied — 2026-12-17

- **`abc2ecc58f79a6fb57b0982597c1e9880bd63daf`** — `backend/app/services/indexing_worker.py`: added section, category, subcategory, filename, document type, Pertains To rank/organisation, and extension metadata to each searchable chunk. This fixes metadata propagation for new indexing runs; existing OpenSearch records still need a safe dry-run repair/reindex implementation.
- **`cf7254d58c44c97eda1613368d51a4605686e36f`** — `backend/app/tasks.py`: ordinary users can no longer read a task solely because they were its assigner; list and detail access now require assignment to that user unless they have organisation-wide `tasks.read_all` permission.
- **`8db6200c061a638390b96da5316d801f912ab9f6`** — `frontend/src/components/Layout.tsx`: ordinary-user navigation is limited to Overview and Work Tasks. Backend permission enforcement remains authoritative.
- **`d312a1caa2e53b7706bbadc60990d95137af807f`** — `backend/tests/test_task_access_scope.py`: added unit coverage for task assignment access boundaries.
- **Verification:** GitHub Actions Backend syntax compile passed on `d312a1caa2e53b7706bbadc60990d95137af807f`; Frontend quality (ESLint + production build) passed; Windows Office Bridge compile/build passed. The backend workflow currently runs syntax compilation, not the full pytest suite. No database/OpenSearch integration tests or live browser tests have been run.
- **Still open:** existing-record DAK metadata repair; search mapping/partial filename and filter integration tests; full task attachment/message/AI object-level authorisation; task-specific admin approval queue; dashboard data; notification scheduler and deduplication; due-date handling and reporting; end-to-end tests. Do not treat this commit group as completion of the phase.


### CI baseline repair — session timer purity

- **Commits:** `1c9f61303cba164cf83b608e6d73bad00eb21d8f` and `8d646d71fec18c3deac5d41fda657d9d4c0a79c0`
- **Files changed:** `frontend/src/App.tsx`
- **Problem:** React Hooks ESLint rejected two `Date.now()` calls used as `useRef` render-time initializers, which caused the frontend quality workflow to fail before its production build.
- **Fix:** Initialize the timer refs with the pure value `0`, initialise timestamps inside the signed-in effect, and reset both refs when a session expires, refresh fails, or the user logs out. This preserves the 15-minute inactivity rule across token refreshes and correctly starts a fresh timer after a later sign-in.
- **Verified:** GitHub Actions Frontend quality passed on commit `8d646d71fec18c3deac5d41fda657d9d4c0a79c0`; `npm ci`, ESLint, and the production build all completed successfully.
- **Not claimed:** This is a CI/session-timer repair only. It does not complete Phases A–J or the end-to-end acceptance checklist. Real browser/session behaviour still requires local integration testing.
- **Dependency note:** The same `npm ci` run reported 12 dependency advisories (10 moderate, 2 critical). No automatic `npm audit fix` was run; dependency upgrades need a separate compatibility review and test pass.

Continue appending commit SHAs, exact test commands, results, and deferred items here. Check requirement boxes only after their acceptance tests have evidence.


### DAK metadata and office-file relationship fixes — 2026-12-17

- **`41431b09ab557f1f228cd616dbb9f59a83004c75`** — `backend/app/services/indexing_worker.py`: resolve each asset's DAK receipt and task relationship from SQL while indexing. Add original DAK subject category/subcategory IDs and names, receipt/task/context IDs, retention type, and attachment role to the OpenSearch document and chunk records.
- **`b817ae2427faca7b24fe0e742b28dae05c2f5d92`** — `backend/app/documents.py` and `backend/app/ingestion.py`: Documents listing resolves DAK classification from the authoritative receipt relationship (rather than treating repository category IDs as subject-master IDs); add an admin-only dry-run-first `POST /api/ingestion/repair-dak-index` endpoint. The endpoint previews up to 500 receipt-linked assets by default and queues the shared idempotent indexer only when `apply=true`. No file re-upload is required.
- **`7376ccaaee6efb9b66445fd268bd2d66703148bc`** — `backend/app/services/indexing_worker.py` and `backend/app/documents.py`: fall back to Office File identity snapshots for older assets whose own Pertains To snapshot fields are empty; resolve office-file linkage from the DAK receipt where the asset link is absent.
- **`965f5d70579735d40961d52e7755f39105c346be`** — `backend/app/office_files.py`: Office File detail lists receipt- and task-linked documents using the authoritative receipt/asset relationship when the legacy central-document office_file_id is absent. The query does not filter by task status, so closing a task does not hide a permanent attachment from its Office File.
- **Verification:** GitHub Actions Backend quality (Python syntax compilation) passed on `965f5d70579735d40961d52e7755f39105c346be`. Earlier frontend and Windows Office Bridge workflows passed on `b817ae2427faca7b24fe0e742b28dae05c2f5d92`; latest runs on the current head are still running at the time of this note.
- **Not yet verified:** live SQL schema compatibility, actual DAK dry-run candidate counts, OpenSearch reindex results, SQL/OpenSearch consistency, and task-close Office File behaviour against an integration database. The repair endpoint has not been invoked; no operational records or files have been changed in this work.


### Task access, review queue, and dashboard groundwork — 2026-12-17

- **`0200a9234565eb83e8996240260b0b4dff398844`** — `backend/app/task_workbench.py`: added object-level assignment checks to task detail, comment creation, and status transitions. Ordinary users must have an active assignment to the task's post; administrator role retains access. Unassigned task IDs return 404 to avoid disclosing another user's records.
- **`96f64adbe4ff3754bac776b352bc13e9629e2668`** — `backend/app/tasks.py`: added permission-protected `GET /api/tasks/approval-queue` for submitted work and `GET /api/tasks/summary` for live task aggregates, including pending, in-progress, completed, awaiting review, overdue, due today, and upcoming.
- **`f1ffaa8afb42dc33e340b7e095bc5809a74ed7f5`** — `frontend/src/pages/WorkTasks.tsx`: added a separate admin task review queue sourced from live task records, with a direct path into the existing task review/attachment/history view.
- **`3dfa3b48844d5c0c12d4823bf53cdc9c03c20c9f`** — `frontend/src/pages/Dashboard.tsx` and `frontend/src/App.tsx`: connected the overview dashboard to the permission-scoped task summary API; removed placeholder task metrics and defined the displayed status groupings.
- **`b5d714e7a9583239d66644ccf1ce80c925704708`** — `backend/app/documents.py`: normalized join operand types for legacy document category/subcategory lookup.
- **`58c1baedd7e289f06288c5db9dc17565826780db`** — `backend/tests/test_task_workbench_access.py`: added positive/negative unit coverage for assigned-user and admin task-workbench access.
- **`674d9969a00dd51ced87e00846993a87389e8125`** and **`45452c2f1df1eab842e3bd20893cc6e1e8385345`** — updated backend CI to install runtime/test dependencies and run pytest, rather than syntax compilation alone. The first pytest run exposed four stale existing test failures (permission tests lacked a user ID/DB override; root test hard-coded an outdated app name). These fixtures were corrected in `7f1f936f86a70643169a59e75668c79bdb074987`.
- **`8a8cdf23fe6dd0f793c3948f6e188b5acf95ff1c`** — removed a React effect state update flagged by ESLint in the new dashboard.
- **Current verification status:** On commit `7f1f936f86a70643169a59e75668c79bdb074987`, backend Python compile passed and the full configured backend unit suite passed: **25 passed, 1 deprecation warning**. The frontend lint/build and Windows Office Bridge workflows for this commit were still running at the time of this note. No live database/OpenSearch integration tests have run.
- **Still open:** approval reject policy and persisted decision state (the current task status model has no confirmed REJECTED status); notification persistence/scheduler/deduplication; DAK due-date capture/reminders; task message and AI conversation policy enforcement; response SLA definition and analytics; search acceptance tests; schema-backed repair dry-run and actual index reconciliation; Office Bridge tests on a real Windows machine.


### Search and receipt access boundaries — 2026-12-17

- **`3a760edcf066012f1150dddf0d696e2546c5a982`** — `backend/app/search.py` and `backend/app/services/opensearch_service.py`: resolve ordinary users' searchable document IDs from SQL ownership and active task assignments, then constrain OpenSearch document and chunk results to that allowed parent-document set. Admin roles retain organisation-wide search. Empty authorised scope is explicitly deny-all.
- **`6b594f9b3c43f6ff7bc875e1c6edb8a923b974db`** — corrected filter normalization so an empty ACL list is preserved rather than accidentally dropped.
- **`ffdec3e9f0349c3720abc463da7918ba49fbf0b3`** — `backend/tests/test_search_access_scope.py`: added tests for admin scope, ordinary-user scope, empty-scope deny-all, and OpenSearch ACL filter generation.
- **`884ca751f06be4a859b8efda157571c789b964c6`** — `backend/app/receipts.py`: ordinary-user receipt list and detail now require a receipt assigned to that user directly, through an active assigned post, or through a task assigned to them. Unauthorised receipt IDs return 404.
- **`396fb8dafc783e1a5adc4ad3f2ed91a196f3c129`** and **`0535130be4128b5016bad1af107d6e844371aa8f`** — tightened ingestion and legacy attachment access so non-admin task/DAK file access is based on the actual assignee rather than merely being the assigning user.
- **`09a8b4582c7476b17c888ba545183d2c341834f3`** — passed the auth token to both Overview dashboard render paths so the dashboard can request its scoped summary API.
- **Verification:** Backend compile and pytest passed on `396fb8dafc783e1a5adc4ad3f2ed91a196f3c129`: **30 passed, 1 deprecation warning**. Backend CI passed again on `0535130be4128b5016bad1af107d6e844371aa8f`. Frontend build on the earlier dashboard commit exposed a missing token prop in the fallback route; corrected in `09a8b4582c7476b17c888ba545183d2c341834f3`, whose frontend workflow is running.
- **Not yet verified:** SQL query compatibility against the deployed `smartdms_rebuild` schema, real OpenSearch ACL behaviour, and browser/API tests with separate admin and ordinary-user accounts. These are required before treating the security phase as accepted.


### Receipt access regression coverage — 2026-12-17

- **`7695f2389354b1eb0a11b4546e238677b362da55`** — `backend/tests/test_receipt_access_scope.py`: added unit tests for administrator access, assigned-user access, and denial of unassigned receipt access.
- **Verification:** Backend CI on this commit passed Python compilation and **33 tests passed, 1 deprecation warning**. Frontend quality (ESLint + TypeScript/Vite build) and Windows Office Bridge both passed on the immediately preceding frontend code commit `09a8b4582c7476b17c888ba545183d2c341834f3`; the receipt test commit changes backend tests only.
- **Release caution:** These are unit and build checks. They do not replace the required live database/OpenSearch checks, separate-account permission tests, or Windows browser/Office tests.


### Task rejection workflow — 2026-12-17

- **`e7a4c91d2b60` migration** — `backend/migrations/versions/e7a4c91d2b60_allow_rejected_task_status.py`: additive Alembic migration extends the existing `work_tasks_status_check` to include `REJECTED`. Existing rows are not rewritten. Downgrade refuses to proceed if rejected task records exist, preserving workflow history.
- **`a7e662c8e3a7d52b5857a7fe0e1fa025f97b58de`**, **`1625a49092d0efff2563bad46ce8d8f95d07804a`**, and **`14ae0d10d03cb16801a1906952c4c7b70dfdb6e8`** — `backend/app/tasks.py`: add an admin-only `reject` action from `SUBMITTED` to `REJECTED`, require a reason, write the decision to the existing task event history, set `reviewed_at`, and exclude rejected tasks from active deadline counts. Rejection is terminal; no silent conversion to `RETURNED`.
- **`76001fb968ad9356b4c02137d7febf4880829c24`** — add the migration described above.
- **`d200f8e83142687d783057ddb24226a1e9639222`** and **`726f7289576c10d9fb804174ec08cc7057e44932`** — `frontend/src/pages/WorkTasks.tsx`: add an admin-only rejection action and required reason input; display REJECTED status as terminal and exclude it from open-task counts.
- **`3b49525304994e959d411a0e88143ebf1cd49065`** — add API contract tests for accepted `reject` action and invalid actions.
- **Not yet verified:** migration has not been applied to any database; backend/frontend CI for these new commits has not yet returned. Do not treat rejection as production-ready until migration and full workflow tests pass.
- **Still open:** persistent notifications and scheduled reminder generation; DAK due-date reminders; response SLA definitions/metrics; audit of all AI/conversation routes (the currently registered FastAPI routers do not include an AI/chat router); and real DB/OpenSearch/Windows integration verification.


### IST notifications, response SLA and attachment access hardening — 2026-12-17

- **`96848af90e7a2d854ce4ab38315d9ff72aad51f2`** — add `notifications` table with recipient, task/DAK references, timestamps, read state, and unique deduplication key; add indexes for notification lookup and task/DAK due-date scans. This is a new additive Alembic migration after the task rejection migration.
- **`e78840abffa6fe0562995a3588f2c26475573046`** and **`dfc473753f3fa75a7a54b1530f28e23402064c34`** — add recipient-scoped notification list, unread count, mark-read, mark-all-read APIs and register the router.
- **`0a9d03e651fc6a3d0242200d9765ab06a544ce23`**, **`7c98d1b8edee08ed7e66df76846c9db9bf905e81`**, **`8c4779c8377957d89140b71c90dc721ba315d5b5`**, and **`523754d72e38e69d8df175a5b61d9f9344fbcfc1`** — add a separate one-shot reminder worker. It uses Asia/Kolkata calendar dates, 24-hour task reminders, due-today reminders from 09:00 IST, and once-per-IST-day overdue reminders for non-final tasks; overdue tasks also notify active admins. DAK date-only reminders go one day before and on the due date to direct owners, linked task assignees, and active users assigned to the receipt's post. Unique keys make reruns idempotent. The worker is not embedded in FastAPI; the host scheduler must run it every 15 minutes.
- **`fcf95a4caf0d0a45ce6964b4fece61bddf87b644`**, **`39c2d66b9d3f7ecfb57c22afd3eb322939c27692`**, **`b673fbe5268211345023947c418e8518aeed038f`** — task assignment/submission/review decisions now create in-app notifications in the same transaction; admins can send public task questions/responses; response metrics calculate unanswered questions, on-time/late responses and average elapsed response hours, with a per-task/assignee breakdown. Target is configurable via `SMARTDMS_RESPONSE_SLA_HOURS` (default 24 elapsed hours; weekends/holidays are not excluded).
- **`81dae6f0ae27626a0f3180f06dd2860411f528c6`**, **`03e4b2614204bd69c1e19b2dde94f86e7918a934`**, **`061469a9187ef7682a024d9538d3d378bace914d`**, **`74ac1f00a1cee56c448d2dd275408db8f198c8f7`**, **`a73e9b66bc624f72553061595cb177ffb4f8b1fe`**, **`f9edf54c4c85dd6ae4b2a7b2c83c0b4d8ccbb199`**, and **`dfad2dc9f95e3fdc007728667b7840cf665bed8f`** — add the top-bar notification centre, IST timestamps/deadline entry, public admin-to-user task messaging, and admin response metrics on the dashboard.
- **`6f25cce347b15aa820de3ff22f58a6d33900f64e`**, **`1e7af3060cfd076dea0faa3b6d2d25653b1b113c`**, **`1912f08380ee5906784e870bf5cb4982120f9006`**, and **`e0bad9e2206a3dbe774e0a9cf3c6377728442fd3`** — close a legacy attachment access gap: direct uploads are owner-only for ordinary users; DAK access follows created-for, task assignment, or active post assignment; cross-owner asset linking is blocked; missing/unknown file context is deny-by-default.
- **`7763c4085d15a78b03de73ea9921c1b5089c524c`** — recognize all supported admin roles in Documents APIs.
- **`864103c92b11d68517900f40b93489b7e0cb2221`** — include DAK created-for users and active assigned-post users in the SQL-derived search ACL.
- **`36259431f85ed2d6a70fe0b6d6373cdfb4e1d882`**, **`1d3c80d4f70708ff430ceb315b9585131f65d0d9`**, and **`d1aff33d37368dd9a88c116f5fa8a806e3e7bbae`** — add worker idempotency/reminder and legacy attachment access regression tests.
- **`63e6ca0fa2e76aa9cdf2cf3b8487b74c79cc0e48`** — backend CI now compiles Alembic migration modules and generates offline migration SQL before running pytest.
- **Operational deployment required:** apply migrations only after backup/change approval, then schedule `python -m app.notification_worker --once` every 15 minutes in Windows Task Scheduler (or an equivalent host scheduler). See `docs/NOTIFICATIONS_AND_RESPONSE_SLA.md`.
- **Not yet verified:** CI for this latest commit group has not returned a run result in this session; no Alembic migration was applied; no real DB notification delivery, scheduler restart, role-separated API test, or live OpenSearch integration test has been run. Do not mark the notification/SLA checklist complete until these tests pass.
- **Still open:** production-safe migration and integration validation; DAK-only overdue completion policy (no verified receipt terminal-state mapping, so no automatic DAK overdue notices are generated without a linked overdue task); AI/chat visibility (no AI/chat router is currently registered); full search filename mapping/performance acceptance; Documents UI visual acceptance; and real Windows Office Bridge tests on the target machine.


### Finalized-task upload guard and ACL regression coverage — 2026-12-17

- **`db5f37f474ed36a30f35959bee6ac01c02bc0cb6`** and **`fa36333102a72038ad82903f1cdc31d78ebe4467`** — prevent new task/task-note attachment uploads or legacy links after APPROVED, CLOSED, or REJECTED. Existing attachment downloads and Office File history remain available because read access does not reject finalized tasks.
- **`935275c3b83e799d136a01270693ae928bbac171`** — clarify the finalized-task note API error.
- **`cc50b43e0bdb65e37b26aa9461e2c452fed6f276`** — add tests for finalized-task upload restrictions.
- **`c607ab4dd24e615edfc3a45549b455f137c823ec`** — add regression coverage that SQL search scope includes DAK created-for users and active post assignments.
- **Latest code and docs are pushed to the PR head.** CI has not returned new runs for these commits through the GitHub workflow-run lookup; only the previously verified baseline remains confirmed. No database migration or scheduled worker has been executed.


- **`227b4e4b5580b4f96ffd9931126aaa5f8858bd66`** — align DAK attachment upload authorization with receipt access rules: direct created-for user, active task assignee, or active post assignee. This prevents the upload endpoint from being stricter than the DAK detail/download permission model.
- **Latest verified backend run on the immediately preceding head `2754c468bc539bb3d73c234d772cfb3c1a5e56a4`:** Alembic offline migration SQL generation passed and pytest reported **53 passed, 1 deprecation warning**. The additional DAK upload ACL commit is newer and still needs a fresh CI run.


- **`508e67282b8c529486afbb8297321fcf7d55a324`** — align overdue reminders with the dashboard definition: a task becomes overdue immediately after its actual due timestamp (interpreted/displayed in IST), including later on the due date, rather than waiting until the next calendar day.
- **`4e8cd0d6be85979aa522d1babdf65be99950114c`** — add a regression case for a task that becomes overdue earlier on the same IST calendar day.


### CI verification after IST and ACL changes — 2026-12-17

- **Backend quality** on PR head `d8d1e49a11bd58656d6aaf28787d16dc85e88b97`: Python compile of application and migrations passed; Alembic offline SQL generation passed through the full chain `bbe51847fa6e → c9d7e4a12f60 → d4e8a21f6c90 → e7a4c91d2b60 → f2b8d6c41a90`; pytest **53 passed, 1 warning**.
- **Frontend quality** on head `95c263646e1008719be3f64ae90fe6ac7d95d4ef`: `npm ci`, ESLint, and production build passed. This head contains the final frontend changes; subsequent commits changed only backend/docs.
- **Windows Office Bridge** on head `95c263646e1008719be3f64ae90fe6ac7d95d4ef`: companion source compilation, executable build, and artifact upload passed. No Windows source changed after this run.
- The PR head is `d8d1e49a11bd58656d6aaf28787d16dc85e88b97`; PR #1 remains open, draft, and unmerged.
- These are CI/unit/offline migration checks. They do not validate a live database upgrade, OpenSearch data, host scheduler execution, separate real user accounts, or an actual Windows desktop with installed Office software.


- **`e673863f1933f2f57ca2884391e6c0ab4d1858df`** — add a Windows Task Scheduler registration script for the 15-minute notification worker. It uses the backend virtual-environment Python executable and current interactive account by default; unattended deployments must configure a dedicated service account.
- **`0b91fd4644632b42b175608670f3e323330f7928`** — document the one-command scheduler setup and service-account caveat. The scheduled task has not been installed on the user's machine.


- **`692da910448480aea96f329f39faf7f7aecf0444`** — Windows Office Bridge workflow now parses the notification Task Scheduler PowerShell script with PowerShell's language parser, so script syntax is checked in Windows CI.


- **`aec4ebae8ff34910b99e306e4dbebfb3f7991b83`** — make the Task Scheduler helper resolve its default backend virtual-environment Python path after the backend path is validated.
- **`c9ee39c02ef496c543fc9ee48ec37a9c51e32132`** — add rotating worker logs at `backend/logs/notification-worker.log` (5 MB, three backups), plus standard output and exception logging for scheduled-run diagnostics.
- **`c698cc1938a4ab3717c625566f76c28e25a3a1ef`** — document the worker log path and monitoring guidance.
- These worker/script refinements are newer than the previously passing CI runs and require the final CI refresh.


### Legacy search credential cleanup — 2026-12-17

- **`268fbbd928480201b5ab035943f778ba86ab8fd7`** — remove the embedded legacy Elasticsearch/OpenSearch account details from `backend/app/services/document_ingestion.py`. The legacy client now uses `opensearch_host`, port, TLS, verification, username, password, and index name from application settings.
- **Deployment action required:** rotate the previously embedded OpenSearch credential in the actual OpenSearch service and deployment secret store before deploying. This code change does not rotate credentials or change any live service.
- **Not yet verified:** the legacy ingestion helper is not part of the primary indexing worker; backend CI must validate imports/compilation after this change.


### Office File object-level access — 2026-12-17

- **`0be8bf6f2d50a906c5ba57c6745475d1705a4148`**, **`56b1ef9102d4a7878eef81e058db9650d1c6768b`**, and **`4e841113275342bdbf3292645f39bff84e59f78b`** — scope Office File list, suggest, Pertains To summary, and detail APIs to creator/created-for owner, active responsible-post assignees, linked DAK owners/assignees, and direct legacy workflow task assignees. Administrator role checks now cover all supported admin roles. This prevents an ordinary user with the generic `files.read` permission from enumerating every Office File.
- **`4c2300a6e5867779462a122a9c5b05efc6929ff6`** and **`21bb1aab792bd25cd227dbe60ce822755cdc14c1`** — add regression tests for the Office File object-level access predicate.
- **Not yet verified:** live SQL schema and user/post assignment behaviour; latest backend CI is required before accepting this access change.


- **`96bfa4a547630176a02319a5ba5b30cc9e8de66e`** — bound the reminder worker's task scan to tasks due within the next 24 hours or already overdue; the migration adds the supporting due/status index.


### Latest CI verification — 2026-12-17

- **Backend quality** on head `97439edc2860de45dc68ad7419f776d4f7d79dfd`: application/migration compilation passed, Alembic offline SQL generation passed, **57 pytest tests passed, 1 warning**. This head includes the credential cleanup, Office File access scope, and bounded notification scan.
- **Frontend quality** on head `d47e13089c29d77a136376e5d72e2fedbd44fb69`: npm install, ESLint, and production build passed. No frontend source changed after this head.
- **Windows Office Bridge** on head `97439edc2860de45dc68ad7419f776d4f7d79dfd`: PowerShell scheduler script parse, bridge source compile, executable build, and artifact upload passed.
- `npm ci` reports **12 dependency advisories (10 moderate, 2 critical)**. No automatic dependency upgrades were made; a separate compatibility review is still required.
- These checks do not replace a live SQL migration, live OpenSearch ACL/reindex test, host scheduler execution, role-separated end-to-end tests, or real Windows Office application testing.
