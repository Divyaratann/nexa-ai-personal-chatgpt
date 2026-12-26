# NEXA AI – Personal ChatGPT Platform

Full-stack AI Assistant featuring Multi-LLM routing (OpenAI, Google Gemini, Anthropic Claude, Ollama local LLMs, plus built-in NEXA Demo Engine), Hybrid RAG (PDF, DOCX, TXT, CSV, Excel), Long-Term & Conversation Memory, Agentic AI (Research, Coding, Analyst, Supervisor), Isolated Python Sandbox, Image Generation & Vision Q&A, Document Studio (PDF, DOCX, PPTX, XLSX), Voice Assistant, Multi-language UI (English, Hindi, Spanish, French, German, Japanese), Admin Panel, External API Keys, and Cloud Serverless Deployment configs.

## Local Quick Start

### 1. Backend (FastAPI)
```powershell
cd d:\dex.di\backend
copy .env.example .env
.\.venv\Scripts\uvicorn.exe app.main:app --reload --port 8000
```
API docs available at `http://localhost:8000/docs`.

### 2. Frontend (Next.js)
```powershell
cd d:\dex.di\frontend
copy .env.example .env.local
npm run dev
```
Open `http://localhost:3000`. The **first registered user** automatically becomes **Administrator** and can configure OpenAI/Gemini/Claude/Ollama keys in the Admin Panel.

### 3. Run Backend Tests
```powershell
cd d:\dex.di\backend
.\.venv\Scripts\python.exe -m pytest -v
```

## Cloud Serverless Deployment (Vercel / Netlify + Render / Railway)

### Frontend on Vercel
1. Import `frontend/` into Vercel (uses `frontend/vercel.json`).
2. Set environment variable `NEXT_PUBLIC_API_URL` to your deployed backend URL (e.g., `https://nexa-ai-backend.onrender.com`).

### Frontend on Netlify
1. Connect the GitHub repository in Netlify (root `netlify.toml` sets `base = "frontend"` and `@netlify/plugin-nextjs`).
2. In **Netlify → Site Configuration → Environment Variables**, set `NEXT_PUBLIC_API_URL` to your deployed Render/Railway backend URL (Netlify only hosts the Next.js UI; the Python FastAPI backend must be deployed on Render or Railway).

### Backend on Render or Railway
- **Render**: Connect repo with root `render.yaml` (provisions FastAPI web service + PostgreSQL database). Set `CORS_ORIGINS` to your Vercel/Netlify URL (e.g., `https://your-site.netlify.app`).
- **Railway**: Deploy `backend/` using `backend/Dockerfile` and `backend/railway.json`. Attach a PostgreSQL plugin (`DATABASE_URL`) and set `SECRET_KEY` and `CORS_ORIGINS`.
