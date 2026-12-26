from collections import defaultdict
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.database import get_db
from app import models
from app.security import get_current_user
from app.services.llm_service import list_available_models


router = APIRouter(prefix="/api", tags=["Dashboard & Models"])


@router.get("/models")
async def get_models(_user: models.User = Depends(get_current_user), db: Session = Depends(get_db)):
    return {"models": await list_available_models(db)}


@router.get("/dashboard/stats")
def get_dashboard_stats(user: models.User = Depends(get_current_user), db: Session = Depends(get_db)):
    conv_count = db.query(models.Conversation).filter(models.Conversation.user_id == user.id).count()
    msg_count = db.query(models.Message).filter(models.Message.user_id == user.id).count()
    doc_count = db.query(models.Document).filter(models.Document.user_id == user.id).count()
    mem_count = db.query(models.Memory).filter(models.Memory.user_id == user.id).count()
    art_count = db.query(models.GeneratedArtifact).filter(models.GeneratedArtifact.user_id == user.id).count()

    logs = (
        db.query(models.UsageLog)
        .filter(models.UsageLog.user_id == user.id)
        .order_by(models.UsageLog.created_at.desc())
        .limit(200)
        .all()
    )

    total_tokens = sum(l.total_tokens for l in logs)
    by_model: dict[str, int] = defaultdict(int)
    by_day: dict[str, int] = defaultdict(int)
    for log in logs:
        if log.model_id:
            by_model[log.model_id] += max(1, log.total_tokens)
        day = log.created_at.strftime("%Y-%m-%d")
        by_day[day] += 1

    recent_convs = (
        db.query(models.Conversation)
        .filter(models.Conversation.user_id == user.id)
        .order_by(models.Conversation.updated_at.desc())
        .limit(5)
        .all()
    )

    return {
        "counts": {
            "conversations": conv_count,
            "messages": msg_count,
            "documents": doc_count,
            "memories": mem_count,
            "artifacts": art_count,
            "total_tokens": total_tokens,
        },
        "usage_by_model": [{"model": k, "tokens": v} for k, v in sorted(by_model.items(), key=lambda x: x[1], reverse=True)],
        "daily_activity": [{"date": k, "requests": v} for k, v in sorted(by_day.items())[-7:]],
        "recent_conversations": [
            {
                "id": c.id,
                "title": c.title,
                "model_id": c.model_id,
                "agent_mode": c.agent_mode,
                "updated_at": c.updated_at.isoformat(),
            }
            for c in recent_convs
        ],
    }
