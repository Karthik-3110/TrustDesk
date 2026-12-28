from uuid import UUID

from fastapi import APIRouter, Depends, Query
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.security import get_optional_current_user
from app.db.database import get_db
from app.db.models import User
from app.services import public_library_service

router = APIRouter(prefix="/api/public", tags=["public-library"])


class PublicAskRequest(BaseModel):
    question: str = Field(..., min_length=3, max_length=600)
    organization_slug: str | None = None
    top_k: int = Field(default=5, ge=1, le=8)


@router.get("/organizations")
def explore_organizations(
    q: str | None = Query(default=None, max_length=150),
    industry: str | None = Query(default=None, max_length=100),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=12, ge=1, le=50),
    current_user: User | None = Depends(get_optional_current_user),
    db: Session = Depends(get_db),
):
    return public_library_service.list_public_organizations(
        db,
        query=q,
        industry=industry,
        page=page,
        page_size=page_size,
        current_user=current_user,
    )


@router.get("/organizations/{slug}")
def get_public_organization(
    slug: str,
    current_user: User | None = Depends(get_optional_current_user),
    db: Session = Depends(get_db),
):
    return public_library_service.get_public_organization_profile(
        db, slug=slug, current_user=current_user
    )


@router.get("/organizations/{slug}/documents")
def get_public_organization_documents(
    slug: str,
    q: str | None = Query(default=None, max_length=150),
    category_id: UUID | None = Query(default=None),
    sort: str = Query(default="newest", pattern="^(newest|oldest)$"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=12, ge=1, le=50),
    current_user: User | None = Depends(get_optional_current_user),
    db: Session = Depends(get_db),
):
    return public_library_service.list_public_organization_documents(
        db,
        slug=slug,
        query=q,
        category_id=category_id,
        sort=sort,
        page=page,
        page_size=page_size,
        current_user=current_user,
    )


@router.get("/search")
def public_global_search(
    q: str = Query(..., min_length=1, max_length=150),
    limit: int = Query(default=15, ge=1, le=40),
    current_user: User | None = Depends(get_optional_current_user),
    db: Session = Depends(get_db),
):
    return public_library_service.search_public_documents_and_orgs(
        db, query=q, current_user=current_user, limit=limit
    )


@router.get("/documents/{document_id}")
def read_public_document(
    document_id: str,
    current_user: User | None = Depends(get_optional_current_user),
    db: Session = Depends(get_db),
):
    result = public_library_service.get_public_document_reader_content(
        db, document_id=document_id, current_user=current_user
    )

    if current_user:
        from app.services.audit_service import record_audit_event

        record_audit_event(
            db,
            tenant_id=None,
            actor_user_id=current_user.id,
            action="library.read",
            entity_type="document",
            entity_id=document_id,
        )
        db.commit()
    return result


@router.get("/documents/{document_id}/preview")
def preview_public_document(
    document_id: str,
    current_user: User | None = Depends(get_optional_current_user),
    db: Session = Depends(get_db),
):
    path, filename, mime = public_library_service.get_public_document_file(
        db, document_id=document_id, current_user=current_user, for_download=False
    )
    return FileResponse(
        path=str(path),
        media_type=mime,
        filename=filename,
        content_disposition_type="inline",
    )


@router.get("/documents/{document_id}/download")
def download_public_document(
    document_id: str,
    current_user: User | None = Depends(get_optional_current_user),
    db: Session = Depends(get_db),
):
    path, filename, mime = public_library_service.get_public_document_file(
        db, document_id=document_id, current_user=current_user, for_download=True
    )
    return FileResponse(
        path=str(path),
        media_type=mime,
        filename=filename,
        content_disposition_type="attachment",
    )


@router.post("/ask")
def ask_public_ai(
    payload: PublicAskRequest,
    current_user: User | None = Depends(get_optional_current_user),
    db: Session = Depends(get_db),
):
    return public_library_service.answer_public_question(
        db,
        question=payload.question,
        organization_slug=payload.organization_slug,
        current_user=current_user,
        top_k=payload.top_k,
    )
