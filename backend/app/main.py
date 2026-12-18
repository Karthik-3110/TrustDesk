from fastapi import FastAPI, Depends, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.api.auth import router as auth_router
from app.core.config import settings
from app.db.database import get_db


# Create FastAPI application
app = FastAPI(
    title="TrustDesk API",
    description="Secure Multi-Tenant Document Intelligence Platform",
    version="1.0.0"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_router)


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