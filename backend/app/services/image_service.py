import base64
import hashlib
import io
import json
from pathlib import Path
from typing import Any, Optional
import uuid

import httpx
from PIL import Image, ImageDraw
from sqlalchemy.orm import Session

from app.config import settings
from app import models
from app.services.llm_service import get_runtime_keys


def inspect_image_metadata(file_path: Path) -> dict[str, Any]:
    with Image.open(file_path) as img:
        width, height = img.size
        fmt = img.format or "PNG"
        mode = img.mode
        rgb = img.convert("RGB").resize((16, 16))
        pixels = list(rgb.get_flattened_data() if hasattr(rgb, "get_flattened_data") else rgb.getdata())
        avg_r = sum(p[0] for p in pixels) // len(pixels)
        avg_g = sum(p[1] for p in pixels) // len(pixels)
        avg_b = sum(p[2] for p in pixels) // len(pixels)
        return {
            "width": width,
            "height": height,
            "format": fmt,
            "mode": mode,
            "dominant_rgb": [avg_r, avg_g, avg_b],
            "hex_color": f"#{avg_r:02x}{avg_g:02x}{avg_b:02x}",
        }


def encode_image_base64(file_path: Path, mime_type: str) -> dict[str, str]:
    raw = file_path.read_bytes()
    return {"mime_type": mime_type, "b64": base64.b64encode(raw).decode("ascii")}


def _generate_local_canvas_png(prompt: str, style: str, width: int = 768, height: int = 768) -> bytes:
    seed = hashlib.sha256(f"{prompt}:{style}".encode("utf-8")).digest()
    c1 = (30 + seed[0] % 80, 30 + seed[1] % 70, 90 + seed[2] % 130)
    c2 = (100 + seed[3] % 130, 40 + seed[4] % 120, 120 + seed[5] % 120)

    img = Image.new("RGB", (width, height), c1)
    draw = ImageDraw.Draw(img, "RGBA")

    for y in range(height):
        t = y / max(1, height - 1)
        r = int(c1[0] * (1 - t) + c2[0] * t)
        g = int(c1[1] * (1 - t) + c2[1] * t)
        b = int(c1[2] * (1 - t) + c2[2] * t)
        draw.line([(0, y), (width, y)], fill=(r, g, b, 255))

    for i in range(6):
        cx = int((seed[(i * 2) % 32] / 255) * width)
        cy = int((seed[(i * 2 + 1) % 32] / 255) * height)
        rad = 70 + (seed[(i + 7) % 32] % 150)
        alpha = 45 + (seed[(i + 13) % 32] % 55)
        col = (
            min(255, c2[0] + i * 18),
            min(255, 160 + seed[(i + 3) % 32] % 80),
            245,
            alpha,
        )
        draw.ellipse([cx - rad, cy - rad, cx + rad, cy + rad], fill=col)

    draw.rectangle([36, height - 150, width - 36, height - 36], fill=(15, 23, 42, 195), outline=(148, 163, 184, 120), width=2)
    title_text = f"NEXA AI Studio ({style})"
    body_text = prompt[:95] + ("..." if len(prompt) > 95 else "")
    draw.text((56, height - 126), title_text, fill=(165, 180, 252, 255))
    draw.text((56, height - 92), body_text, fill=(241, 245, 249, 255))
    draw.text((56, height - 60), "Local Preview Canvas (connect OpenAI or Gemini key for photoreal AI synthesis)", fill=(148, 163, 184, 255))

    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


async def generate_image_artifact(
    db: Session,
    user_id: str,
    prompt: str,
    style: str = "digital-art",
    size: str = "1024x1024",
    conversation_id: Optional[str] = None,
) -> models.GeneratedArtifact:
    keys = get_runtime_keys(db)
    png_bytes: Optional[bytes] = None
    provider_used = "local-canvas-demo"

    if keys["openai"]:
        try:
            async with httpx.AsyncClient(timeout=90.0) as client:
                resp = await client.post(
                    "https://api.openai.com/v1/images/generations",
                    headers={"Authorization": f"Bearer {keys['openai']}", "Content-Type": "application/json"},
                    json={
                        "model": "dall-e-3",
                        "prompt": f"{prompt}. Style: {style}",
                        "n": 1,
                        "size": size if size in {"1024x1024", "1024x1792", "1792x1024"} else "1024x1024",
                        "response_format": "b64_json",
                    },
                )
                if resp.status_code == 200:
                    b64 = resp.json()["data"][0]["b64_json"]
                    png_bytes = base64.b64decode(b64)
                    provider_used = "openai-dall-e-3"
        except Exception:
            png_bytes = None

    if png_bytes is None and keys["gemini"]:
        try:
            url = f"https://generativelanguage.googleapis.com/v1beta/models/imagen-3.0-generate-002:predict?key={keys['gemini']}"
            async with httpx.AsyncClient(timeout=90.0) as client:
                resp = await client.post(
                    url,
                    json={"instances": [{"prompt": f"{prompt}, {style}"}], "parameters": {"sampleCount": 1}},
                )
                if resp.status_code == 200:
                    preds = resp.json().get("predictions", [])
                    if preds and preds[0].get("bytesBase64Encoded"):
                        png_bytes = base64.b64decode(preds[0]["bytesBase64Encoded"])
                        provider_used = "gemini-imagen-3"
        except Exception:
            png_bytes = None

    if png_bytes is None:
        png_bytes = _generate_local_canvas_png(prompt, style)

    user_dir = settings.GENERATED_DIR / user_id
    user_dir.mkdir(parents=True, exist_ok=True)
    filename = f"nexa_img_{uuid.uuid4().hex[:10]}.png"
    out_path = user_dir / filename
    out_path.write_bytes(png_bytes)

    artifact = models.GeneratedArtifact(
        user_id=user_id,
        conversation_id=conversation_id,
        artifact_type="image",
        title=prompt[:120],
        prompt=prompt,
        file_path=str(out_path),
        mime_type="image/png",
        metadata_json=json.dumps({"provider": provider_used, "style": style, "size": size, "filename": filename}),
    )
    db.add(artifact)
    db.commit()
    db.refresh(artifact)
    return artifact
