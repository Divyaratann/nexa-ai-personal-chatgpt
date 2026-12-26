import io
import os
from pathlib import Path
import tempfile

_TEST_DB = Path(tempfile.gettempdir()) / "nexa_pytest.db"
os.environ["DATABASE_URL"] = f"sqlite:///{_TEST_DB.as_posix()}"

import pytest
from fastapi.testclient import TestClient
from reportlab.pdfgen import canvas

from app.main import app
from app.database import Base, engine, init_db


@pytest.fixture(scope="module")
def client():
    Base.metadata.drop_all(bind=engine)
    init_db()
    with TestClient(app) as c:
        yield c


def _make_pdf_bytes(text: str) -> bytes:
    buf = io.BytesIO()
    c = canvas.Canvas(buf)
    c.drawString(72, 720, text)
    c.save()
    return buf.getvalue()


def test_health(client: TestClient):
    res = client.get("/api/health")
    assert res.status_code == 200
    assert res.json()["status"] == "ok"


def test_auth_admin_and_user_isolation(client: TestClient):
    # First registered user automatically receives admin role
    r1 = client.post(
        "/api/auth/register",
        json={"email": "admin@nexa.ai", "username": "NexaAdmin", "password": "StrongPassword123!"},
    )
    assert r1.status_code == 201
    admin_data = r1.json()
    assert admin_data["user"]["role"] == "admin"
    admin_headers = {"Authorization": f"Bearer {admin_data['access_token']}"}

    # Second user receives standard user role
    r2 = client.post(
        "/api/auth/register",
        json={"email": "user@nexa.ai", "username": "RegularUser", "password": "UserPassword123!"},
    )
    assert r2.status_code == 201
    user_data = r2.json()
    assert user_data["user"]["role"] == "user"
    user_headers = {"Authorization": f"Bearer {user_data['access_token']}"}

    # Regular user cannot access admin endpoints
    forbidden = client.get("/api/admin/overview", headers=user_headers)
    assert forbidden.status_code == 403

    # Admin can access overview & settings
    ok = client.get("/api/admin/overview", headers=admin_headers)
    assert ok.status_code == 200
    assert ok.json()["total_users"] >= 2


def test_chat_memory_rag_tools_sandbox_and_exports(client: TestClient):
    login = client.post("/api/auth/login", json={"email": "admin@nexa.ai", "password": "StrongPassword123!"})
    assert login.status_code == 200
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

    # Upload PDF for RAG
    pdf_bytes = _make_pdf_bytes("NEXA AI architecture uses FastAPI, Next.js, and hybrid vector retrieval.")
    up_pdf = client.post(
        "/api/documents/upload",
        headers=headers,
        files={"file": ("nexa_arch.pdf", pdf_bytes, "application/pdf")},
    )
    assert up_pdf.status_code == 201
    doc_id = up_pdf.json()["id"]
    assert up_pdf.json()["chunk_count"] >= 1

    # Query RAG
    rag_res = client.post("/api/documents/query", headers=headers, json={"query": "hybrid vector retrieval", "top_k": 3})
    assert rag_res.status_code == 200
    assert len(rag_res.json()["results"]) >= 1
    assert rag_res.json()["results"][0]["filename"] == "nexa_arch.pdf"

    # Upload CSV & analyze data
    csv_data = b"region,revenue,units\nNorth,1200,10\nSouth,1800,15\nWest,1500,12\n"
    up_csv = client.post(
        "/api/documents/upload",
        headers=headers,
        files={"file": ("sales.csv", csv_data, "text/csv")},
    )
    assert up_csv.status_code == 201
    csv_id = up_csv.json()["id"]

    analyze = client.post("/api/tools/analyze-data", headers=headers, json={"document_id": csv_id})
    assert analyze.status_code == 200
    assert analyze.json()["row_count"] == 3

    # Safe Calculator
    calc = client.post("/api/tools/calculate", headers=headers, json={"expression": "sqrt(144) + 2**5"})
    assert calc.status_code == 200
    assert calc.json()["result"] == 44

    # Sandbox Execution (allowed vs blocked)
    sb_ok = client.post("/api/sandbox/execute", headers=headers, json={"code": "import math\nprint(math.factorial(6))"})
    assert sb_ok.status_code == 200
    assert sb_ok.json()["success"] is True
    assert "720" in sb_ok.json()["stdout"]

    sb_blocked = client.post("/api/sandbox/execute", headers=headers, json={"code": "import os\nprint(os.listdir('.'))"})
    assert sb_blocked.status_code == 400

    # Streaming Chat + Automatic Long-Term Memory extraction
    stream_res = client.post(
        "/api/chat/stream",
        headers=headers,
        json={
            "message": "Remember that my favorite framework is FastAPI. Explain NEXA AI architecture.",
            "model_id": "nexa-demo-pro",
            "agent_mode": "assistant",
            "use_rag": True,
            "document_ids": [doc_id],
        },
    )
    assert stream_res.status_code == 200
    body = stream_res.text
    assert "event: done" in body

    # Verify memory saved
    mems = client.get("/api/memories", headers=headers)
    assert mems.status_code == 200
    assert any("FastAPI" in m["content"] for m in mems.json())

    # Smart search across chats & docs
    search_res = client.get("/api/search/smart?q=FastAPI", headers=headers)
    assert search_res.status_code == 200
    assert len(search_res.json()["chats"]) >= 1
    assert len(search_res.json()["documents"]) >= 1

    # Conversation export (PDF, DOCX, TXT)
    convs = client.get("/api/conversations", headers=headers).json()
    conv_id = convs[0]["id"]
    for fmt in ("pdf", "docx", "txt"):
        exp = client.get(f"/api/conversations/{conv_id}/export?format={fmt}", headers=headers)
        assert exp.status_code == 200
        assert len(exp.content) > 50

    # Document Generation (PDF, DOCX, PPTX, XLSX)
    for dtype in ("pdf", "docx", "pptx", "xlsx"):
        gen = client.post(
            "/api/documents/generate",
            headers=headers,
            json={"doc_type": dtype, "title": f"Q4 Plan {dtype}", "prompt": "Quarterly AI roadmap"},
        )
        assert gen.status_code == 201
        dl = client.get(gen.json()["download_url"], headers=headers)
        assert dl.status_code == 200
        assert len(dl.content) > 100

    # Image Generation fallback PNG
    img_gen = client.post("/api/images/generate", headers=headers, json={"prompt": "Futuristic AI dashboard", "style": "cyberpunk"})
    assert img_gen.status_code == 201
    img_dl = client.get(img_gen.json()["download_url"], headers=headers)
    assert img_dl.status_code == 200
    assert img_dl.headers["content-type"] == "image/png"

    # External Developer API key flow
    key_res = client.post("/api/keys", headers=headers, json={"name": "Integration Test Key"})
    assert key_res.status_code == 201
    raw_key = key_res.json()["raw_key"]

    v1_res = client.post(
        "/api/v1/chat/completions",
        headers={"X-API-Key": raw_key},
        json={"model": "nexa-demo-pro", "messages": [{"role": "user", "content": "Hello via external API"}], "use_rag": True},
    )
    assert v1_res.status_code == 200
    assert v1_res.json()["choices"][0]["message"]["content"]


def test_multimodal_office_and_cross_user_isolation(client: TestClient):
    from docx import Document as DocxDocument
    from openpyxl import Workbook
    from PIL import Image

    admin_login = client.post("/api/auth/login", json={"email": "admin@nexa.ai", "password": "StrongPassword123!"})
    admin_headers = {"Authorization": f"Bearer {admin_login.json()['access_token']}"}
    user_login = client.post("/api/auth/login", json={"email": "user@nexa.ai", "password": "UserPassword123!"})
    user_headers = {"Authorization": f"Bearer {user_login.json()['access_token']}"}

    # Upload DOCX & XLSX
    docx_buf = io.BytesIO()
    d = DocxDocument()
    d.add_paragraph("NEXA Word Document specifies enterprise SSO and encrypted vault controls.")
    d.save(docx_buf)
    up_docx = client.post(
        "/api/documents/upload",
        headers=admin_headers,
        files={"file": ("policy.docx", docx_buf.getvalue(), "application/vnd.openxmlformats-officedocument.wordprocessingml.document")},
    )
    assert up_docx.status_code == 201

    xlsx_buf = io.BytesIO()
    wb = Workbook()
    ws = wb.active
    ws.append(["Department", "Budget"])
    ws.append(["AI Research", 50000])
    wb.save(xlsx_buf)
    up_xlsx = client.post(
        "/api/documents/upload",
        headers=admin_headers,
        files={"file": ("budget.xlsx", xlsx_buf.getvalue(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
    )
    assert up_xlsx.status_code == 201

    # Query RAG across DOCX and XLSX
    q_res = client.post("/api/documents/query", headers=admin_headers, json={"query": "encrypted vault controls", "top_k": 3})
    assert q_res.status_code == 200
    assert any(hit["filename"] == "policy.docx" for hit in q_res.json()["results"])

    # Image upload + Vision understanding
    img_buf = io.BytesIO()
    Image.new("RGB", (120, 80), color=(45, 90, 200)).save(img_buf, format="PNG")
    vision_res = client.post(
        "/api/images/understand",
        headers=admin_headers,
        data={"question": "What are the dimensions and dominant color?", "model_id": "nexa-demo-pro"},
        files={"file": ("sample.png", img_buf.getvalue(), "image/png")},
    )
    assert vision_res.status_code == 200
    assert "120" in vision_res.json()["answer"]

    # Summarize & Translate tools + Dashboard
    sum_res = client.post(
        "/api/tools/summarize",
        headers=admin_headers,
        json={"text": "First sentence is long enough to keep. Second sentence adds detail. Third sentence concludes cleanly.", "style": "bullets"},
    )
    assert sum_res.status_code == 200
    assert sum_res.json()["summary"]

    tr_res = client.post(
        "/api/tools/translate",
        headers=admin_headers,
        json={"text": "Hello NEXA", "target_language": "Hindi"},
    )
    assert tr_res.status_code == 200

    dash = client.get("/api/dashboard/stats", headers=admin_headers)
    assert dash.status_code == 200
    assert dash.json()["counts"]["documents"] >= 3

    # Cross-user access control check: regular user cannot access admin's artifact or conversation
    admin_art_id = vision_res.json()["artifact"]["id"]
    denied_art = client.get(f"/api/artifacts/{admin_art_id}/download", headers=user_headers)
    assert denied_art.status_code == 403

    admin_convs = client.get("/api/conversations", headers=admin_headers).json()
    denied_conv = client.get(f"/api/conversations/{admin_convs[0]['id']}", headers=user_headers)
    assert denied_conv.status_code == 404

