import asyncio
import re
from typing import Any
from urllib.parse import quote_plus

from bs4 import BeautifulSoup
import httpx
from sqlalchemy.orm import Session

from app import models
from app.security import get_system_setting
from app.services.llm_service import get_runtime_keys
from app.services.rag_service import query_rag


def _ddgs_search_sync(query: str, max_results: int = 5) -> list[dict[str, str]]:
    from ddgs import DDGS

    results: list[dict[str, str]] = []
    with DDGS() as ddgs:
        for r in ddgs.text(query, max_results=max_results):
            results.append(
                {
                    "title": str(r.get("title") or r.get("href") or "Web Result"),
                    "url": str(r.get("href") or r.get("link") or ""),
                    "snippet": str(r.get("body") or r.get("snippet") or ""),
                }
            )
    return [item for item in results if item["url"]]


async def _tavily_search(api_key: str, query: str, max_results: int = 5) -> list[dict[str, str]]:
    async with httpx.AsyncClient(timeout=15.0) as client:
        resp = await client.post(
            "https://api.tavily.com/search",
            json={"api_key": api_key, "query": query, "max_results": max_results},
        )
        if resp.status_code != 200:
            return []
        data = resp.json()
        return [
            {
                "title": r.get("title", "Result"),
                "url": r.get("url", ""),
                "snippet": r.get("content", ""),
            }
            for r in data.get("results", [])
            if r.get("url")
        ]


async def _wikipedia_fallback(query: str, max_results: int = 4) -> list[dict[str, str]]:
    url = f"https://en.wikipedia.org/w/api.php?action=opensearch&search={quote_plus(query)}&limit={max_results}&namespace=0&format=json"
    async with httpx.AsyncClient(timeout=10.0, headers={"User-Agent": "NEXA-AI/1.0"}) as client:
        resp = await client.get(url)
        if resp.status_code != 200:
            return []
        data = resp.json()
        if not isinstance(data, list) or len(data) < 4:
            return []
        titles, descs, links = data[1], data[2], data[3]
        out: list[dict[str, str]] = []
        for t, d, l in zip(titles, descs, links):
            out.append({"title": t, "url": l, "snippet": d or f"Wikipedia article on {t}."})
        return out


async def web_search(db: Session, query: str, max_results: int = 5) -> list[dict[str, str]]:
    enabled = get_system_setting(db, "web_search_enabled", True)
    if not enabled:
        return []

    keys = get_runtime_keys(db)
    if keys["tavily"]:
        try:
            tavily_res = await _tavily_search(keys["tavily"], query, max_results=max_results)
            if tavily_res:
                return tavily_res
        except Exception:
            pass

    try:
        ddg_res = await asyncio.to_thread(_ddgs_search_sync, query, max_results)
        if ddg_res:
            return ddg_res
    except Exception:
        pass

    try:
        return await _wikipedia_fallback(query, max_results=max_results)
    except Exception:
        return []


async def fetch_webpage_excerpt(url: str, max_chars: int = 2000) -> str:
    if not url.startswith(("http://", "https://")):
        return ""
    try:
        async with httpx.AsyncClient(timeout=8.0, follow_redirects=True, headers={"User-Agent": "NEXA-AI/1.0"}) as client:
            resp = await client.get(url)
            if resp.status_code >= 400:
                return ""
            soup = BeautifulSoup(resp.text, "html.parser")
            for tag in soup(["script", "style", "nav", "footer", "header"]):
                tag.decompose()
            text = " ".join(soup.get_text(separator=" ").split())
            return text[:max_chars]
    except Exception:
        return ""


def smart_search(db: Session, user_id: str, query: str, scope: str = "all", limit: int = 12) -> dict[str, Any]:
    q_clean = query.strip().lower()
    chat_hits: list[dict[str, Any]] = []
    doc_hits: list[dict[str, Any]] = []

    if scope in ("all", "chats"):
        convs = (
            db.query(models.Conversation)
            .filter(models.Conversation.user_id == user_id)
            .order_by(models.Conversation.updated_at.desc())
            .all()
        )
        conv_map = {c.id: c for c in convs}
        for c in convs:
            if q_clean in c.title.lower():
                chat_hits.append(
                    {
                        "type": "conversation",
                        "conversation_id": c.id,
                        "title": c.title,
                        "snippet": f"Chat title match ({c.agent_mode} mode)",
                        "updated_at": c.updated_at.isoformat(),
                    }
                )

        msgs = (
            db.query(models.Message)
            .filter(models.Message.user_id == user_id)
            .order_by(models.Message.created_at.desc())
            .limit(400)
            .all()
        )
        for m in msgs:
            idx = m.content.lower().find(q_clean)
            if idx != -1:
                start = max(0, idx - 60)
                end = min(len(m.content), idx + len(q_clean) + 120)
                conv = conv_map.get(m.conversation_id)
                chat_hits.append(
                    {
                        "type": "message",
                        "conversation_id": m.conversation_id,
                        "message_id": m.id,
                        "title": conv.title if conv else "Conversation",
                        "role": m.role,
                        "snippet": re.sub(r"\s+", " ", m.content[start:end]).strip(),
                        "updated_at": m.created_at.isoformat(),
                    }
                )
            if len(chat_hits) >= limit:
                break

    if scope in ("all", "documents"):
        doc_hits = query_rag(db, user_id=user_id, query=query, top_k=limit)

    return {
        "query": query,
        "chats": chat_hits[:limit],
        "documents": doc_hits[:limit],
    }
