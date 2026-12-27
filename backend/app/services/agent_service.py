import json
from pathlib import Path
import re
from typing import Any, AsyncGenerator, Optional

from sqlalchemy.orm import Session

from app import models
from app.services.image_service import encode_image_base64, inspect_image_metadata
from app.services.llm_service import build_system_prompt, estimate_tokens, resolve_model, stream_llm_response
from app.services.memory_service import (
    extract_and_save_memories,
    get_relevant_memories,
    refresh_conversation_summary,
)
from app.services.rag_service import query_rag
from app.services.sandbox_service import execute_python_sandbox
from app.services.search_service import fetch_webpage_excerpt, web_search
from app.services.tools_service import analyze_tabular_data, safe_calculate


def _sse_event(event_type: str, data: dict[str, Any]) -> str:
    return f"event: {event_type}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


def _maybe_extract_math(prompt: str) -> Optional[dict[str, Any]]:
    match = re.search(r"(?:calculate|compute|eval|what is)\s+([0-9+\-*/().^\s]{3,80})", prompt, re.IGNORECASE)
    candidate = match.group(1).strip() if match else None
    if not candidate and re.fullmatch(r"[0-9+\-*/().^\s]{3,60}", prompt.strip()):
        candidate = prompt.strip()
    if not candidate:
        return None
    try:
        return safe_calculate(candidate)
    except Exception:
        return None


_CASUAL_GREETING_RE = re.compile(
    r"^(hi+|hello+|hey+|hlo+|hola|namaste|good\s+(morning|afternoon|evening|night)|how\s+are\s+you|thanks?|thank\s+you|ok|okay|yo|sup)[!.,?\s]*$",
    re.IGNORECASE,
)


def _is_casual_chat(text: str) -> bool:
    return bool(_CASUAL_GREETING_RE.match(text.strip()))


async def run_agentic_chat_stream(
    db: Session,
    user: models.User,
    conversation: models.Conversation,
    user_message_text: str,
    model_id: str,
    agent_mode: str,
    use_rag: bool = True,
    use_web_search: bool = False,
    document_ids: Optional[list[str]] = None,
    image_artifact_ids: Optional[list[str]] = None,
    language: str = "en",
) -> AsyncGenerator[str, None]:
    document_ids = document_ids or []
    image_artifact_ids = image_artifact_ids or []

    user_msg = models.Message(
        conversation_id=conversation.id,
        user_id=user.id,
        role="user",
        content=user_message_text,
        metadata_json=json.dumps(
            {
                "document_ids": document_ids,
                "image_artifact_ids": image_artifact_ids,
                "agent_mode": agent_mode,
            }
        ),
    )
    db.add(user_msg)
    if conversation.title == "New Chat":
        conversation.title = user_message_text.strip()[:60] or "New Chat"
    conversation.model_id = model_id
    conversation.agent_mode = agent_mode
    conversation.language = language
    db.commit()

    yield _sse_event("meta", {"conversation_id": conversation.id, "title": conversation.title, "agent_mode": agent_mode, "model_id": model_id})

    agent_steps: list[dict[str, str]] = []

    def add_step(agent: str, status: str, detail: str) -> str:
        step = {"agent": agent, "status": status, "detail": detail}
        agent_steps.append(step)
        return _sse_event("step", step)

    is_casual = agent_mode == "assistant" and not document_ids and not use_web_search and not image_artifact_ids and _is_casual_chat(user_message_text)

    saved_memories = [] if is_casual else extract_and_save_memories(db, user.id, conversation.id, user_message_text)
    if saved_memories:
        yield add_step("Memory Agent", "done", f"Saved {len(saved_memories)} new long-term memory item(s).")

    memories = [] if is_casual else get_relevant_memories(db, user.id, user_message_text)
    rag_chunks: list[dict[str, Any]] = []
    web_results: list[dict[str, str]] = []
    tool_notes: list[str] = []

    if not is_casual and (use_rag or document_ids or agent_mode in ("research", "analyst", "supervisor")):
        rag_chunks = query_rag(db, user.id, user_message_text, document_ids=document_ids or None, top_k=5)
        if rag_chunks:
            yield add_step("RAG Retriever", "done", f"Retrieved {len(rag_chunks)} relevant document chunk(s).")

    should_search = use_web_search or agent_mode in ("research", "supervisor")
    if should_search:
        yield add_step("Research Agent", "running", "Searching the live web for verified sources...")
        web_results = await web_search(db, user_message_text, max_results=5)
        if web_results and agent_mode in ("research", "supervisor"):
            top_excerpts: list[str] = []
            for item in web_results[:2]:
                excerpt = await fetch_webpage_excerpt(item["url"], max_chars=900)
                if excerpt:
                    top_excerpts.append(f"Excerpt from {item['title']}: {excerpt}")
            if top_excerpts:
                tool_notes.append("\n".join(top_excerpts))
        yield add_step("Research Agent", "done", f"Collected {len(web_results)} web source(s).")

    math_res = _maybe_extract_math(user_message_text)
    if math_res:
        tool_notes.append(f"Verified Calculator Result: `{math_res['expression']} = {math_res['result']}`")
        yield add_step("Calculator Tool", "done", f"Evaluated `{math_res['expression']} = {math_res['result']}`.")

    if agent_mode in ("analyst", "supervisor"):
        target_doc_id = None
        for d_id in document_ids:
            doc = db.query(models.Document).filter(models.Document.id == d_id, models.Document.user_id == user.id).first()
            if doc and doc.file_type in {"csv", "xlsx", "xls"}:
                target_doc_id = doc.id
                break
        if target_doc_id:
            try:
                stats = analyze_tabular_data(db, user.id, document_id=target_doc_id)
                tool_notes.append(f"Data Analysis Summary for {stats['source']} ({stats['row_count']} rows):\n{json.dumps(stats['columns'], indent=2)}")
                yield add_step("Data Analyst Agent", "done", f"Computed column statistics across {stats['row_count']} rows.")
            except Exception:
                pass

    if agent_mode in ("coder", "supervisor"):
        code_match = re.search(r"```python\s*(.*?)```", user_message_text, re.DOTALL | re.IGNORECASE)
        if code_match and any(w in user_message_text.lower() for w in ["run", "execute", "test", "output"]):
            try:
                sb_res = execute_python_sandbox(db, code_match.group(1).strip())
                tool_notes.append(
                    f"Python Sandbox Output (exit={sb_res['exit_code']}, {sb_res['duration_ms']}ms):\n"
                    f"stdout:\n{sb_res['stdout']}\nstderr:\n{sb_res['stderr']}"
                )
                yield add_step("Coding Agent", "done", f"Executed snippet in isolated sandbox ({sb_res['duration_ms']}ms).")
            except Exception as exc:
                tool_notes.append(f"Sandbox notice: {exc}")

    images_b64: list[dict[str, str]] = []
    image_summaries: list[str] = []
    for art_id in image_artifact_ids:
        art = (
            db.query(models.GeneratedArtifact)
            .filter(models.GeneratedArtifact.id == art_id, models.GeneratedArtifact.user_id == user.id)
            .first()
        )
        if art and Path(art.file_path).exists():
            p = Path(art.file_path)
            images_b64.append(encode_image_base64(p, art.mime_type))
            meta = inspect_image_metadata(p)
            image_summaries.append(f"{art.title}: {meta['width']}x{meta['height']} {meta['format']}, dominant color {meta['hex_color']}")
    if images_b64:
        yield add_step("Vision Inspector", "done", f"Loaded {len(images_b64)} image(s) for multimodal reasoning.")

    history_rows = (
        db.query(models.Message)
        .filter(models.Message.conversation_id == conversation.id)
        .order_by(models.Message.created_at.asc())
        .all()
    )
    recent_messages = [{"role": m.role, "content": m.content} for m in history_rows[-12:]]

    system_prompt = build_system_prompt(
        user=user,
        agent_mode=agent_mode,
        language=language,
        memories=memories,
        conversation_summary=conversation.summary or "",
        rag_chunks=rag_chunks,
        web_results=web_results,
        tool_context="\n\n".join(tool_notes),
    )

    yield add_step("Synthesizer", "running", f"Streaming response via {resolve_model(model_id).name}...")

    full_parts: list[str] = []
    try:
        async for token in stream_llm_response(
            db=db,
            model_id=model_id,
            system_prompt=system_prompt,
            messages=recent_messages,
            agent_mode=agent_mode,
            language=language,
            rag_chunks=rag_chunks,
            web_results=web_results,
            memories=memories,
            tool_context="\n\n".join(tool_notes),
            images_b64=images_b64,
            image_summaries=image_summaries,
        ):
            full_parts.append(token)
            yield _sse_event("token", {"content": token})
    except Exception as exc:
        err_msg = f"Provider error: {exc}"
        err_block = f"> **Error:** {err_msg}"
        yield _sse_event("error", {"detail": err_msg})
        yield _sse_event("token", {"content": err_block})
        full_parts.append(err_block)

    full_text = "".join(full_parts)
    tokens_est = estimate_tokens(system_prompt + user_message_text + full_text)

    citations = [
        {
            "filename": c["filename"],
            "section": c["page_or_section"],
            "score": c["score"],
            "document_id": c["document_id"],
        }
        for c in rag_chunks
    ]

    assistant_msg = models.Message(
        conversation_id=conversation.id,
        user_id=user.id,
        role="assistant",
        content=full_text,
        model_used=model_id,
        agent_used=agent_mode,
        tokens_used=tokens_est,
        metadata_json=json.dumps(
            {
                "citations": citations,
                "web_results": web_results,
                "agent_steps": agent_steps,
            }
        ),
    )
    db.add(assistant_msg)

    model_info = resolve_model(model_id)
    db.add(
        models.UsageLog(
            user_id=user.id,
            endpoint="/api/chat/stream",
            model_id=model_id,
            provider=model_info.provider,
            agent_mode=agent_mode,
            prompt_tokens=estimate_tokens(system_prompt + user_message_text),
            completion_tokens=estimate_tokens(full_text),
            total_tokens=tokens_est,
            latency_ms=0,
            status_code=200,
        )
    )
    db.commit()
    db.refresh(assistant_msg)

    yield _sse_event(
        "done",
        {
            "message_id": assistant_msg.id,
            "conversation_id": conversation.id,
            "tokens_used": tokens_est,
            "citations": citations,
            "web_results": web_results,
            "agent_steps": agent_steps,
        },
    )
    refresh_conversation_summary(db, conversation)
