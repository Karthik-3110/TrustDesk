import asyncio
import logging
import os
from contextlib import asynccontextmanager

from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from fastapi import FastAPI, HTTPException
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.api import ai, exchange, security_reports, trust, workspace
from app.api.admin import router as admin_router
from app.api.auth import router as auth_router
from app.api.documents import profile_router as org_public_profile_router
from app.api.documents import router as documents_router
from app.api.invitations import router as invitations_router
from app.api.onboarding import router as onboarding_router
from app.api.organizations import router as organizations_router
from app.api.public import router as public_router
from app.api.submissions import router as submissions_router
from app.api.superadmin import router as superadmin_router
from app.core.config import settings
from app.core.request_controls import RequestControls
from app.db.database import DB, engine
from app.db.errors import database_error
from app.services.onboarding_service import RegistrationPaused
from app.services.sentinel_service import sentinel_service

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
    from asyncio import to_thread

    await to_thread(sentinel_service.load_model)
    from app.services import malware
    from app.services.document_classifier import classifier
    await to_thread(classifier.load)
    await to_thread(malware.health)
    stop = asyncio.Event()
    worker = None
    if settings.app_env != "test" and os.getenv("AI_INDEX_WORKER", "true").lower() == "true":
        worker = asyncio.create_task(ai.index.serve(stop))
    try:
        yield
    finally:
        stop.set()
        if worker:
            await worker
        await ai.providers.close()
        engine.dispose()


# Create FastAPI application
app = FastAPI(
    title="TrustDesk API",
    description="Secure Multi-Tenant Document Intelligence Platform",
    version="1.0.0",
    lifespan=lifespan,
)

@app.exception_handler(RegistrationPaused)
async def registration_paused(request, exc):
    return JSONResponse(
        status_code=409,
        content={
            "detail": "New organization registrations are temporarily paused.",
            "code": "ORGANIZATION_REGISTRATION_PAUSED",
        },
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

app.include_router(ai.router)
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
def database_health(db: DB):

    vector = db.scalar(text("SELECT EXISTS(SELECT 1 FROM pg_extension WHERE extname='vector')"))
    if not schema_current(db.connection()) or not vector:
        raise HTTPException(503, "Database setup is incomplete. Check migrations.")
    return {"status": "connected", "pgvector_enabled": True}


@app.get("/health/ready")
def readiness(db: DB):
    database_health(db)
    if not sentinel_service.is_loaded:
        raise HTTPException(503, "Screening is unavailable.")
    return {"status": "ready"}


@app.exception_handler(RequestValidationError)
async def validation_error(_, exc: RequestValidationError):
    # Avoid reflecting request bodies, uploaded data or exception context.
    errors = [
        {"loc": error["loc"], "msg": error["msg"], "type": error["type"]} for error in exc.errors()
    ]
    return JSONResponse(status_code=422, content={"detail": errors})
