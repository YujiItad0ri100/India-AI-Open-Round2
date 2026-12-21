# Discovery Note — Dellivery NDR Rescue Pilot

## 1. Users & Stakeholders
| Role | Primary Need |
|---|---|
| **COD Customers** (D2C shoppers) | Fast, clear chat in their preferred language (English, Hindi, Hinglish, Tamil) to reschedule, fix address, pay online, or decline cleanly. |
| **NDR Desk Agents** (40-person team, Gurugram) | See every active NDR, filter by reason/status, and take over edge cases (no-reply, abuse, disputes) without losing context. |
| **Head of Last-Mile Ops** (Ritu Malhotra) | Lower RTO rate, higher re-attempt success, faster resolution, and cost < ₹10 per rescued shipment. |
| **TMS Engineering** (Karan) | Zero double-booked re-attempts, respect 30 req/min limit, handle 5xx flakiness cleanly. |
| **Legal & Brand Partners** | No PII in third-party LLM logs, strict `STOP` opt-out enforcement, zero unauthorized refunds/discounts. |

## 2. Current Process (As-Is)
1. ~18% of COD orders fail on the first delivery attempt, generating an NDR in the legacy TMS.
2. Ops agents pull spreadsheets and manually call customers.
3. Only ~35% of customers are reached—often after couriers have already marked shipments for return (RTO).
4. Each RTO costs the brand ₹150–₹200 in two-way freight.

## 3. Pilot Goals & Success Metrics (4 Weeks)
| Metric | Baseline | Target |
|---|---|---|
| Contacted within 30 min | ~35% (manual calls) | ≥ 95% (automated chat) |
| RTO rate (pilot brands) | 31% | **< 24%** |
| Re-attempt success rate | — | **> 70%** |
| Median time to resolve | Hours / days | **< 2 hours** |
| Cost per rescued shipment | High (manual calling) | **< ₹10** |
| Double-booked re-attempts | Occasional vendor bugs | **0** |

## 4. Scope vs. Non-Scope
**In Scope (5-day Pilot):**
- Poll paginated TMS NDR feed (`50/page`) with rate limiting (`30 req/min`), retry/backoff, and `Idempotency-Key` on all writes.
- Multilingual WhatsApp-style web chat agent (English, Hinglish, Hindi script, Tamil script) for all 5 failure reasons (`CUSTOMER_NOT_REACHABLE`, `ADDRESS_ISSUE`, `FUTURE_DELIVERY_REQUESTED`, `CUSTOMER_REFUSED`, `COD_NOT_READY`).
- Explicit confirmation turn before any TMS write-back (re-attempt slot, address update with pincode validation, switch to prepaid, RTO).
- Safety guardrails: PII masking before LLM/logs, no refund/discount promises, `STOP` / opt-out detection & suppression, max 1 reminder, polite close on abuse.
- Per-shipment event timeline + Ops Console with filters, human takeover toggle, and live KPIs.
- Eval harness over the 300 sample conversations + required `/api/eval/*` test hooks.
- Per-brand config (tone, allowed actions, languages).

**Out of Scope:**
- Real WhatsApp Business API / Meta BSP onboarding (simulated via web chat UI).
- Processing refunds, discounts, or coupon codes.
- Re-attempt scheduling beyond +3 days (IST) or on Sundays.
- Full ERP/CRM billing migration or multi-region TMS HA refactor.

## 5. Key Risks & Mitigations
| Risk | Mitigation |
|---|---|
| **Double-booking on flaky TMS** (lost response after write succeeded) | Deterministic `Idempotency-Key` derived from `(awb, action, canonical_payload)` + local write ledger. |
| **Rate limit exhaustion (`429`)** | Token-bucket limiter capped at 30 req/min per API key + `Retry-After` honoring. |
| **PII leakage to LLM / logs** | Regex + field-based PII redaction middleware strips phones and addresses before LLM calls and logging. |
| **Unauthorized promises** | Both prompt constraints and deterministic output guardrails block refund/discount/free-delivery commitments. |
| **Invalid dates or pincodes** | Strict IST date validator (today..+3 days, no Sunday) and TMS `GET /v1/pincodes/{pincode}` check before address write-back. |
| **Customer harassment / spam** | Max 1 reminder before ops handoff; instant `STOP` / opt-out suppression persisted and synced to TMS. |
