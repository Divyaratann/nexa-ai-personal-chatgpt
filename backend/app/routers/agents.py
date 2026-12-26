from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.database import get_db
from app import models, schemas
from app.security import get_current_user
from app.services.llm_service import build_system_prompt, complete_llm_text
from app.services.rag_service import query_rag
from app.services.search_service import fetch_webpage_excerpt, smart_search, web_search
from app.services.tools_service import analyze_tabular_data, safe_calculate, summarize_text, translate_text


router = APIRouter(prefix="/api", tags=["Agents, Search & Tools"])


@router.get("/search/web")
async def search_web_endpoint(
    q: str = Query(min_length=1, max_length=300),
    max_results: int = Query(default=6, ge=1, le=12),
    _user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    results = await web_search(db, q, max_results=max_results)
    return {"query": q, "results": results}


@router.get("/search/smart")
def smart_search_endpoint(
    q: str = Query(min_length=1, max_length=300),
    scope: str = Query(default="all", pattern="^(all|chats|documents)$"),
    user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return smart_search(db, user_id=user.id, query=q, scope=scope)


@router.post("/agents/research")
async def run_research_agent(
    payload: schemas.RagQueryRequest,
    model_id: str = Query(default="nexa-demo-pro"),
    user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rag_hits = query_rag(db, user.id, payload.query, document_ids=payload.document_ids or None, top_k=payload.top_k)
    web_hits = await web_search(db, payload.query, max_results=6)
    excerpts = []
    for item in web_hits[:2]:
        txt = await fetch_webpage_excerpt(item["url"], max_chars=1200)
        if txt:
            excerpts.append(f"{item['title']} ({item['url']}): {txt}")

    sys_prompt = build_system_prompt(
        user=user,
        agent_mode="research",
        language=user.preferred_language,
        rag_chunks=rag_hits,
        web_results=web_hits,
        tool_context="\n\n".join(excerpts),
    )
    report = await complete_llm_text(
        db=db,
        model_id=model_id or user.default_model,
        system_prompt=sys_prompt,
        prompt=f"Generate a comprehensive, cited research report on: {payload.query}",
        agent_mode="research",
        language=user.preferred_language,
    )
    return {
        "query": payload.query,
        "report": report,
        "web_sources": web_hits,
        "document_sources": rag_hits,
    }


@router.post("/tools/calculate")
def tool_calculate(payload: schemas.CalculatorRequest, _user: models.User = Depends(get_current_user)):
    try:
        return safe_calculate(payload.expression)
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.post("/tools/analyze-data")
def tool_analyze_data(
    payload: schemas.DataAnalyzeRequest,
    user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        return analyze_tabular_data(db, user.id, document_id=payload.document_id, csv_text=payload.csv_text)
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.post("/tools/summarize")
async def tool_summarize(
    payload: schemas.SummarizeRequest,
    user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    model_id = payload.model_id or user.default_model
    summary = await summarize_text(
        db=db,
        text=payload.text,
        style=payload.style,
        model_id=model_id,
        language=payload.language or user.preferred_language,
    )
    return {"style": payload.style, "summary": summary}


@router.post("/tools/translate")
async def tool_translate(
    payload: schemas.TranslateRequest,
    user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    model_id = payload.model_id or user.default_model
    translated = await translate_text(
        db=db,
        text=payload.text,
        target_language=payload.target_language,
        source_language=payload.source_language,
        model_id=model_id,
    )
    return {"target_language": payload.target_language, "translation": translated}
