from datetime import datetime
from typing import Any, Literal, Optional
from pydantic import BaseModel, Field


class UserRegister(BaseModel):
    email: str = Field(min_length=3, max_length=255)
    username: str = Field(min_length=2, max_length=80)
    password: str = Field(min_length=6, max_length=256)
    preferred_language: str = "en"


class UserLogin(BaseModel):
    email: str
    password: str


class UserProfileUpdate(BaseModel):
    username: Optional[str] = Field(default=None, min_length=2, max_length=80)
    preferred_language: Optional[str] = None
    custom_instructions: Optional[str] = Field(default=None, max_length=4000)
    ai_personality: Optional[str] = None
    response_style: Optional[str] = None
    default_model: Optional[str] = None


class UserOut(BaseModel):
    id: str
    email: str
    username: str
    role: str
    is_active: bool
    preferred_language: str
    custom_instructions: str
    ai_personality: str
    response_style: str
    default_model: str
    created_at: datetime

    model_config = {"from_attributes": True}


class AuthTokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


class ConversationCreate(BaseModel):
    title: str = "New Chat"
    model_id: str = "nexa-demo-pro"
    agent_mode: str = "assistant"
    language: str = "en"


class ConversationUpdate(BaseModel):
    title: Optional[str] = Field(default=None, min_length=1, max_length=255)
    model_id: Optional[str] = None
    agent_mode: Optional[str] = None
    is_pinned: Optional[bool] = None
    language: Optional[str] = None


class MessageOut(BaseModel):
    id: str
    conversation_id: str
    role: str
    content: str
    model_used: Optional[str] = None
    agent_used: Optional[str] = None
    tokens_used: int = 0
    metadata: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime


class ConversationOut(BaseModel):
    id: str
    title: str
    model_id: str
    agent_mode: str
    summary: str = ""
    is_pinned: bool
    language: str
    created_at: datetime
    updated_at: datetime
    message_count: Optional[int] = None


class ChatStreamRequest(BaseModel):
    conversation_id: Optional[str] = None
    message: str = Field(min_length=1, max_length=32000)
    model_id: Optional[str] = None
    agent_mode: Optional[Literal["assistant", "research", "coder", "analyst", "supervisor"]] = None
    use_rag: bool = True
    use_web_search: bool = False
    document_ids: list[str] = Field(default_factory=list)
    image_artifact_ids: list[str] = Field(default_factory=list)
    language: Optional[str] = None


class RagQueryRequest(BaseModel):
    query: str = Field(min_length=1, max_length=2000)
    document_ids: list[str] = Field(default_factory=list)
    top_k: int = Field(default=5, ge=1, le=20)


class DocumentGenerateRequest(BaseModel):
    doc_type: Literal["pdf", "docx", "pptx", "xlsx"]
    title: str = Field(min_length=1, max_length=200)
    prompt: str = Field(min_length=1, max_length=10000)
    model_id: Optional[str] = None
    language: str = "en"
    conversation_id: Optional[str] = None


class SandboxExecuteRequest(BaseModel):
    code: str = Field(min_length=1, max_length=20000)
    timeout_seconds: Optional[int] = Field(default=None, ge=1, le=10)


class CalculatorRequest(BaseModel):
    expression: str = Field(min_length=1, max_length=500)


class SummarizeRequest(BaseModel):
    text: str = Field(min_length=1, max_length=50000)
    style: Literal["concise", "detailed", "bullets"] = "concise"
    model_id: Optional[str] = None
    language: str = "en"


class TranslateRequest(BaseModel):
    text: str = Field(min_length=1, max_length=25000)
    target_language: str = Field(min_length=2, max_length=50)
    source_language: str = "auto"
    model_id: Optional[str] = None


class DataAnalyzeRequest(BaseModel):
    document_id: Optional[str] = None
    csv_text: Optional[str] = None
    question: Optional[str] = None
    model_id: Optional[str] = None


class ImageGenerateRequest(BaseModel):
    prompt: str = Field(min_length=1, max_length=2000)
    style: str = "digital-art"
    size: str = "1024x1024"
    conversation_id: Optional[str] = None


class VoiceSynthesizeRequest(BaseModel):
    text: str = Field(min_length=1, max_length=4000)
    voice: str = "alloy"
    language: str = "en"


class MemoryCreate(BaseModel):
    category: str = Field(default="preference", max_length=50)
    content: str = Field(min_length=2, max_length=1000)
    importance: float = Field(default=0.8, ge=0.1, le=1.0)


class ApiKeyCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    scopes: str = "chat,rag,models"


class AdminUserUpdate(BaseModel):
    role: Optional[Literal["user", "admin"]] = None
    is_active: Optional[bool] = None


class AdminSettingsUpdate(BaseModel):
    allow_registration: Optional[bool] = None
    rate_limit_per_minute: Optional[int] = Field(default=None, ge=5, le=5000)
    max_upload_mb: Optional[int] = Field(default=None, ge=1, le=100)
    sandbox_enabled: Optional[bool] = None
    web_search_enabled: Optional[bool] = None
    default_model: Optional[str] = None
    disabled_models: Optional[list[str]] = None
    ollama_base_url: Optional[str] = None
    openai_api_key: Optional[str] = None
    gemini_api_key: Optional[str] = None
    anthropic_api_key: Optional[str] = None
    tavily_api_key: Optional[str] = None


class ExternalChatRequest(BaseModel):
    model: str = "nexa-demo-pro"
    messages: list[dict[str, Any]]
    temperature: float = 0.7
    use_rag: bool = False
    use_web_search: bool = False
