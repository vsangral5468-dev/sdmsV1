import os
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import create_engine, text
from sqlalchemy.exc import SQLAlchemyError

# 1. Find the exact path to the .env file
BASE_DIR = Path(__file__).resolve().parent.parent
ENV_PATH = BASE_DIR / ".env"

# 2. Force load it from that exact path
load_dotenv(dotenv_path=ENV_PATH)

print(f"DEBUG: Loaded .env from {ENV_PATH}")
print(f"DEBUG: DAK_DIARY_PREFIX = '{os.getenv('DAK_DIARY_PREFIX')}'")

from app import attachments, ingestion, search
from app.admin_master_data import router as admin_master_data_router
from app.admin_users import router as admin_users_router
from app.approvals import router as approvals_router
from app.auth import router as auth_router
from app.config import settings
from app.contacts import router as contacts_router
from app.dispatch import router as dispatch_router
from app.documents import router as documents_router
from app.draft_approvals import router as draft_approvals_router
from app.drafts import router as drafts_router
from app.marking import router as marking_router
from app.notifications import router as notifications_router
from app.office_files import router as office_files_router
from app.office_open import router as office_open_router
from app.office_notes import router as office_notes_router
from app.ng_help_desk import router as ng_help_desk_router
from app.requested_data_records import router as requested_data_records_router
from app.miscellaneous_tables import router as miscellaneous_tables_router
from app.organization import router as organization_router
from app.rebuild_readiness import router as rebuild_router
from app.receipts import router as receipts_router
from app.task_workbench import router as task_workbench_router
from app.tasks import router as tasks_router

app = FastAPI(title=settings.app_name, version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:3000",
        "http://127.0.0.1:3000",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request, exc):
    return JSONResponse(
        status_code=422,
        content={
            "detail": "Validation failed",
            "errors": [
                {
                    "field": ".".join(str(loc) for loc in error["loc"]),
                    "message": error["msg"],
                    "type": error["type"],
                }
                for error in exc.errors()
            ],
        },
    )


# Include routers (cleaned up duplicates)
app.include_router(auth_router)
app.include_router(tasks_router)
app.include_router(notifications_router)
app.include_router(admin_users_router)
app.include_router(documents_router)
app.include_router(rebuild_router)
app.include_router(receipts_router)
app.include_router(admin_master_data_router)
app.include_router(drafts_router)  # <-- This handles /api/drafts
app.include_router(office_files_router)
app.include_router(office_open_router)
app.include_router(office_notes_router)
app.include_router(draft_approvals_router)
app.include_router(organization_router)
app.include_router(search.router)
app.include_router(marking_router)
app.include_router(task_workbench_router)
app.include_router(approvals_router)
app.include_router(dispatch_router)
app.include_router(contacts_router)
app.include_router(ng_help_desk_router)
app.include_router(requested_data_records_router)
app.include_router(miscellaneous_tables_router)
app.include_router(attachments.router)
app.include_router(ingestion.router)


@app.get("/", tags=["System"])
def root():
    return {"application": settings.app_name, "docs": "/docs"}


@app.get("/health", tags=["System"])
def health():
    return {"status": "healthy", "database_configured": bool(settings.database_url)}


@app.get("/health/database", tags=["System"])
def database_health():
    if not settings.database_url:
        raise HTTPException(status_code=503, detail="Database is not configured")
    engine = create_engine(settings.database_url, pool_pre_ping=True)
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        return {"database": "connected"}
    except SQLAlchemyError as exc:
        raise HTTPException(
            status_code=503, detail="Database connection failed"
        ) from exc
    finally:
        engine.dispose()
