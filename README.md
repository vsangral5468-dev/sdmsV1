<<<<<<< HEAD
﻿# SmartDMS

Native Windows development foundation:
- backend: FastAPI + Poetry
- frontend: React + TypeScript + Vite
- database target: PostgreSQL
- document storage target: local filesystem vault

## Start backend (PowerShell window 1)

```powershell
Set-Location F:\SmartDMS\backend
py -m poetry run uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

If `py` is unavailable, use `python -m poetry`.

## Start frontend (PowerShell window 2)

```powershell
Set-Location F:\SmartDMS\frontend
npm run dev -- --host 127.0.0.1
```

Frontend: http://127.0.0.1:5173
API: http://127.0.0.1:8000
API docs: http://127.0.0.1:8000/docs

This is a tested scaffold, not a production-ready DMS. Authentication,
authorization, PostgreSQL connectivity, migrations, document upload,
malware scanning, audit trails, backup/restore and workflow controls
must be implemented and tested before confidential data is used.
=======
# sdmsV1
# SmartDMS V1 — Master Recovery & Development Instructions

## 1. Source of Truth

- This repository is the fresh V1 project.
- The morning backup restored from `D:\` to `E:\SmartDMS` is the original working baseline.
- Do not copy code blindly from the previous GitHub repository.
- Previous repository and its history are reference-only. Do not modify or merge them into V1 unless explicitly instructed.
- Preserve the original morning baseline and its working functionality.

## 2. Primary Objective — PostgreSQL Schema Recovery

The main task is to reconstruct and reconcile the complete PostgreSQL schema with the morning project code.

Inspect:

- All SQLAlchemy models.
- All Alembic migration files.
- Migration revision history and dependencies.
- Foreign keys and relationships.
- Primary keys and unique constraints.
- Check constraints and indexes.
- Defaults, nullable fields, sequences and enums.
- Database initialization and configuration.

Create a complete, consistent and reproducible PostgreSQL schema.

Expected deliverables:

- `schema.sql` — schema-only SQL export/reconstruction.
- Corrected and reconciled Alembic migrations.
- Schema documentation.
- Migration validation report.
- Clear record of any assumptions or unresolved differences.

## 3. Existing PostgreSQL Reference

Known local environment:

- PostgreSQL 16
- Host: localhost
- Port: 5432
- Database: `smardms_rebuild`
- Existing Alembic revision: `d7e4a91c2f60`

The user has previously supplied table inventory and selected constraints. Use these as reference evidence, not as a substitute for complete schema inspection.

Never expose credentials or secrets in Git.

## 4. OpenSearch Reference

- Local OpenSearch version: 2.15.0
- Host: localhost
- Port: 9200
- HTTP connection
- Document index: `smartdms_documents`
- Chunk index: `smartdms_chunks`

Inspect and preserve existing indexing functionality.

## 5. Development Rules

- Work directly on the V1 repository.
- Inspect existing code before changing it.
- Do not invent database columns or constraints without evidence.
- Prefer safe, additive migrations where possible.
- Never run destructive migrations against the user's database without explicit approval.
- Preserve existing frontend and backend functionality.
- Do not repeatedly ask the user for information already supplied.
- Do not request unnecessary terminal output.
- Verify changes with tests, lint and build where possible.
- Commit meaningful, tested changes to GitHub.

## 6. Priority Order

1. Inspect the complete morning baseline.
2. Reconstruct the PostgreSQL schema.
3. Reconcile SQLAlchemy models and Alembic migrations.
4. Validate migration history and schema compatibility.
5. Validate backend functionality.
6. Validate frontend functionality.
7. Validate Work Tasks, Drafts, DAK and document workflows.
8. Validate OpenSearch integration.
9. Document final results and unresolved issues.

## 7. Completion Standard

Do not claim that schema recovery or migration is complete until the actual evidence supports it.

Clearly distinguish:
- Code inspection completed.
- Schema reconstructed.
- Migration validation passed.
- Actual PostgreSQL migration tested.
- Application end-to-end testing passed.

**Primary mission: Recover and stabilize the PostgreSQL schema for the original morning SmartDMS project without damaging its baseline.**
>>>>>>> 03215fece2fb304ef895a5bba393cf289a570f82
