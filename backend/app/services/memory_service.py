from datetime import datetime, timezone
import re
from typing import Optional

from sqlalchemy.orm import Session

from app import models


MEMORY_PATTERNS = [
    re.compile(r"(?:please\s+)?remember\s+(?:that\s+)?(.+)", re.IGNORECASE),
    re.compile(r"\bmy name is\s+([A-Za-z0-9 ._-]{2,60})", re.IGNORECASE),
    re.compile(r"\bi prefer\s+(.+)", re.IGNORECASE),
    re.compile(r"\bi work (?:as|at|with|on)\s+(.+)", re.IGNORECASE),
    re.compile(r"\balways (?:respond|reply|answer|write)\s+(.+)", re.IGNORECASE),
    re.compile(r"(?:याद रखो|याद रखना)\s*(?:कि\s*)?(.+)"),
]


def _tokenize(text: str) -> set[str]:
    return set(re.findall(r"[a-z0-9\u0900-\u097f]+", text.lower()))


def extract_and_save_memories(
    db: Session,
    user_id: str,
    conversation_id: str,
    user_message: str,
) -> list[models.Memory]:
    saved: list[models.Memory] = []
    candidates: list[tuple[str, str]] = []

    for idx, pattern in enumerate(MEMORY_PATTERNS):
        match = pattern.search(user_message)
        if match:
            fact = match.group(0 if idx in (1, 2, 3, 4) else 1).strip(" .")
            if 4 <= len(fact) <= 300:
                category = "identity" if idx == 1 else "preference" if idx in (2, 4) else "fact"
                candidates.append((category, fact))

    if not candidates:
        return saved

    existing = db.query(models.Memory).filter(models.Memory.user_id == user_id).all()
    existing_norm = {m.content.lower().strip() for m in existing}

    for category, fact in candidates[:3]:
        if fact.lower() in existing_norm:
            continue
        mem = models.Memory(
            user_id=user_id,
            category=category,
            content=fact,
            importance=0.85,
            source_conversation_id=conversation_id,
        )
        db.add(mem)
        existing_norm.add(fact.lower())
        saved.append(mem)

    if saved:
        db.commit()
    return saved


def get_relevant_memories(db: Session, user_id: str, query: str, limit: int = 8) -> list[models.Memory]:
    memories = (
        db.query(models.Memory)
        .filter(models.Memory.user_id == user_id)
        .order_by(models.Memory.importance.desc(), models.Memory.updated_at.desc())
        .limit(60)
        .all()
    )
    if not memories:
        return []

    q_tokens = _tokenize(query)
    scored: list[tuple[float, models.Memory]] = []
    for m in memories:
        m_tokens = _tokenize(m.content)
        overlap = (len(q_tokens & m_tokens) / max(1, len(q_tokens))) if q_tokens else 0.0
        score = m.importance * 0.6 + overlap * 0.8
        scored.append((score, m))

    scored.sort(key=lambda item: item[0], reverse=True)
    return [m for _, m in scored[:limit]]


def refresh_conversation_summary(db: Session, conversation: models.Conversation) -> str:
    messages = (
        db.query(models.Message)
        .filter(models.Message.conversation_id == conversation.id)
        .order_by(models.Message.created_at.asc())
        .all()
    )
    if len(messages) <= 8:
        return conversation.summary or ""

    earlier = messages[:-6]
    bullets: list[str] = []
    for msg in earlier[-12:]:
        role_label = "User" if msg.role == "user" else "Assistant"
        snippet = " ".join(msg.content.split())[:160]
        bullets.append(f"{role_label}: {snippet}")

    summary = " | ".join(bullets)[:1800]
    conversation.summary = summary
    conversation.updated_at = datetime.now(timezone.utc)
    db.commit()
    return summary
