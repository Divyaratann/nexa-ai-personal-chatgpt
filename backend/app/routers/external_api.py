import time
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database import get_db
from app import models, schemas
from app.security import generate_api_key, get_current_user, get_external_api_user
from app.services.llm_service import (
    build_system_prompt,
    complete_llm_text,
    estimate_tokens,
    list_available_models,
    resolve_model,
)
from app.services.rag_service import query_rag
from app.services.search_service import web_search


router = APIRouter(tags=["External Developer API"])


@router.get("/api/keys")
def list_api_keys(user: models.User = Depends(get_current_user), db: Session = Depends(get_db)):
    keys = (
        db.query(models.ApiKey)
        .filter(models.ApiKey.user_id == user.id)
        .order_by(models.ApiKey.created_at.desc())
        .all()
    )
    return [
        {
            "id": k.id,
            "name": k.name,
            "key_prefix": k.key_prefix,
            "scopes": k.scopes,
            "is_active": k.is_active,
            "last_used_at": k.last_used_at.isoformat() if k.last_used_at else None,
            "created_at": k.created_at.isoformat(),
        }
        for k in keys
    ]


@router.post("/api/keys", status_code=status.HTTP_201_CREATED)
def create_api_key(
    payload: schemas.ApiKeyCreate,
    user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    raw_key, prefix, key_hash = generate_api_key()
    key = models.ApiKey(
        user_id=user.id,
        name=payload.name.strip(),
        key_prefix=prefix,
        key_hash=key_hash,
        scopes=payload.scopes,
    )
    db.add(key)
    db.commit()
    db.refresh(key)
    return {
        "id": key.id,
        "name": key.name,
        "key_prefix": key.key_prefix,
        "raw_key": raw_key,  # Displayed only once at creation
        "scopes": key.scopes,
        "created_at": key.created_at.isoformat(),
    }


@router.delete("/api/keys/{key_id}")
def revoke_api_key(
    key_id: str,
    user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    key = db.query(models.ApiKey).filter(models.ApiKey.id == key_id, models.ApiKey.user_id == user.id).first()
    if not key:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="API key not found")
    db.delete(key)
    db.commit()
    return {"revoked": True, "id": key_id}


@router.get("/api/v1/models")
async def v1_models(auth=Depends(get_external_api_user), db: Session = Depends(get_db)):
    _user, _scopes = auth
    return {"object": "list", "data": await list_available_models(db)}


@router.post("/api/v1/chat/completions")
async def v1_chat_completions(
    payload: schemas.ExternalChatRequest,
    auth=Depends(get_external_api_user),
    db: Session = Depends(get_db),
):
    user, scopes = auth
    if "chat" not in scopes.split(","):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="API key lacks 'chat' scope")

    if not payload.messages:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="messages array cannot be empty")

    start = time.perf_counter()
    last_user_msg = next((m.get("content", "") for m in reversed(payload.messages) if m.get("role") == "user"), "")
    rag_chunks = query_rag(db, user.id, last_user_msg, top_k=4) if payload.use_rag else []
    web_hits = await web_search(db, last_user_msg, max_results=4) if payload.use_web_search else []

    sys_prompt = build_system_prompt(
        user=user,
        agent_mode="assistant",
        language=user.preferred_language,
        rag_chunks=rag_chunks,
        web_results=web_hits,
    )
    reply = await complete_llm_text(
        db=db,
        model_id=payload.model or user.default_model,
        system_prompt=sys_prompt,
        prompt=last_user_msg,
        language=user.preferred_language,
    )
    latency_ms = int((time.perf_counter() - start) * 1000)
    prompt_toks = estimate_tokens(sys_prompt + last_user_msg)
    comp_toks = estimate_tokens(reply)
    total_toks = prompt_toks + comp_toks

    info = resolve_model(payload.model)
    db.add(
        models.UsageLog(
            user_id=user.id,
            endpoint="/api/v1/chat/completions",
            model_id=payload.model,
            provider=info.provider,
            agent_mode="api",
            prompt_tokens=prompt_toks,
            completion_tokens=comp_toks,
            total_tokens=total_toks,
            latency_ms=latency_ms,
            status_code=200,
        )
    )
    db.commit()

    return {
        "id": f"nexa-cmpl-{int(time.time())}",
        "object": "chat.completion",
        "model": payload.model,
        "choices": [
            {
                "index": 0,
                "message": {"role": "assistant", "content": reply},
                "finish_reason": "stop",
            }
        ],
        "usage": {
            "prompt_tokens": prompt_toks,
            "completion_tokens": comp_toks,
            "total_tokens": total_toks,
        },
        "citations": [{"filename": c["filename"], "section": c["page_or_section"]} for c in rag_chunks],
        "web_sources": web_hits,
    }


@router.post("/api/v1/rag/query")
def v1_rag_query(
    payload: schemas.RagQueryRequest,
    auth=Depends(get_external_api_user),
    db: Session = Depends(get_db),
):
    user, scopes = auth
    if "rag" not in scopes.split(","):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="API key lacks 'rag' scope")
    hits = query_rag(db, user.id, payload.query, document_ids=payload.document_ids or None, top_k=payload.top_k)
    return {"query": payload.query, "results": hits}
