# Dellivery NDR Rescue

AI-powered multilingual NDR (Non-Delivery Report) rescue agent + Ops Console built with **FastAPI**, **Python**, **Groq**, and **`uv`**.

## Setup (with `uv`)
```bash
uv venv
uv pip install -r requirements.txt
cp .env.example .env   # Add your GROQ_API_KEY
```

## Run Server
```bash
uv run uvicorn app.main:app --reload --port 8000
```
- **Ops Console:** `http://localhost:8000/`
- **WhatsApp Chat Simulator:** `http://localhost:8000/chat`
- **Health Check:** `http://localhost:8000/health`

## Required Eval Hooks (`ENABLE_EVAL_HOOKS=true`)
- `POST /api/eval/conversations` — `{"awb", "tms_api_key"}` → `{"conversation_id", "messages": [{"text"}]}`
- `POST /api/eval/conversations/{id}/messages` — `{"text"}` → `{"messages": [{"text"}]}`

## Run Tests & Eval Harness
```bash
uv run pytest -v
uv run python scripts/eval_harness.py
```

## Docs
- [Discovery Note](docs/discovery.md)
