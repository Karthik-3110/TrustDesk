from contextlib import asynccontextmanager

from fastapi import FastAPI, Depends, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.api.admin import router as admin_router
from app.api.auth import router as auth_router
from app.api.documents import profile_router as org_public_profile_router
from app.api.documents import router as documents_router
from app.api.invitations import router as invitations_router
from app.api.onboarding import router as onboarding_router
from app.api.organizations import router as organizations_router
from app.api.public import router as public_router
from app.core.config import settings
from app.db.database import get_db
from app.services.sentinel_service import sentinel_service
from app.services.sentinel_v2_service import sentinel_v2_service


@asynccontextmanager
async def lifespan(_: FastAPI):
    if settings.sentinel_active_version == "v1":
        sentinel_service.load_model()
    else:
        sentinel_v2_service.load_model()
    yield


# Create FastAPI application
app = FastAPI(
    title="TrustDesk API",
    description="Secure Multi-Tenant Document Intelligence Platform",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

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
    return {
        "message": "Welcome to TrustDesk API",
        "status": "running"
    }


@app.get("/health")
def health_check():
    return {
        "status": "healthy",
        "application": "TrustDesk"
    }


@app.get("/health/database")
def database_health(db: Session = Depends(get_db)):

    try:
        result = db.execute(
            text("""
                SELECT
                    current_database(),
                    current_user,
                    current_setting('server_version'),
                    EXISTS (
                        SELECT 1
                        FROM pg_extension
                        WHERE extname = 'vector'
                    )
            """)
        )

        row = result.one()

        return {
            "status": "connected",
            "database": row[0],
            "database_user": row[1],
            "postgresql_version": row[2],
            "pgvector_enabled": row[3]
        }

    except SQLAlchemyError:
        raise HTTPException(
            status_code=503,
            detail="Database connection failed"
        )