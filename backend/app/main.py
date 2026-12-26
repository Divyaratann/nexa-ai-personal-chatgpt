from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.database import init_db
from app.routers import admin, agents, auth, chat, dashboard, documents, external_api, media, memory, sandbox
from app.services.llm_service import close_shared_http_client, warmup_gemini_connection


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    await warmup_gemini_connection()
    yield
    await close_shared_http_client()


app = FastAPI(
    title="NEXA AI – Personal ChatGPT Platform",
    description="Full-stack AI assistant API with Multi-LLM routing, Hybrid RAG, Memory, Agentic AI, Sandbox & Studios.",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def security_headers_middleware(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    return response


app.include_router(auth.router)
app.include_router(chat.router)
app.include_router(documents.router)
app.include_router(agents.router)
app.include_router(sandbox.router)
app.include_router(media.router)
app.include_router(memory.router)
app.include_router(dashboard.router)
app.include_router(admin.router)
app.include_router(external_api.router)


@app.get("/api/health")
def health_check():
    return {"status": "ok", "service": settings.APP_NAME, "environment": settings.ENVIRONMENT}
