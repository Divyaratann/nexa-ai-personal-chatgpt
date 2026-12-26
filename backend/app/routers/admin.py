from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app import models, schemas
from app.security import get_current_admin, get_system_setting, mask_secret, set_system_setting
from app.services.llm_service import get_runtime_keys


router = APIRouter(prefix="/api/admin", tags=["Admin Panel"])


@router.get("/overview")
def admin_overview(_admin: models.User = Depends(get_current_admin), db: Session = Depends(get_db)):
    total_users = db.query(models.User).count()
    active_users = db.query(models.User).filter(models.User.is_active.is_(True)).count()
    total_convs = db.query(models.Conversation).count()
    total_msgs = db.query(models.Message).count()
    total_docs = db.query(models.Document).count()
    total_artifacts = db.query(models.GeneratedArtifact).count()
    logs = db.query(models.UsageLog).order_by(models.UsageLog.created_at.desc()).limit(500).all()
    total_tokens = sum(l.total_tokens for l in logs)

    return {
        "total_users": total_users,
        "active_users": active_users,
        "total_conversations": total_convs,
        "total_messages": total_msgs,
        "total_documents": total_docs,
        "total_artifacts": total_artifacts,
        "total_tokens": total_tokens,
    }


@router.get("/users")
def admin_list_users(_admin: models.User = Depends(get_current_admin), db: Session = Depends(get_db)):
    users = db.query(models.User).order_by(models.User.created_at.desc()).all()
    out = []
    for u in users:
        convs = db.query(models.Conversation).filter(models.Conversation.user_id == u.id).count()
        docs = db.query(models.Document).filter(models.Document.user_id == u.id).count()
        out.append(
            {
                "id": u.id,
                "email": u.email,
                "username": u.username,
                "role": u.role,
                "is_active": u.is_active,
                "default_model": u.default_model,
                "conversations": convs,
                "documents": docs,
                "created_at": u.created_at.isoformat(),
            }
        )
    return out


@router.patch("/users/{user_id}")
def admin_update_user(
    user_id: str,
    payload: schemas.AdminUserUpdate,
    admin: models.User = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    target = db.query(models.User).filter(models.User.id == user_id).first()
    if not target:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    if target.id == admin.id and payload.is_active is False:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Cannot deactivate your own admin account")

    if payload.role is not None:
        target.role = payload.role
    if payload.is_active is not None:
        target.is_active = payload.is_active
    db.commit()
    db.refresh(target)
    return {"id": target.id, "role": target.role, "is_active": target.is_active}


@router.get("/settings")
def admin_get_settings(_admin: models.User = Depends(get_current_admin), db: Session = Depends(get_db)):
    keys = get_runtime_keys(db)
    return {
        "allow_registration": bool(get_system_setting(db, "allow_registration", settings.ALLOW_REGISTRATION)),
        "rate_limit_per_minute": int(get_system_setting(db, "rate_limit_per_minute", settings.RATE_LIMIT_PER_MINUTE)),
        "max_upload_mb": int(get_system_setting(db, "max_upload_mb", settings.MAX_UPLOAD_MB)),
        "sandbox_enabled": bool(get_system_setting(db, "sandbox_enabled", True)),
        "web_search_enabled": bool(get_system_setting(db, "web_search_enabled", True)),
        "default_model": get_system_setting(db, "default_model", "nexa-demo-pro"),
        "disabled_models": get_system_setting(db, "disabled_models", []),
        "ollama_base_url": keys["ollama"],
        "api_keys": {
            "openai": {"configured": bool(keys["openai"]), "masked": mask_secret(keys["openai"])},
            "gemini": {"configured": bool(keys["gemini"]), "masked": mask_secret(keys["gemini"])},
            "anthropic": {"configured": bool(keys["claude"]), "masked": mask_secret(keys["claude"])},
            "tavily": {"configured": bool(keys["tavily"]), "masked": mask_secret(keys["tavily"])},
        },
    }


@router.put("/settings")
def admin_update_settings(
    payload: schemas.AdminSettingsUpdate,
    _admin: models.User = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    if payload.allow_registration is not None:
        set_system_setting(db, "allow_registration", payload.allow_registration)
    if payload.rate_limit_per_minute is not None:
        set_system_setting(db, "rate_limit_per_minute", payload.rate_limit_per_minute)
    if payload.max_upload_mb is not None:
        set_system_setting(db, "max_upload_mb", payload.max_upload_mb)
    if payload.sandbox_enabled is not None:
        set_system_setting(db, "sandbox_enabled", payload.sandbox_enabled)
    if payload.web_search_enabled is not None:
        set_system_setting(db, "web_search_enabled", payload.web_search_enabled)
    if payload.default_model is not None:
        set_system_setting(db, "default_model", payload.default_model)
    if payload.disabled_models is not None:
        set_system_setting(db, "disabled_models", payload.disabled_models)
    if payload.ollama_base_url is not None:
        set_system_setting(db, "ollama_base_url", payload.ollama_base_url.strip())

    if payload.openai_api_key is not None:
        set_system_setting(db, "openai_api_key", payload.openai_api_key.strip(), is_secret=True)
    if payload.gemini_api_key is not None:
        set_system_setting(db, "gemini_api_key", payload.gemini_api_key.strip(), is_secret=True)
    if payload.anthropic_api_key is not None:
        set_system_setting(db, "anthropic_api_key", payload.anthropic_api_key.strip(), is_secret=True)
    if payload.tavily_api_key is not None:
        set_system_setting(db, "tavily_api_key", payload.tavily_api_key.strip(), is_secret=True)

    return admin_get_settings(_admin, db)


@router.get("/logs")
def admin_usage_logs(_admin: models.User = Depends(get_current_admin), db: Session = Depends(get_db)):
    logs = db.query(models.UsageLog).order_by(models.UsageLog.created_at.desc()).limit(100).all()
    users_map = {u.id: u.email for u in db.query(models.User).all()}
    return [
        {
            "id": l.id,
            "user_email": users_map.get(l.user_id or "", "anonymous"),
            "endpoint": l.endpoint,
            "model_id": l.model_id,
            "provider": l.provider,
            "agent_mode": l.agent_mode,
            "total_tokens": l.total_tokens,
            "latency_ms": l.latency_ms,
            "status_code": l.status_code,
            "created_at": l.created_at.isoformat(),
        }
        for l in logs
    ]
