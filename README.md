# SmartDMS V1

## Project baseline and source of truth

This repository is the active V1 application. Preserve the working baseline and make changes only after inspecting the exact implementation and its database contracts.

The following existing workflows are protected and must not be rewritten as part of Work Tasks work:

- DAK Register — full existing workflow.
- Miscellaneous Tables.
- Direct Document Upload.
- Reports.

The previous `vsangral5468-dev/SmartDMS` repository is a **reference only**. Its frontend may be inspected for reusable UI patterns and components, but code must not be copied blindly. Confirm API contracts, types, imports, dependencies, permissions, and database compatibility before reusing anything.

## Development environment

- Backend: FastAPI / Python.
- Frontend: React, TypeScript, Vite.
- Database: PostgreSQL 16.
- Search: OpenSearch 2.15.
- Local development is Windows-based.

### Start backend (PowerShell)

```powershell
Set-Location F:\SmartDMS\backend
py -m poetry run uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

If `py` is unavailable, use `python -m poetry`.

### Start frontend (PowerShell)

```powershell
Set-Location F:\SmartDMS\frontend
npm run dev -- --host 127.0.0.1
```

- Frontend: http://127.0.0.1:5173
- API: http://127.0.0.1:8000
- API documentation: http://127.0.0.1:8000/docs

Never commit credentials, tokens, private keys, or real environment secrets.

---

# Work Tasks — approved requirements and implementation roadmap

## 1. Purpose and scope

Implement the Work Tasks workflow in V1 without disturbing the protected modules listed above. Work Tasks must connect an assigned user, an existing Office File, an optional registered DAK, two distinct contact roles, task details, and task attachments.

This section is the functional specification and change-control reference for the Work Tasks implementation.

## 2. Roles and permissions

- Only an Admin may create a Work Task.
- An Admin may assign a task to an eligible Admin or regular user.
- The assignee can access and work on tasks assigned to them, subject to authorization rules.
- Users with the appropriate all-task permission may view/manage all tasks.
- Creation, assignment, review, rejection, approval, closure, and attachment permissions must be enforced by backend APIs. Hiding a frontend control is not authorization.
- The backend must validate that the selected assignee is active and eligible.

## 3. Office File selection and automatic "File pertains to"

The task creator must select an existing Office File.

After an Office File is selected:

- Automatically retrieve and display the **Pertains To** contact already stored on that Office File.
- This value is read-only in the Work Task form. Do not ask the task creator to select it again.
- Use the persisted Office File relationship as the source of truth; do not accept a manually supplied replacement contact from the task form.
- If the Office File has no Pertains To contact, display a clear "Not recorded on this Office File" state. Do not invent or silently substitute a contact.
- Preserve the selected Office File relationship on the task.

The Office File's Pertains To contact is distinct from the contact who issued/originated the task.

## 4. Optional registered DAK reference

A task may relate to an Office File even when it is not related to a registered DAK.

Selection sequence:

1. Select an existing Office File.
2. Choose a registered DAK belonging to that Office File, or explicitly choose **No Reference**.
3. If a DAK is selected, the backend must verify that it belongs to the selected Office File.
4. If **No Reference** is selected, save the task with the Office File link intact and a null/absent DAK reference.

"No Reference" means no registered DAK is linked. It does **not** mean the task is unlinked from an Office File.

## 5. Two independent contact roles

The task form must display and store these as separate roles:

### A. File pertains to

- Derived automatically from the selected Office File's existing Pertains To contact.
- Read-only in the Work Task form.
- Never reused as the task issuer/originator field.

### B. Task issued by

- The person or organization from whom the task was received or originated.
- Selected independently by the Admin creating the task.
- Must support both internal and external contacts using the existing contact records and identity-scope model.
- Must be stored separately from the Office File's Pertains To contact.

Use clear labels in the UI and detail view so these two meanings cannot be confused.

## 6. Task creation form — required selection order

1. Task information: title, instructions, priority, due date.
2. Office File: search and select an existing file; show its file number and subject.
3. File pertains to: automatically display the contact stored on the selected Office File.
4. Registered DAK: select a DAK belonging to that file, or choose No Reference.
5. Task issued by: select an internal or external contact.
6. Assign to: select an eligible Admin or user.
7. Attachments: add multiple files and configure metadata per file.
8. Review: show all selections and details before creating the task.

Changing the selected Office File must refresh its automatically derived Pertains To contact and the available DAK list. Clear any previously selected DAK that does not belong to the newly selected Office File.

## 7. Attachments and document ingestion

- Allow multiple attachments during task creation.
- Each attachment must have its own retention setting: Temporary or Permanent.
- Each attachment must have its own Index in Search choice.
- Use the existing shared document upload/ingestion pipeline. Do not create a parallel storage or indexing implementation.
- Preserve attachment-to-task association and audit metadata.
- Enforce attachment restrictions in the backend as well as the UI.
- Do not allow new attachments after a task reaches APPROVED, CLOSED, or REJECTED.

## 8. Task lifecycle, review, and audit

The workflow must preserve valid existing transitions and support:

- Assignment and acknowledgement.
- Work in progress, including blocked status where supported.
- Submission for review.
- Reviewer/Admin approval or rejection.
- Mandatory rejection reason.
- Resubmission/return handling where supported by the existing workflow.
- Closure where authorized.
- An auditable event history recording actor, action, timestamp, and relevant reason/details.

Do not remove or rename existing statuses without first proving compatibility with the database constraints, existing data, APIs, and frontend.

## 9. Frontend reuse policy

The current V1 frontend is the target. The recent `SmartDMS` repository may be used as a visual/interaction reference because its frontend has been identified as a preferred reference by the project owner.

Before reusing a component or page:

- Compare the exact source and target versions.
- Confirm the component's API paths, request/response shapes, types, authentication handling, and permission assumptions.
- Confirm all imports and shared dependencies exist in V1.
- Reuse only the necessary Work Tasks UI/components and compatible patterns.
- Keep V1 navigation, styling conventions, and protected module screens intact.
- Do not replace the entire frontend or copy unrelated modules.

## 10. Implementation roadmap and verification gates

### Phase 0 — Baseline and repository inspection

- Confirm the active V1 branch and current commit.
- Inspect V1 Work Tasks frontend/backend, tests, migrations, task tables, Office File fields, contact identity scope, DAK relationships, and upload pipeline.
- Compare the reference repository's Work Tasks frontend with V1.
- Record exact files to be changed and files explicitly out of scope.

**Gate:** No code changes until the file-level impact list and schema/API dependencies are understood.

### Phase 1 — Data and API contract

- Map the existing task, Office File, receipt/DAK, contact, user, attachment, and audit structures.
- Determine whether existing columns can represent Office File ID, optional receipt/DAK ID, issuer contact ID, and derived Pertains To contact.
- Prefer existing relationships where they accurately represent the requirement.
- If schema changes are necessary, design the smallest additive and reversible migration.
- Define request/response contracts and validation rules before frontend wiring.

**Gate:** No guessed column names or destructive schema changes.

### Phase 2 — Backend rules

- Restrict task creation to Admins.
- Validate assignee eligibility.
- Require an existing Office File.
- Derive Pertains To from the selected Office File.
- Permit a null DAK reference; validate ownership when a DAK is selected.
- Validate the independent Task Issued By contact, including internal/external identity scope.
- Enforce task access, lifecycle, review, rejection reason, and attachment rules server-side.

**Gate:** Backend tests cover allowed and denied cases.

### Phase 3 — Frontend integration

- Preserve the preferred V1 visual design and reuse only compatible reference components.
- Implement the exact selection order documented above.
- Refresh derived Pertains To contact and DAK options when the Office File changes.
- Add a clear No Reference option.
- Keep Task Issued By independent and support internal/external contact selection.
- Support eligible assignee selection and per-file attachment settings.
- Keep existing Work Tasks list, detail, notes, history, and actions working.

**Gate:** Type-check and frontend build pass; no unrelated page replacement.

### Phase 4 — End-to-end and regression testing

Test at minimum:

- Admin creates and assigns a task to an Admin.
- Admin creates and assigns a task to a regular user.
- Non-Admin task creation is rejected by the API.
- Office File Pertains To contact is automatically displayed and cannot be overridden by task input.
- Office File without a Pertains To contact is handled clearly.
- Task linked to a valid DAK belonging to the selected Office File.
- Task linked to an Office File with No Reference.
- DAK belonging to a different Office File is rejected.
- Internal and external Task Issued By contacts.
- Multiple attachments with independent retention and Index in Search settings.
- Assigned-user access and all-task permission boundaries.
- Review, mandatory rejection reason, resubmission, approval, closure, and event history.
- Attachment additions blocked after APPROVED, CLOSED, and REJECTED.
- Existing DAK Register, Miscellaneous Tables, Direct Document Upload, and Reports regression checks.

**Gate:** Report separately which tests ran, which passed, and which could not be run because the local database/environment was unavailable.

### Phase 5 — Delivery

- Review the final diff and changed-file list.
- Confirm protected modules were not modified unless a narrowly required shared dependency is documented.
- Commit only the reviewed Work Tasks changes and documentation.
- Report commit/branch, tests, migration instructions, and remaining risks.
- Do not claim local database or end-to-end validation unless it was actually performed.

## 11. Non-negotiable safety rules

- No broad database reset.
- No destructive schema replacement.
- No blind migration stamping or migration-history rewriting.
- No unrelated DAK Register, Miscellaneous Tables, Direct Upload, or Reports refactoring.
- No blind copying from the reference repository.
- No secrets in Git.
- No claims of tests or local validation that were not actually run.
- Inspect before editing; make focused changes; review the diff before committing.

## 12. Completion definition

Work Tasks is complete only when the agreed form sequence, relationships, permissions, attachments, lifecycle, audit history, and regression checks are implemented and evidenced. Documentation alone does not mean the feature is implemented.
