from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database import get_db
from app import models, schemas
from app.security import get_current_user


router = APIRouter(prefix="/api/memories", tags=["Long-Term Memory"])


@router.get("")
def list_memories(user: models.User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = (
        db.query(models.Memory)
        .filter(models.Memory.user_id == user.id)
        .order_by(models.Memory.importance.desc(), models.Memory.updated_at.desc())
        .all()
    )
    return [
        {
            "id": m.id,
            "category": m.category,
            "content": m.content,
            "importance": m.importance,
            "source_conversation_id": m.source_conversation_id,
            "created_at": m.created_at.isoformat(),
        }
        for m in rows
    ]


@router.post("", status_code=status.HTTP_201_CREATED)
def create_memory(
    payload: schemas.MemoryCreate,
    user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    mem = models.Memory(
        user_id=user.id,
        category=payload.category.strip() or "preference",
        content=payload.content.strip(),
        importance=payload.importance,
    )
    db.add(mem)
    db.commit()
    db.refresh(mem)
    return {
        "id": mem.id,
        "category": mem.category,
        "content": mem.content,
        "importance": mem.importance,
        "created_at": mem.created_at.isoformat(),
    }


@router.delete("/{memory_id}")
def delete_memory(
    memory_id: str,
    user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    mem = (
        db.query(models.Memory)
        .filter(models.Memory.id == memory_id, models.Memory.user_id == user.id)
        .first()
    )
    if not mem:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Memory not found")
    db.delete(mem)
    db.commit()
    return {"deleted": True, "id": memory_id}
