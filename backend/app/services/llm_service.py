import asyncio
from dataclasses import dataclass
import json
import math
import re
import time
from typing import Any, AsyncGenerator, Optional

import httpx
from sqlalchemy.orm import Session

from app.config import settings
from app import models
from app.security import get_system_setting


_SHARED_CLIENT: Optional[httpx.AsyncClient] = None
_OLLAMA_CACHE: dict[str, tuple[float, list[str]]] = {}
_OLLAMA_CACHE_TTL_SECONDS = 60.0


def get_shared_http_client() -> httpx.AsyncClient:
    global _SHARED_CLIENT
    if _SHARED_CLIENT is None or _SHARED_CLIENT.is_closed:
        _SHARED_CLIENT = httpx.AsyncClient(
            timeout=120.0,
            limits=httpx.Limits(max_keepalive_connections=20, max_connections=50, keepalive_expiry=120.0),
        )
    return _SHARED_CLIENT


async def close_shared_http_client() -> None:
    global _SHARED_CLIENT
    if _SHARED_CLIENT is not None and not _SHARED_CLIENT.is_closed:
        await _SHARED_CLIENT.aclose()
        _SHARED_CLIENT = None


async def warmup_gemini_connection() -> None:
    if not settings.GEMINI_API_KEY:
        return
    try:
        client = get_shared_http_client()
        await client.get(
            "https://generativelanguage.googleapis.com/v1beta/models?pageSize=1",
            headers={"x-goog-api-key": settings.GEMINI_API_KEY.strip()},
            timeout=3.0,
        )
    except Exception:
        pass


@dataclass(frozen=True)
class ModelInfo:
    id: str
    name: str
    provider: str  # "nexa" | "openai" | "gemini" | "claude" | "ollama"
    supports_vision: bool = False
    is_local: bool = False
    context_window: int = 32768
    description: str = ""


MODEL_CATALOG: list[ModelInfo] = [
    ModelInfo(
        id="nexa-demo-pro",
        name="NEXA Smart Pro (Built-in)",
        provider="nexa",
        supports_vision=True,
        is_local=True,
        context_window=65536,
        description="Built-in local engine with full RAG, Tools, Agents & Multi-language support without external API keys.",
    ),
    ModelInfo(
        id="nexa-demo-coder",
        name="NEXA Code Engine (Built-in)",
        provider="nexa",
        supports_vision=False,
        is_local=True,
        context_window=65536,
        description="Built-in coding-focused engine for debugging, refactoring, and sandbox workflows.",
    ),
    ModelInfo(
        id="gpt-4o-mini",
        name="OpenAI GPT-4o Mini",
        provider="openai",
        supports_vision=True,
        context_window=128000,
        description="Fast, cost-efficient OpenAI multimodal model.",
    ),
    ModelInfo(
        id="gpt-4o",
        name="OpenAI GPT-4o",
        provider="openai",
        supports_vision=True,
        context_window=128000,
        description="Flagship OpenAI omni-modal reasoning model.",
    ),
    ModelInfo(
        id="o3-mini",
        name="OpenAI o3-mini",
        provider="openai",
        supports_vision=False,
        context_window=200000,
        description="OpenAI reasoning model for coding and math.",
    ),
    ModelInfo(
        id="gemini-3.5-flash-lite",
        name="Google Gemini 3.5 Flash Lite",
        provider="gemini",
        supports_vision=True,
        context_window=1000000,
        description="Ultra-fast 1M-context multimodal Gemini model.",
    ),
    ModelInfo(
        id="gemini-3.5-flash",
        name="Google Gemini 3.5 Flash",
        provider="gemini",
        supports_vision=True,
        context_window=1000000,
        description="High-speed 1M-context multimodal Gemini reasoning model.",
    ),
    ModelInfo(
        id="gemini-flash-latest",
        name="Google Gemini Flash Latest",
        provider="gemini",
        supports_vision=True,
        context_window=1000000,
        description="Latest Google Gemini Flash release.",
    ),
    ModelInfo(
        id="gemini-pro-latest",
        name="Google Gemini Pro Latest",
        provider="gemini",
        supports_vision=True,
        context_window=1000000,
        description="Advanced Gemini Pro reasoning & coding model.",
    ),
    ModelInfo(
        id="claude-sonnet-4-20250514",
        name="Anthropic Claude Sonnet 4",
        provider="claude",
        supports_vision=True,
        context_window=200000,
        description="High-intelligence Anthropic model for coding and writing.",
    ),
    ModelInfo(
        id="claude-3-5-haiku-latest",
        name="Anthropic Claude 3.5 Haiku",
        provider="claude",
        supports_vision=True,
        context_window=200000,
        description="Low-latency Anthropic Claude model.",
    ),
    ModelInfo(
        id="llama3.2",
        name="Ollama Llama 3.2 (Local)",
        provider="ollama",
        supports_vision=False,
        is_local=True,
        context_window=128000,
        description="Local open-weight Llama 3.2 via Ollama.",
    ),
    ModelInfo(
        id="qwen2.5-coder",
        name="Ollama Qwen 2.5 Coder (Local)",
        provider="ollama",
        supports_vision=False,
        is_local=True,
        context_window=65536,
        description="Local coding specialist via Ollama.",
    ),
    ModelInfo(
        id="llava",
        name="Ollama LLaVA Vision (Local)",
        provider="ollama",
        supports_vision=True,
        is_local=True,
        context_window=16384,
        description="Local vision-language model via Ollama.",
    ),
]


LANGUAGE_NAMES = {
    "en": "English",
    "hi": "Hindi (हिन्दी)",
    "es": "Spanish (Español)",
    "fr": "French (Français)",
    "de": "German (Deutsch)",
    "ja": "Japanese (日本語)",
}

PERSONALITY_PROMPTS = {
    "balanced": "Be clear, helpful, accurate, and thoughtful.",
    "concise": "Be ultra-concise and direct. Lead with the answer and avoid filler.",
    "tutor": "Act as a patient Socratic tutor: explain concepts step by step and check understanding.",
    "engineer": "Respond like a principal software engineer: focus on architecture, edge cases, security, and clean code.",
    "creative": "Be expressive, engaging, and imaginative while preserving factual accuracy.",
    "analyst": "Respond like an executive strategy & data analyst: structure insights with metrics, trade-offs, and recommendations.",
}

STYLE_PROMPTS = {
    "detailed": "Provide thorough, well-structured explanations with headings and examples when useful.",
    "concise": "Keep explanations short and high-signal.",
    "step-by-step": "Break explanations into numbered sequential steps.",
    "bullets": "Organize key points using clean bullet lists.",
}

AGENT_PROMPTS = {
    "assistant": "You are NEXA AI, an intelligent personal AI assistant.",
    "research": "You are NEXA Research Agent. Synthesize evidence from web sources and uploaded documents into structured, well-cited reports with clear headings and source links.",
    "coder": "You are NEXA Coding Assistant. Write clean, production-grade code, explain bugs clearly, suggest improvements, and include runnable examples.",
    "analyst": "You are NEXA Data & Analysis Agent. Examine tabular data, numbers, and trends accurately, state assumptions, and compute verified metrics.",
    "supervisor": "You are NEXA Multi-Agent Supervisor. Combine research, analytical reasoning, and engineering execution into one cohesive executive response.",
}


def get_runtime_keys(db: Session) -> dict[str, str]:
    openai_key = get_system_setting(db, "openai_api_key") or settings.OPENAI_API_KEY
    gemini_key = get_system_setting(db, "gemini_api_key") or settings.GEMINI_API_KEY
    claude_key = get_system_setting(db, "anthropic_api_key") or settings.ANTHROPIC_API_KEY
    tavily_key = get_system_setting(db, "tavily_api_key") or settings.TAVILY_API_KEY
    ollama_url = get_system_setting(db, "ollama_base_url") or settings.OLLAMA_BASE_URL
    return {
        "openai": str(openai_key or "").strip(),
        "gemini": str(gemini_key or "").strip(),
        "claude": str(claude_key or "").strip(),
        "tavily": str(tavily_key or "").strip(),
        "ollama": str(ollama_url or "http://localhost:11434").strip().rstrip("/"),
    }


async def check_ollama_models(ollama_base_url: str) -> list[str]:
    now = time.monotonic()
    cached = _OLLAMA_CACHE.get(ollama_base_url)
    if cached and (now - cached[0]) < _OLLAMA_CACHE_TTL_SECONDS:
        return cached[1]

    tags: list[str] = []
    try:
        client = get_shared_http_client()
        resp = await client.get(
            f"{ollama_base_url}/api/tags",
            timeout=httpx.Timeout(0.3, connect=0.15),
        )
        if resp.status_code == 200:
            data = resp.json()
            tags = [m.get("name", "") for m in data.get("models", []) if m.get("name")]
    except Exception:
        tags = []

    _OLLAMA_CACHE[ollama_base_url] = (now, tags)
    return tags


async def list_available_models(db: Session) -> list[dict[str, Any]]:
    keys = get_runtime_keys(db)
    disabled = set(get_system_setting(db, "disabled_models", []) or [])
    ollama_tags = await check_ollama_models(keys["ollama"])

    catalog_ids = {m.id for m in MODEL_CATALOG}
    items: list[dict[str, Any]] = []

    for m in MODEL_CATALOG:
        if m.provider == "nexa":
            configured = True
        elif m.provider == "openai":
            configured = bool(keys["openai"])
        elif m.provider == "gemini":
            configured = bool(keys["gemini"])
        elif m.provider == "claude":
            configured = bool(keys["claude"])
        elif m.provider == "ollama":
            configured = len(ollama_tags) > 0
        else:
            configured = False

        items.append(
            {
                "id": m.id,
                "name": m.name,
                "provider": m.provider,
                "supports_vision": m.supports_vision,
                "is_local": m.is_local,
                "context_window": m.context_window,
                "description": m.description,
                "configured": configured,
                "enabled": m.id not in disabled,
            }
        )

    for tag in ollama_tags:
        base_tag = tag.split(":")[0]
        if tag not in catalog_ids and base_tag not in catalog_ids:
            items.append(
                {
                    "id": tag,
                    "name": f"Ollama {tag} (Detected)",
                    "provider": "ollama",
                    "supports_vision": "llava" in tag.lower() or "vision" in tag.lower(),
                    "is_local": True,
                    "context_window": 32768,
                    "description": "Locally installed Ollama model.",
                    "configured": True,
                    "enabled": tag not in disabled,
                }
            )

    return items


def resolve_model(model_id: str) -> ModelInfo:
    for m in MODEL_CATALOG:
        if m.id == model_id:
            return m
    if model_id.startswith(("gpt-", "o1", "o3", "o4")):
        return ModelInfo(id=model_id, name=model_id, provider="openai", supports_vision="gpt-4" in model_id)
    if model_id.startswith("gemini"):
        return ModelInfo(id=model_id, name=model_id, provider="gemini", supports_vision=True)
    if model_id.startswith("claude"):
        return ModelInfo(id=model_id, name=model_id, provider="claude", supports_vision=True)
    if model_id.startswith("nexa"):
        return ModelInfo(id=model_id, name=model_id, provider="nexa", supports_vision=True, is_local=True)
    return ModelInfo(id=model_id, name=model_id, provider="ollama", is_local=True, supports_vision="llava" in model_id.lower())


def build_system_prompt(
    user: models.User,
    agent_mode: str = "assistant",
    language: str = "en",
    memories: Optional[list[models.Memory]] = None,
    conversation_summary: str = "",
    rag_chunks: Optional[list[dict[str, Any]]] = None,
    web_results: Optional[list[dict[str, Any]]] = None,
    tool_context: str = "",
) -> str:
    parts = [
        AGENT_PROMPTS.get(agent_mode, AGENT_PROMPTS["assistant"]),
        PERSONALITY_PROMPTS.get(user.ai_personality, PERSONALITY_PROMPTS["balanced"]),
        STYLE_PROMPTS.get(user.response_style, STYLE_PROMPTS["detailed"]),
    ]

    lang_label = LANGUAGE_NAMES.get(language, language)
    parts.append(f"Respond in {lang_label} unless the user explicitly writes or requests another language.")

    if user.custom_instructions.strip():
        parts.append(f"User Custom Instructions:\n{user.custom_instructions.strip()}")

    if memories:
        mem_lines = "\n".join(f"- [{m.category}] {m.content}" for m in memories[:10])
        parts.append(f"Long-Term User Memory (use naturally when relevant):\n{mem_lines}")

    if conversation_summary.strip():
        parts.append(f"Earlier Conversation Summary:\n{conversation_summary.strip()}")

    if rag_chunks:
        ctx = "\n\n".join(
            f"[Source: {c['filename']} | {c['page_or_section']} | score={c['score']:.2f}]\n{c['content']}"
            for c in rag_chunks
        )
        parts.append(
            "Retrieved Knowledge Base Documents (cite filenames and pages/sections when using these facts):\n" + ctx
        )

    if web_results:
        web_ctx = "\n\n".join(
            f"[{i+1}] {w['title']} ({w['url']})\n{w.get('snippet', '')}"
            for i, w in enumerate(web_results)
        )
        parts.append(
            "Live Web Search Results (include markdown source links [Title](url) for facts cited):\n" + web_ctx
        )

    if tool_context.strip():
        parts.append(f"Tool & Agent Execution Results:\n{tool_context.strip()}")

    return "\n\n".join(parts)


def estimate_tokens(text: str) -> int:
    if not text:
        return 0
    return max(1, math.ceil(len(text) / 4))


async def _stream_openai(
    api_key: str,
    model_id: str,
    system_prompt: str,
    messages: list[dict[str, Any]],
    images_b64: Optional[list[dict[str, str]]] = None,
) -> AsyncGenerator[str, None]:
    formatted_msgs: list[dict[str, Any]] = [{"role": "system", "content": system_prompt}]
    for i, msg in enumerate(messages):
        is_last_user = i == len(messages) - 1 and msg["role"] == "user"
        if is_last_user and images_b64:
            content_parts: list[dict[str, Any]] = [{"type": "text", "text": msg["content"]}]
            for img in images_b64:
                content_parts.append(
                    {
                        "type": "image_url",
                        "image_url": {"url": f"data:{img['mime_type']};base64,{img['b64']}"},
                    }
                )
            formatted_msgs.append({"role": "user", "content": content_parts})
        else:
            formatted_msgs.append({"role": msg["role"], "content": msg["content"]})

    headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
    payload = {"model": model_id, "messages": formatted_msgs, "stream": True}

    client = get_shared_http_client()
    async with client.stream("POST", "https://api.openai.com/v1/chat/completions", headers=headers, json=payload) as resp:
        if resp.status_code >= 400:
            err_body = (await resp.aread()).decode("utf-8", errors="ignore")
            raise RuntimeError(f"OpenAI API error ({resp.status_code}): {err_body[:300]}")
        async for line in resp.aiter_lines():
            if not line or not line.startswith("data:"):
                continue
            data_str = line[5:].strip()
            if data_str == "[DONE]":
                break
            try:
                data = json.loads(data_str)
                delta = data["choices"][0]["delta"].get("content")
                if delta:
                    yield delta
            except Exception:
                continue


async def _stream_gemini(
    api_key: str,
    model_id: str,
    system_prompt: str,
    messages: list[dict[str, Any]],
    images_b64: Optional[list[dict[str, str]]] = None,
    agent_mode: str = "assistant",
) -> AsyncGenerator[str, None]:
    contents = []
    for i, msg in enumerate(messages):
        role = "model" if msg["role"] == "assistant" else "user"
        parts: list[dict[str, Any]] = [{"text": msg["content"]}]
        if i == len(messages) - 1 and msg["role"] == "user" and images_b64:
            for img in images_b64:
                parts.append({"inlineData": {"mimeType": img["mime_type"], "data": img["b64"]}})
        contents.append({"role": role, "parts": parts})

    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_id}:streamGenerateContent?alt=sse"
    headers = {"x-goog-api-key": api_key, "Content-Type": "application/json"}
    payload: dict[str, Any] = {
        "systemInstruction": {"parts": [{"text": system_prompt}]},
        "contents": contents,
    }
    if model_id.startswith("gemini-3") and agent_mode == "assistant":
        payload["generationConfig"] = {"thinkingConfig": {"thinkingLevel": "minimal"}}

    client = get_shared_http_client()
    async with client.stream("POST", url, headers=headers, json=payload) as resp:
        if resp.status_code >= 400:
            err_body = (await resp.aread()).decode("utf-8", errors="ignore")
            raise RuntimeError(f"Gemini API error ({resp.status_code}): {err_body[:300]}")
        async for line in resp.aiter_lines():
            if not line or not line.startswith("data:"):
                continue
            try:
                data = json.loads(line[5:].strip())
                candidates = data.get("candidates", [])
                if not candidates:
                    continue
                for part in candidates[0].get("content", {}).get("parts", []):
                    text = part.get("text")
                    if text:
                        yield text
            except Exception:
                continue


async def _stream_claude(
    api_key: str,
    model_id: str,
    system_prompt: str,
    messages: list[dict[str, Any]],
    images_b64: Optional[list[dict[str, str]]] = None,
) -> AsyncGenerator[str, None]:
    formatted = []
    for i, msg in enumerate(messages):
        role = "assistant" if msg["role"] == "assistant" else "user"
        if i == len(messages) - 1 and role == "user" and images_b64:
            content_blocks: list[dict[str, Any]] = [
                {
                    "type": "image",
                    "source": {"type": "base64", "media_type": img["mime_type"], "data": img["b64"]},
                }
                for img in images_b64
            ]
            content_blocks.append({"type": "text", "text": msg["content"]})
            formatted.append({"role": role, "content": content_blocks})
        else:
            formatted.append({"role": role, "content": msg["content"]})

    headers = {
        "x-api-key": api_key,
        "anthropic-version": "2023-06-01",
        "content-type": "application/json",
    }
    payload = {
        "model": model_id,
        "max_tokens": 4096,
        "system": system_prompt,
        "messages": formatted,
        "stream": True,
    }

    async with httpx.AsyncClient(timeout=120.0) as client:
        async with client.stream("POST", "https://api.anthropic.com/v1/messages", headers=headers, json=payload) as resp:
            if resp.status_code >= 400:
                err_body = (await resp.aread()).decode("utf-8", errors="ignore")
                raise RuntimeError(f"Claude API error ({resp.status_code}): {err_body[:300]}")
            async for line in resp.aiter_lines():
                if not line or not line.startswith("data:"):
                    continue
                try:
                    data = json.loads(line[5:].strip())
                    if data.get("type") == "content_block_delta":
                        delta = data.get("delta", {}).get("text")
                        if delta:
                            yield delta
                except Exception:
                    continue


async def _stream_ollama(
    base_url: str,
    model_id: str,
    system_prompt: str,
    messages: list[dict[str, Any]],
    images_b64: Optional[list[dict[str, str]]] = None,
) -> AsyncGenerator[str, None]:
    formatted = [{"role": "system", "content": system_prompt}]
    for i, msg in enumerate(messages):
        entry: dict[str, Any] = {"role": msg["role"], "content": msg["content"]}
        if i == len(messages) - 1 and msg["role"] == "user" and images_b64:
            entry["images"] = [img["b64"] for img in images_b64]
        formatted.append(entry)

    payload = {"model": model_id, "messages": formatted, "stream": True}
    async with httpx.AsyncClient(timeout=120.0) as client:
        async with client.stream("POST", f"{base_url}/api/chat", json=payload) as resp:
            if resp.status_code >= 400:
                err_body = (await resp.aread()).decode("utf-8", errors="ignore")
                raise RuntimeError(f"Ollama error ({resp.status_code}): {err_body[:300]}")
            async for line in resp.aiter_lines():
                if not line:
                    continue
                try:
                    data = json.loads(line)
                    chunk = data.get("message", {}).get("content")
                    if chunk:
                        yield chunk
                except Exception:
                    continue


def _build_demo_response(
    prompt: str,
    agent_mode: str,
    language: str,
    rag_chunks: Optional[list[dict[str, Any]]],
    web_results: Optional[list[dict[str, Any]]],
    memories: Optional[list[models.Memory]],
    tool_context: str,
    image_summaries: Optional[list[str]],
    history: list[dict[str, Any]],
) -> str:
    lower = prompt.lower().strip()
    is_hindi = language == "hi" or bool(re.search(r"[\u0900-\u097F]", prompt))

    sections: list[str] = []

    if is_hindi:
        header = {
            "research": "### NEXA रिसर्च एजेंट रिपोर्ट (Demo Engine)",
            "coder": "### NEXA कोडिंग असिस्टेंट (Demo Engine)",
            "analyst": "### NEXA डेटा विश्लेषण रिपोर्ट (Demo Engine)",
            "supervisor": "### NEXA मल्टी-एजेंट विश्लेषण (Demo Engine)",
        }.get(agent_mode, "### NEXA AI उत्तर")
        sections.append(header)
    else:
        header = {
            "research": "### NEXA Research Agent Synthesis",
            "coder": "### NEXA Coding Assistant",
            "analyst": "### NEXA Data & Analysis Summary",
            "supervisor": "### NEXA Multi-Agent Supervisor Synthesis",
        }.get(agent_mode, "")
        if header:
            sections.append(header)

    if tool_context.strip():
        sections.append(tool_context.strip())

    if rag_chunks:
        rag_title = "**दस्तावेज़ आधारित निष्कर्ष (RAG):**" if is_hindi else "**Grounded Document Insights (RAG):**"
        bullets = []
        for idx, chunk in enumerate(rag_chunks[:4], 1):
            snippet = " ".join(chunk["content"].split())[:320]
            bullets.append(
                f"{idx}. **{chunk['filename']}** (*{chunk['page_or_section']}*, match `{chunk['score']:.2f}`): {snippet}..."
            )
        sections.append(rag_title + "\n" + "\n".join(bullets))

    if web_results:
        web_title = "**वेब खोज स्रोत:**" if is_hindi else "**Web Search Findings:**"
        w_lines = [
            f"- [{w['title']}]({w['url']}): {w.get('snippet', '')[:220]}"
            for w in web_results[:5]
        ]
        sections.append(web_title + "\n" + "\n".join(w_lines))

    if image_summaries:
        img_title = "**अपलोड की गई छवि का विश्लेषण:**" if is_hindi else "**Attached Image Inspection:**"
        sections.append(img_title + "\n" + "\n".join(f"- {s}" for s in image_summaries))

    if not (rag_chunks or web_results or tool_context.strip() or image_summaries):
        if agent_mode == "coder" or any(k in lower for k in ["code", "python", "function", "script", "api", "bug", "debug", "fibonacci", "sort"]):
            sections.append(
                "Here is a clean, production-ready Python implementation you can also run directly using the **Run Python** button:\n\n"
                "```python\n"
                "def analyze_items(items: list[int]) -> dict[str, float]:\n"
                "    if not items:\n"
                "        return {'count': 0, 'total': 0, 'average': 0.0}\n"
                "    total = sum(items)\n"
                "    return {\n"
                "        'count': len(items),\n"
                "        'total': total,\n"
                "        'average': round(total / len(items), 2),\n"
                "    }\n\n"
                "sample = [12, 18, 25, 31, 44]\n"
                "print('Summary:', analyze_items(sample))\n"
                "```\n\n"
                "Tip: You can connect OpenAI, Gemini, Claude, or Ollama in **Admin Panel → Models & Keys** anytime for full cloud/local LLM reasoning."
            )
        elif is_hindi:
            prev_turns = max(0, len(history) - 1)
            mem_note = f" आपकी {len(memories)} सहेजी गई मेमोरी को ध्यान में रखा गया है।" if memories else ""
            sections.append(
                f"नमस्ते! मैंने आपका संदेश पढ़ लिया है: *\"{prompt[:160]}\"*।{mem_note}\n\n"
                f"- **वर्तमान मोड:** `{agent_mode}` (बातचीत में पिछले {prev_turns} संदेश संदर्भ के लिए शामिल हैं)\n"
                "- **सुझाव:** सटीक दस्तावेज़ उत्तर के लिए PDF/DOCX/CSV अपलोड करें, लाइव इंटरनेट परिणामों के लिए **Web Search** चालू करें, या Admin Panel में OpenAI/Gemini/Claude/Ollama API कुंजी जोड़ें।"
            )
        else:
            prev_turns = max(0, len(history) - 1)
            mem_note = ""
            if memories:
                mem_preview = "; ".join(m.content for m in memories[:3])
                mem_note = f"\n- **Active Long-Term Memory:** {mem_preview}"
            sections.append(
                f"I received your request: **\"{prompt[:180]}\"**.\n\n"
                f"- **Engine:** `NEXA Smart Demo` (turn context: {prev_turns} prior messages){mem_note}\n"
                "- **Capabilities ready right now:** Upload PDF/DOCX/CSV/Excel for RAG Q&A, toggle **Web Search**, run Python in the **Code Sandbox**, generate PDF/DOCX/PPTX/Excel docs, or configure OpenAI / Gemini / Claude / Ollama keys in **Admin Panel** for live cloud or local LLM inference."
            )
    else:
        if is_hindi:
            sections.append(
                f"**सारांश:** ऊपर दिए गए {'दस्तावेज़ और वेब ' if (rag_chunks and web_results) else ''}संदर्भ के आधार पर आपके प्रश्न (*\"{prompt[:100]}\"*) का उत्तर तैयार किया गया है।"
            )
        else:
            sections.append(
                f"**Summary:** Synthesized directly from the retrieved context above for your prompt (*\"{prompt[:110]}\"*)."
            )

    return "\n\n".join(sections)


async def stream_llm_response(
    db: Session,
    model_id: str,
    system_prompt: str,
    messages: list[dict[str, Any]],
    agent_mode: str = "assistant",
    language: str = "en",
    rag_chunks: Optional[list[dict[str, Any]]] = None,
    web_results: Optional[list[dict[str, Any]]] = None,
    memories: Optional[list[models.Memory]] = None,
    tool_context: str = "",
    images_b64: Optional[list[dict[str, str]]] = None,
    image_summaries: Optional[list[str]] = None,
) -> AsyncGenerator[str, None]:
    info = resolve_model(model_id)
    keys = get_runtime_keys(db)
    disabled = set(get_system_setting(db, "disabled_models", []) or [])
    if model_id in disabled:
        raise RuntimeError(f"Model '{model_id}' is currently disabled by an administrator.")

    if info.provider == "openai":
        if not keys["openai"]:
            raise RuntimeError("OpenAI API key is not configured. Add OPENAI_API_KEY in Admin Panel or switch to NEXA Smart Pro.")
        async for tok in _stream_openai(keys["openai"], info.id, system_prompt, messages, images_b64):
            yield tok
        return

    if info.provider == "gemini":
        if not keys["gemini"]:
            raise RuntimeError("Gemini API key is not configured. Add GEMINI_API_KEY in Admin Panel or switch to NEXA Smart Pro.")
        async for tok in _stream_gemini(keys["gemini"], info.id, system_prompt, messages, images_b64, agent_mode=agent_mode):
            yield tok
        return

    if info.provider == "claude":
        if not keys["claude"]:
            raise RuntimeError("Anthropic API key is not configured. Add ANTHROPIC_API_KEY in Admin Panel or switch to NEXA Smart Pro.")
        async for tok in _stream_claude(keys["claude"], info.id, system_prompt, messages, images_b64):
            yield tok
        return

    if info.provider == "ollama":
        async for tok in _stream_ollama(keys["ollama"], info.id, system_prompt, messages, images_b64):
            yield tok
        return

    last_prompt = messages[-1]["content"] if messages else ""
    text = _build_demo_response(
        prompt=last_prompt,
        agent_mode=agent_mode,
        language=language,
        rag_chunks=rag_chunks,
        web_results=web_results,
        memories=memories,
        tool_context=tool_context,
        image_summaries=image_summaries,
        history=messages,
    )
    words = re.findall(r"\S+\s*", text)
    batch_size = 6
    for i in range(0, len(words), batch_size):
        yield "".join(words[i : i + batch_size])
        await asyncio.sleep(0)


async def complete_llm_text(
    db: Session,
    model_id: str,
    system_prompt: str,
    prompt: str,
    agent_mode: str = "assistant",
    language: str = "en",
) -> str:
    chunks: list[str] = []
    async for tok in stream_llm_response(
        db=db,
        model_id=model_id,
        system_prompt=system_prompt,
        messages=[{"role": "user", "content": prompt}],
        agent_mode=agent_mode,
        language=language,
    ):
        chunks.append(tok)
    return "".join(chunks)
