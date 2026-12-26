import json
from pathlib import Path
from typing import Optional
import uuid

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app import models, schemas
from app.security import get_current_user, get_system_setting, sanitize_filename
from app.services.docgen_service import generate_document_artifact
from app.services.rag_service import SUPPORTED_DOC_EXTENSIONS, ingest_document, query_rag


router = APIRouter(prefix="/api/documents", tags=["Documents & RAG"])


def _doc_to_dict(doc: models.Document) -> dict:
    return {
        "id": doc.id,
        "filename": doc.filename,
        "file_type": doc.file_type,
        "file_size": doc.file_size,
        "chunk_count": doc.chunk_count,
        "page_count": doc.page_count,
        "preview_text": doc.preview_text,
        "conversation_id": doc.conversation_id,
        "created_at": doc.created_at.isoformat(),
    }


@router.post("/upload", status_code=status.HTTP_201_CREATED)
async def upload_document(
    file: UploadFile = File(...),
    conversation_id: Optional[str] = Form(default=None),
    user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    safe_name = sanitize_filename(file.filename or "document.txt")
    ext = Path(safe_name).suffix.lower()
    if ext not in SUPPORTED_DOC_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported file format '{ext}'. Supported: {', '.join(sorted(SUPPORTED_DOC_EXTENSIONS))}",
        )

    max_mb = int(get_system_setting(db, "max_upload_mb", settings.MAX_UPLOAD_MB) or settings.MAX_UPLOAD_MB)
    content = await file.read()
    if len(content) > max_mb * 1024 * 1024:
        raise HTTPException(status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, detail=f"File exceeds {max_mb} MB limit")

    user_dir = settings.UPLOAD_DIR / user.id
    user_dir.mkdir(parents=True, exist_ok=True)
    disk_name = f"{uuid.uuid4().hex[:10]}_{safe_name}"
    dest = user_dir / disk_name
    dest.write_bytes(content)

    try:
        doc = ingest_document(
            db=db,
            user_id=user.id,
            filename=safe_name,
            file_type=ext,
            file_size=len(content),
            storage_path=dest,
            conversation_id=conversation_id,
        )
    except Exception as exc:
        dest.unlink(missing_ok=True)
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=f"Could not parse document: {exc}") from exc

    return _doc_to_dict(doc)


@router.get("")
def list_documents(user: models.User = Depends(get_current_user), db: Session = Depends(get_db)):
    docs = (
        db.query(models.Document)
        .filter(models.Document.user_id == user.id)
        .order_by(models.Document.created_at.desc())
        .all()
    )
    return [_doc_to_dict(d) for d in docs]


@router.get("/generated")
def list_generated_documents(user: models.User = Depends(get_current_user), db: Session = Depends(get_db)):
    arts = (
        db.query(models.GeneratedArtifact)
        .filter(
            models.GeneratedArtifact.user_id == user.id,
            models.GeneratedArtifact.artifact_type.in_(["pdf", "docx", "pptx", "xlsx"]),
        )
        .order_by(models.GeneratedArtifact.created_at.desc())
        .all()
    )
    return [
        {
            "id": a.id,
            "artifact_type": a.artifact_type,
            "title": a.title,
            "prompt": a.prompt,
            "mime_type": a.mime_type,
            "metadata": json.loads(a.metadata_json or "{}"),
            "download_url": f"/api/artifacts/{a.id}/download",
            "created_at": a.created_at.isoformat(),
        }
        for a in arts
    ]


@router.get("/{doc_id}")
def get_document_detail(
    doc_id: str,
    user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    doc = (
        db.query(models.Document)
        .filter(models.Document.id == doc_id, models.Document.user_id == user.id)
        .first()
    )
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")

    chunks = (
        db.query(models.DocumentChunk)
        .filter(models.DocumentChunk.document_id == doc.id)
        .order_by(models.DocumentChunk.chunk_index.asc())
        .limit(20)
        .all()
    )
    return {
        **_doc_to_dict(doc),
        "chunks": [
            {
                "id": c.id,
                "chunk_index": c.chunk_index,
                "page_or_section": c.page_or_section,
                "content": c.content,
            }
            for c in chunks
        ],
    }


@router.delete("/{doc_id}")
def delete_document(
    doc_id: str,
    user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    doc = (
        db.query(models.Document)
        .filter(models.Document.id == doc_id, models.Document.user_id == user.id)
        .first()
    )
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")
    Path(doc.storage_path).unlink(missing_ok=True)
    db.delete(doc)
    db.commit()
    return {"deleted": True, "id": doc_id}


@router.post("/query")
def rag_query(
    payload: schemas.RagQueryRequest,
    user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    hits = query_rag(
        db=db,
        user_id=user.id,
        query=payload.query,
        document_ids=payload.document_ids or None,
        top_k=payload.top_k,
    )
    return {"query": payload.query, "results": hits}


@router.post("/generate", status_code=status.HTTP_201_CREATED)
async def generate_document(
    payload: schemas.DocumentGenerateRequest,
    user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    model_id = payload.model_id or user.default_model
    artifact = await generate_document_artifact(
        db=db,
        user_id=user.id,
        doc_type=payload.doc_type,
        title=payload.title,
        prompt=payload.prompt,
        model_id=model_id,
        language=payload.language or user.preferred_language,
        conversation_id=payload.conversation_id,
    )
    return {
        "id": artifact.id,
        "artifact_type": artifact.artifact_type,
        "title": artifact.title,
        "mime_type": artifact.mime_type,
        "metadata": json.loads(artifact.metadata_json or "{}"),
        "download_url": f"/api/artifacts/{artifact.id}/download",
        "created_at": artifact.created_at.isoformat(),
    }
