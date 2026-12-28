from contextlib import asynccontextmanager

from fastapi import FastAPI, Depends, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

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
from app.db.database import engine
from app.db.database import get_db
from app.services.sentinel_service import sentinel_service
from app.services.sentinel_v2_service import sentinel_v2_service


@asynccontextmanager
async def lifespan(_: FastAPI):
    if settings.sentinel_active_version == "v1":
        sentinel_service.load_model()
    else:
        sentinel_v2_service.load_model()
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

app.add_middleware(RequestControls)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["Authorization", "Content-Type", "X-SuperAdmin-Token"],
    expose_headers=["X-Has-More"],
)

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

    try:
        revision = db.scalar(text("SELECT version_num FROM alembic_version"))
        vector = db.scalar(text("SELECT EXISTS(SELECT 1 FROM pg_extension WHERE extname='vector')"))
        if revision != "d7a3c9e1f402" or not vector:
            raise HTTPException(503, "Database setup is incomplete. Check migrations.")
        return {"status": "connected", "pgvector_enabled": True}
    except SQLAlchemyError as exc:
        raise HTTPException(503, "Database check failed.") from exc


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


@app.exception_handler(SQLAlchemyError)
async def database_error(_, exc: SQLAlchemyError):
    import logging

    logging.getLogger("trustdesk.db").error("Database operation failed (%s)", type(exc).__name__)
    return JSONResponse(
        status_code=503, content={"detail": "We couldn’t save or load your changes. Please try again."}
    )
