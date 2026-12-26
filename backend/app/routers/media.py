import json
from pathlib import Path
from typing import Optional
import uuid

from fastapi import APIRouter, Depends, File, Form, HTTPException, Response, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app import models, schemas
from app.security import get_current_user, safe_resolve_path, sanitize_filename
from app.services.image_service import encode_image_base64, generate_image_artifact, inspect_image_metadata
from app.services.llm_service import build_system_prompt, resolve_model, stream_llm_response
from app.services.voice_service import synthesize_speech, transcribe_audio


router = APIRouter(prefix="/api", tags=["Images, Voice & Artifacts"])

ALLOWED_IMAGE_TYPES = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
    ".gif": "image/gif",
}


def _serialize_artifact(a: models.GeneratedArtifact) -> dict:
    return {
        "id": a.id,
        "artifact_type": a.artifact_type,
        "title": a.title,
        "prompt": a.prompt,
        "mime_type": a.mime_type,
        "metadata": json.loads(a.metadata_json or "{}"),
        "download_url": f"/api/artifacts/{a.id}/download",
        "created_at": a.created_at.isoformat(),
    }


@router.post("/images/upload", status_code=status.HTTP_201_CREATED)
async def upload_image(
    file: UploadFile = File(...),
    conversation_id: Optional[str] = Form(default=None),
    user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    safe_name = sanitize_filename(file.filename or "image.png")
    ext = Path(safe_name).suffix.lower()
    if ext not in ALLOWED_IMAGE_TYPES:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Unsupported image format. Use PNG, JPG, WebP, or GIF.")

    content = await file.read()
    if len(content) > 15 * 1024 * 1024:
        raise HTTPException(status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, detail="Image exceeds 15 MB limit")

    user_dir = settings.UPLOAD_DIR / user.id / "images"
    user_dir.mkdir(parents=True, exist_ok=True)
    out_path = user_dir / f"{uuid.uuid4().hex[:10]}_{safe_name}"
    out_path.write_bytes(content)

    try:
        meta = inspect_image_metadata(out_path)
    except Exception as exc:
        out_path.unlink(missing_ok=True)
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=f"Invalid image file: {exc}") from exc

    artifact = models.GeneratedArtifact(
        user_id=user.id,
        conversation_id=conversation_id,
        artifact_type="image_upload",
        title=safe_name,
        prompt="Uploaded image",
        file_path=str(out_path),
        mime_type=ALLOWED_IMAGE_TYPES[ext],
        metadata_json=json.dumps(meta),
    )
    db.add(artifact)
    db.commit()
    db.refresh(artifact)
    return _serialize_artifact(artifact)


@router.post("/images/understand")
async def understand_image(
    question: str = Form(...),
    model_id: str = Form(default="nexa-demo-pro"),
    artifact_id: Optional[str] = Form(default=None),
    file: Optional[UploadFile] = File(default=None),
    user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if artifact_id:
        art = (
            db.query(models.GeneratedArtifact)
            .filter(models.GeneratedArtifact.id == artifact_id, models.GeneratedArtifact.user_id == user.id)
            .first()
        )
        if not art or not Path(art.file_path).exists():
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Image artifact not found")
        img_path = Path(art.file_path)
        mime_type = art.mime_type
        title = art.title
    elif file is not None:
        safe_name = sanitize_filename(file.filename or "image.png")
        ext = Path(safe_name).suffix.lower()
        if ext not in ALLOWED_IMAGE_TYPES:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Unsupported image type")
        content = await file.read()
        user_dir = settings.UPLOAD_DIR / user.id / "images"
        user_dir.mkdir(parents=True, exist_ok=True)
        img_path = user_dir / f"{uuid.uuid4().hex[:10]}_{safe_name}"
        img_path.write_bytes(content)
        mime_type = ALLOWED_IMAGE_TYPES[ext]
        title = safe_name
        art = models.GeneratedArtifact(
            user_id=user.id,
            artifact_type="image_upload",
            title=safe_name,
            prompt=question,
            file_path=str(img_path),
            mime_type=mime_type,
            metadata_json=json.dumps(inspect_image_metadata(img_path)),
        )
        db.add(art)
        db.commit()
        db.refresh(art)
    else:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Provide an image file or artifact_id")

    meta = inspect_image_metadata(img_path)
    img_b64 = encode_image_base64(img_path, mime_type)
    img_summary = f"{title}: {meta['width']}x{meta['height']}px ({meta['format']}), average color {meta['hex_color']}"

    info = resolve_model(model_id)
    if info.provider == "nexa":
        answer = (
            f"### Image Inspection Report — `{title}`\n\n"
            f"- **Resolution:** {meta['width']} × {meta['height']} px ({meta['format']}, color mode `{meta['mode']}`)\n"
            f"- **Dominant Color Tone:** `{meta['hex_color']}` (RGB {meta['dominant_rgb']})\n"
            f"- **Your Question:** {question}\n\n"
            "*(For deep visual object/OCR/scene reasoning, select a Vision LLM such as **GPT-4o**, **Gemini 2.5 Flash**, **Claude Sonnet 4**, or **Ollama LLaVA** with an API key configured in Admin Panel.)*"
        )
    else:
        sys_prompt = build_system_prompt(user=user, agent_mode="assistant", language=user.preferred_language)
        chunks: list[str] = []
        async for tok in stream_llm_response(
            db=db,
            model_id=model_id,
            system_prompt=sys_prompt,
            messages=[{"role": "user", "content": question}],
            images_b64=[img_b64],
            image_summaries=[img_summary],
            language=user.preferred_language,
        ):
            chunks.append(tok)
        answer = "".join(chunks)

    return {
        "artifact": _serialize_artifact(art),
        "metadata": meta,
        "answer": answer,
    }


@router.post("/images/generate", status_code=status.HTTP_201_CREATED)
async def generate_image(
    payload: schemas.ImageGenerateRequest,
    user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    art = await generate_image_artifact(
        db=db,
        user_id=user.id,
        prompt=payload.prompt,
        style=payload.style,
        size=payload.size,
        conversation_id=payload.conversation_id,
    )
    return _serialize_artifact(art)


@router.get("/images/history")
def list_image_history(user: models.User = Depends(get_current_user), db: Session = Depends(get_db)):
    arts = (
        db.query(models.GeneratedArtifact)
        .filter(
            models.GeneratedArtifact.user_id == user.id,
            models.GeneratedArtifact.artifact_type.in_(["image", "image_upload"]),
        )
        .order_by(models.GeneratedArtifact.created_at.desc())
        .limit(40)
        .all()
    )
    return [_serialize_artifact(a) for a in arts]


@router.get("/artifacts/{artifact_id}/download")
def download_artifact(
    artifact_id: str,
    user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    art = db.query(models.GeneratedArtifact).filter(models.GeneratedArtifact.id == artifact_id).first()
    if not art:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Artifact not found")
    if art.user_id != user.id and user.role != "admin":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied")

    file_path = Path(art.file_path)
    base_dir = settings.UPLOAD_DIR if art.artifact_type == "image_upload" else settings.GENERATED_DIR
    safe_path = safe_resolve_path(base_dir, file_path)
    if not safe_path.exists():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="File missing from storage")

    meta = json.loads(art.metadata_json or "{}")
    dl_name = meta.get("filename") or safe_path.name
    return FileResponse(path=str(safe_path), media_type=art.mime_type, filename=dl_name)


@router.post("/voice/transcribe")
async def voice_transcribe(
    file: UploadFile = File(...),
    language: Optional[str] = Form(default=None),
    _user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    audio_bytes = await file.read()
    try:
        return await transcribe_audio(
            db=db,
            filename=sanitize_filename(file.filename or "audio.webm"),
            audio_bytes=audio_bytes,
            content_type=file.content_type or "audio/webm",
            language=language,
        )
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)) from exc


@router.post("/voice/synthesize")
async def voice_synthesize(
    payload: schemas.VoiceSynthesizeRequest,
    _user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        audio_bytes = await synthesize_speech(db=db, text=payload.text, voice=payload.voice)
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)) from exc

    if audio_bytes is None:
        return {"provider": "browser-tts", "text": payload.text, "language": payload.language}
    return Response(content=audio_bytes, media_type="audio/mpeg")
