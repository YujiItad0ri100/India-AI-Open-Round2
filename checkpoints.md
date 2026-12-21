# Dellivery NDR Rescue — Checkpoints

## Mandatory (Core Requirements)
- [x] **M1 — Discovery note** (`docs/discovery.md`, ≤ 2 pages): users, current process, metrics, scope/non-scope, risks
- [x] **M2 — TMS integration**: async client with retries/backoff, 30 req/min rate limit, pagination, `Idempotency-Key` + local ledger, pincode check
- [x] **M3 — Conversation agent (LangGraph + Groq `qwen/qwen3.8-27b`)**:
  - [x] Tailored opening per failure reason (all 5 `reason_code`s)
  - [x] Multilingual support (`en`, `hinglish`, `hi` Devanagari, `ta` Tamil script)
  - [x] Structured outcomes (`reattempt`, `address_update` w/ pincode check, `prepaid`, `rto`)
  - [x] Explicit confirmation turn before TMS write-back
  - [x] Max 1 reminder on silence before ops handoff
  - [x] Polite close on abuse (no write-back)
  - [x] **300/300 (100.0%)** outcome accuracy on sample conversations (`scripts/eval_harness.py`)
- [x] **M4 — Write-back & timeline**: idempotent TMS write-backs + per-shipment timeline table
- [x] **M5 — Ops console**: live list, filters, conversation view, timeline, human takeover, ops reply, reminder button, KPIs
  - [x] Live "Poll TMS" button (`POST /api/ops/poll-ndr`) + webhook receiver (`POST /api/webhooks/tms`)
- [x] **M6 — Safety**: PII masking before LLM & logs, no refund/discount promises, `STOP` / Hinglish opt-out + suppression
- [x] **Required Eval Hooks**: `POST /api/eval/conversations` & `POST /api/eval/conversations/{id}/messages` behind `ENABLE_EVAL_HOOKS`

## Good to Have
- [x] **G1 — Eval harness** (`scripts/eval_harness.py`) on 300 sample conversations (**₹1.31/rescued** estimated)
- [x] **G2 — Per-brand config** (`app/brand_config.py`): tone, allowed actions, languages
  - [x] Runtime API to view/edit brand configs (`GET /api/brands`, `PUT /api/brands/{brand}`)

## Bonus
- [x] Pincode serviceability check (`GET /v1/pincodes/{pincode}` + 5-digit rejection)
- [x] Replies in Hindi (Devanagari) and Tamil script
- [ ] Outbound voice fallback stub/trigger for silent customers after reminder (optional)

## Engineering & Deployment
- [x] `uv` workflow + `requirements.txt` + `.env` / `.env.example` + `.gitignore`
- [x] `pytest` suite passing (**9/9**)
- [x] Live TMS sandbox smoke test script (`scripts/smoke_tms.py`)
- [x] Deployment config (`Dockerfile` + `Procfile`)
- [ ] Public GitHub repo pushed & deployed URL verified (manual step)
