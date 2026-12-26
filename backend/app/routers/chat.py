import json
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.database import get_db
from app import models, schemas
from app.security import get_current_user
from app.services.agent_service import run_agentic_chat_stream
from app.services.docgen_service import export_conversation_bytes


router = APIRouter(prefix="/api", tags=["Chat & Conversations"])


def _serialize_conversation(conv: models.Conversation, msg_count: Optional[int] = None) -> schemas.ConversationOut:
    return schemas.ConversationOut(
        id=conv.id,
        title=conv.title,
        model_id=conv.model_id,
        agent_mode=conv.agent_mode,
        summary=conv.summary or "",
        is_pinned=conv.is_pinned,
        language=conv.language,
        created_at=conv.created_at,
        updated_at=conv.updated_at,
        message_count=msg_count,
    )


def _serialize_message(m: models.Message) -> schemas.MessageOut:
    try:
        meta = json.loads(m.metadata_json or "{}")
    except Exception:
        meta = {}
    return schemas.MessageOut(
        id=m.id,
        conversation_id=m.conversation_id,
        role=m.role,
        content=m.content,
        model_used=m.model_used,
        agent_used=m.agent_used,
        tokens_used=m.tokens_used,
        metadata=meta,
        created_at=m.created_at,
    )


@router.get("/conversations", response_model=list[schemas.ConversationOut])
def list_conversations(
    q: Optional[str] = Query(default=None),
    user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    query = db.query(models.Conversation).filter(models.Conversation.user_id == user.id)
    if q and q.strip():
        pattern = f"%{q.strip()}%"
        query = query.filter(models.Conversation.title.ilike(pattern))

    convs = (
        query.order_by(models.Conversation.is_pinned.desc(), models.Conversation.updated_at.desc())
        .limit(100)
        .all()
    )
    out = []
    for c in convs:
        cnt = db.query(models.Message).filter(models.Message.conversation_id == c.id).count()
        out.append(_serialize_conversation(c, cnt))
    return out


@router.post("/conversations", response_model=schemas.ConversationOut, status_code=status.HTTP_201_CREATED)
def create_conversation(
    payload: schemas.ConversationCreate,
    user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    conv = models.Conversation(
        user_id=user.id,
        title=payload.title.strip() or "New Chat",
        model_id=payload.model_id or user.default_model,
        agent_mode=payload.agent_mode or "assistant",
        language=payload.language or user.preferred_language,
    )
    db.add(conv)
    db.commit()
    db.refresh(conv)
    return _serialize_conversation(conv, 0)


@router.get("/conversations/{conv_id}")
def get_conversation(
    conv_id: str,
    user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    conv = (
        db.query(models.Conversation)
        .filter(models.Conversation.id == conv_id, models.Conversation.user_id == user.id)
        .first()
    )
    if not conv:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found")
    messages = (
        db.query(models.Message)
        .filter(models.Message.conversation_id == conv.id)
        .order_by(models.Message.created_at.asc())
        .all()
    )
    return {
        "conversation": _serialize_conversation(conv, len(messages)),
        "messages": [_serialize_message(m) for m in messages],
    }


@router.patch("/conversations/{conv_id}", response_model=schemas.ConversationOut)
def update_conversation(
    conv_id: str,
    payload: schemas.ConversationUpdate,
    user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    conv = (
        db.query(models.Conversation)
        .filter(models.Conversation.id == conv_id, models.Conversation.user_id == user.id)
        .first()
    )
    if not conv:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found")

    if payload.title is not None:
        conv.title = payload.title.strip()
    if payload.model_id is not None:
        conv.model_id = payload.model_id
    if payload.agent_mode is not None:
        conv.agent_mode = payload.agent_mode
    if payload.is_pinned is not None:
        conv.is_pinned = payload.is_pinned
    if payload.language is not None:
        conv.language = payload.language

    db.commit()
    db.refresh(conv)
    return _serialize_conversation(conv)


@router.delete("/conversations/{conv_id}")
def delete_conversation(
    conv_id: str,
    user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    conv = (
        db.query(models.Conversation)
        .filter(models.Conversation.id == conv_id, models.Conversation.user_id == user.id)
        .first()
    )
    if not conv:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found")
    db.delete(conv)
    db.commit()
    return {"deleted": True, "id": conv_id}


@router.get("/conversations/{conv_id}/export")
def export_conversation(
    conv_id: str,
    format: str = Query(default="pdf", pattern="^(pdf|docx|txt)$"),
    user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    conv = (
        db.query(models.Conversation)
        .filter(models.Conversation.id == conv_id, models.Conversation.user_id == user.id)
        .first()
    )
    if not conv:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found")

    messages = (
        db.query(models.Message)
        .filter(models.Message.conversation_id == conv.id)
        .order_by(models.Message.created_at.asc())
        .all()
    )
    data, media_type, filename = export_conversation_bytes(conv, messages, format)
    return Response(
        content=data,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.post("/chat/stream")
async def stream_chat(
    payload: schemas.ChatStreamRequest,
    user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if payload.conversation_id:
        conv = (
            db.query(models.Conversation)
            .filter(models.Conversation.id == payload.conversation_id, models.Conversation.user_id == user.id)
            .first()
        )
        if not conv:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found")
    else:
        conv = models.Conversation(
            user_id=user.id,
            title="New Chat",
            model_id=payload.model_id or user.default_model,
            agent_mode=payload.agent_mode or "assistant",
            language=payload.language or user.preferred_language,
        )
        db.add(conv)
        db.commit()
        db.refresh(conv)

    model_id = payload.model_id or conv.model_id or user.default_model
    agent_mode = payload.agent_mode or conv.agent_mode or "assistant"
    language = payload.language or conv.language or user.preferred_language

    generator = run_agentic_chat_stream(
        db=db,
        user=user,
        conversation=conv,
        user_message_text=payload.message,
        model_id=model_id,
        agent_mode=agent_mode,
        use_rag=payload.use_rag,
        use_web_search=payload.use_web_search,
        document_ids=payload.document_ids,
        image_artifact_ids=payload.image_artifact_ids,
        language=language,
    )
    return StreamingResponse(
        generator,
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
