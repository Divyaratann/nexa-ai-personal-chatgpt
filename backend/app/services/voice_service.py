from typing import Any, Optional

import httpx
from sqlalchemy.orm import Session

from app.services.llm_service import get_runtime_keys


async def transcribe_audio(db: Session, filename: str, audio_bytes: bytes, content_type: str, language: Optional[str] = None) -> dict[str, Any]:
    keys = get_runtime_keys(db)
    if keys["openai"]:
        async with httpx.AsyncClient(timeout=60.0) as client:
            files = {"file": (filename, audio_bytes, content_type or "audio/webm")}
            data: dict[str, str] = {"model": "whisper-1"}
            if language:
                data["language"] = language
            resp = await client.post(
                "https://api.openai.com/v1/audio/transcriptions",
                headers={"Authorization": f"Bearer {keys['openai']}"},
                files=files,
                data=data,
            )
            if resp.status_code == 200:
                return {"text": resp.json().get("text", ""), "provider": "openai-whisper"}
            raise RuntimeError(f"Whisper error ({resp.status_code}): {resp.text[:250]}")

    return {
        "text": "",
        "provider": "browser-fallback",
        "message": "No OpenAI API key configured for Whisper server transcription. Use the built-in browser microphone speech recognition.",
    }


async def synthesize_speech(db: Session, text: str, voice: str = "alloy") -> Optional[bytes]:
    keys = get_runtime_keys(db)
    if not keys["openai"]:
        return None
    async with httpx.AsyncClient(timeout=60.0) as client:
        resp = await client.post(
            "https://api.openai.com/v1/audio/speech",
            headers={"Authorization": f"Bearer {keys['openai']}", "Content-Type": "application/json"},
            json={"model": "tts-1", "voice": voice, "input": text[:4000]},
        )
        if resp.status_code == 200:
            return resp.content
        raise RuntimeError(f"TTS error ({resp.status_code}): {resp.text[:250]}")
