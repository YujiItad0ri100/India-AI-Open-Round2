# Implementation Plan — Remaining Work

## 1. Live TMS Ingestion (Webhook + Poller)
- Add `POST /api/webhooks/tms` to ingest `ndr.created` webhook payloads from the TMS and start rescue conversations automatically.
- Add `POST /api/ops/poll-ndr` to poll open NDRs via `TMSClient.fetch_all_ndrs()` (paginated, rate-limited, deduped by AWB) and add a **Poll TMS** button to the Ops Console.

## 2. Boost Multilingual Rule Fallback Accuracy (≥ 95% on 300 convs)
- Fix non-ASCII word boundary matching (`\b` breaks on Devanagari/Tamil in Python regex) in `app/safety.py` and `app/agent.py`.
- Add Hindi/Tamil/Hinglish phrase coverage for:
  - `reattempt` (day offsets & slots)
  - `prepaid` (online/UPI payment intent)
  - `rto` (refuse/cancel/return intent)
  - `close_politely` (Tamil/Hindi abusive phrases)
  - `address_update` (address parsing across scripts)
- Re-run `scripts/eval_harness.py` and verify accuracy jumps sharply from 73%.

## 3. Per-Brand Config Runtime API & Ops Console Polish
- Add `PUT /api/brands/{brand}` to update tone, allowed actions, and languages at runtime (G2).
- Add a clean "Poll TMS" button in `app/static/index.html` with feedback toast.

## 4. Live Sandbox Smoke Test & Deployment Files
- Create `scripts/smoke_tms.py` to test against the real hosted TMS sandbox (`create_tenant` → `list_ndrs` → `check_pincode` → start eval conv → reply → verify write-back).
- Add `Dockerfile` and `Procfile` for one-command deployment (Render/Railway/Fly.io).
- Add unit tests for webhook ingestion, brand config updates, and Hindi/Tamil/Hinglish extraction.
- Update `checkpoints.md` with every completed item ticked.
