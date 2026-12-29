import logging
from contextlib import asynccontextmanager

from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory

from fastapi import FastAPI, Depends, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.api import trust, workspace, exchange, security_reports
from app.api.submissions import router as submissions_router
from app.api.superadmin import router as superadmin_router
from app.api.admin import router as admin_router
from app.api.auth import router as auth_router
from app.api.documents import profile_router as org_public_profile_router
from app.api.documents import router as documents_router
from app.api.invitations import router as invitations_router
from app.api.onboarding import router as onboarding_router
from app.api.organizations import router as organizations_router
from app.api.public import router as public_router
from app.core.config import settings
from app.core.request_controls import RequestControls
from app.db.errors import database_error
from app.db.database import engine
from app.db.database import get_db
from app.services.sentinel_service import sentinel_service
from app.services.sentinel_v2_service import sentinel_v2_service

logger = logging.getLogger("trustdesk.db")
EXPECTED_HEADS = set(ScriptDirectory(str(settings.backend_dir / "migrations")).get_heads())


def schema_current(connection):
    applied = MigrationContext.configure(connection).get_current_heads()
    return bool(EXPECTED_HEADS) and set(applied) == EXPECTED_HEADS


@asynccontextmanager
async def lifespan(_: FastAPI):
    if settings.app_env == "development":
        try:
            with engine.connect() as connection:
                if not schema_current(connection):
                    logger.error(
                        "Database revision mismatch. Check alembic current and alembic heads "
                        "in backend, then apply pending migrations with alembic upgrade head."
                    )
        except SQLAlchemyError as exc:
            logger.error(
                "Startup database check failed (%s). Check /health/database.", type(exc).__name__
            )
    if settings.sentinel_active_version == "v1":
        sentinel_service.load_model()
    else:
        sentinel_v2_service.load_model()
    from app.services import malware,privacy
    from app.services.document_classifier import classifier
    classifier.load()
    privacy.load()
    malware.health()
    try:
        yield
    finally:
        engine.dispose()


# Create FastAPI application
app = FastAPI(
    title="TrustDesk API",
    description="Secure Multi-Tenant Document Intelligence Platform",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_exception_handler(SQLAlchemyError, database_error)
app.add_middleware(RequestControls)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["Authorization", "Content-Type", "X-SuperAdmin-Token"],
    expose_headers=["X-Has-More"],
)

app.include_router(exchange.router)
app.include_router(security_reports.router)
app.include_router(workspace.router)
app.include_router(trust.router)
app.include_router(trust.admin)
app.include_router(submissions_router)
app.include_router(superadmin_router)
app.include_router(auth_router)
app.include_router(organizations_router)
app.include_router(onboarding_router)
app.include_router(admin_router)
app.include_router(invitations_router)
app.include_router(documents_router)
app.include_router(org_public_profile_router)
app.include_router(public_router)


@app.get("/")
def root():
    return {"message": "Welcome to TrustDesk API", "status": "running"}


@app.get("/health")
def health_check():
    return {"status": "healthy", "application": "TrustDesk"}


@app.get("/health/database")
def database_health(db: Session = Depends(get_db)):

    vector = db.scalar(text("SELECT EXISTS(SELECT 1 FROM pg_extension WHERE extname='vector')"))
    if not schema_current(db.connection()) or not vector:
        raise HTTPException(503, "Database setup is incomplete. Check migrations.")
    return {"status": "connected", "pgvector_enabled": True}


@app.get("/health/ready")
def readiness(db: Session = Depends(get_db)):
    database_health(db)
    service = sentinel_service if settings.sentinel_active_version == "v1" else sentinel_v2_service
    if not service.is_loaded:
        raise HTTPException(503, "Screening is unavailable.")
    return {"status": "ready"}


@app.exception_handler(RequestValidationError)
async def validation_error(_, exc: RequestValidationError):
    # Avoid reflecting request bodies, uploaded data or exception context.
    errors = [
        {"loc": error["loc"], "msg": error["msg"], "type": error["type"]} for error in exc.errors()
    ]
    return JSONResponse(status_code=422, content={"detail": errors})
