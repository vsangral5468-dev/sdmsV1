# SmartDMS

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
