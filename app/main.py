import logging
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel

from app.agent import process_customer_message, send_reminder, start_conversation
from app.brand_config import BRAND_CONFIGS
from app.config import get_settings
from app.db import (
    get_conn,
    get_conversation,
    get_messages,
    get_metrics,
    get_timeline,
    init_db,
    list_conversations,
    log_timeline,
    save_message,
    utc_now_iso,
)
from app.safety import mask_pii
from app.tms_client import TMSClient, TMSError

settings = get_settings()
logging.basicConfig(
    level=getattr(logging, settings.log_level.upper(), logging.INFO),
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)

STATIC_DIR = Path(__file__).parent / "static"

# Store per-conversation TMS API key in memory only (never logged or persisted in plain text)
_eval_tms_keys: dict[str, str] = {}


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    logger.info(
        "Dellivery NDR Rescue started (eval_hooks=%s, groq_configured=%s)",
        settings.enable_eval_hooks,
        settings.has_groq_key,
    )
    yield


app = FastAPI(title="Dellivery NDR Rescue", version="1.0.0", lifespan=lifespan)


# --- Pydantic Schemas ---
class EvalStartRequest(BaseModel):
    awb: str
    tms_api_key: str


class MessageRequest(BaseModel):
    text: str


class DemoStartRequest(BaseModel):
    awb: str | None = None
    reason_code: str = "CUSTOMER_NOT_REACHABLE"
    language: str = "en"
    brand: str = "boAt"
    city: str = "Bengaluru"
    customer_name: str = "Customer"
    cod_amount: int = 799
    tms_api_key: str | None = None


class TakeoverRequest(BaseModel):
    enabled: bool


class BrandUpdateRequest(BaseModel):
    tone: str | None = None
    allowed_actions: list[str] | None = None
    languages: list[str] | None = None
    support_contact: str | None = None


class PollNDRRequest(BaseModel):
    tms_api_key: str | None = None
    max_pages: int = 2


# --- Health & UI ---
@app.get("/health")
async def health() -> dict[str, Any]:
    return {
        "status": "ok",
        "eval_hooks": settings.enable_eval_hooks,
        "groq_configured": settings.has_groq_key,
        "model": settings.groq_model,
    }


@app.get("/")
async def ops_console():
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/chat")
async def customer_chat():
    return FileResponse(STATIC_DIR / "chat.html")


# --- Required Automated Evaluation Hooks ---
@app.post("/api/eval/conversations")
async def eval_start_conversation(req: EvalStartRequest) -> JSONResponse:
    if not settings.enable_eval_hooks:
        raise HTTPException(status_code=403, detail="Eval hooks disabled")
    try:
        result = await start_conversation(awb=req.awb, tms_api_key=req.tms_api_key)
    except TMSError as exc:
        raise HTTPException(status_code=502, detail=f"TMS error: {exc}") from exc
    _eval_tms_keys[result["conversation_id"]] = req.tms_api_key
    return JSONResponse(result)


@app.post("/api/eval/conversations/{conversation_id}/messages")
async def eval_send_message(conversation_id: str, req: MessageRequest) -> JSONResponse:
    if not settings.enable_eval_hooks:
        raise HTTPException(status_code=403, detail="Eval hooks disabled")
    if not get_conversation(conversation_id):
        raise HTTPException(status_code=404, detail="Conversation not found")
    tms_key = _eval_tms_keys.get(conversation_id) or settings.tms_api_key
    result = await process_customer_message(conversation_id, req.text, tms_api_key=tms_key)
    return JSONResponse(result)


# --- Ops Console & Demo Chat API ---
@app.get("/api/metrics")
async def api_metrics() -> dict[str, Any]:
    return get_metrics()


@app.get("/api/brands")
async def api_brands() -> dict[str, Any]:
    return BRAND_CONFIGS


@app.put("/api/brands/{brand}")
async def api_update_brand(brand: str, req: BrandUpdateRequest) -> dict[str, Any]:
    cfg = dict(BRAND_CONFIGS.get(brand, {
        "tone": "warm, concise, helpful",
        "allowed_actions": ["reattempt", "address_update", "prepaid", "rto"],
        "languages": ["en", "hinglish", "hi", "ta"],
        "support_contact": f"{brand} Delivery Desk",
    }))
    if req.tone is not None:
        cfg["tone"] = req.tone
    if req.allowed_actions is not None:
        cfg["allowed_actions"] = req.allowed_actions
    if req.languages is not None:
        cfg["languages"] = req.languages
    if req.support_contact is not None:
        cfg["support_contact"] = req.support_contact
    BRAND_CONFIGS[brand] = cfg  # type: ignore[assignment]
    return {"brand": brand, "config": cfg}


@app.post("/api/webhooks/tms")
async def api_tms_webhook(payload: dict[str, Any]) -> dict[str, Any]:
    """Ingest ndr.created webhook events from Dellivery TMS."""
    ndr = payload.get("data") or payload.get("ndr") or payload
    awb = ndr.get("awb")
    if not awb:
        raise HTTPException(status_code=400, detail="Missing awb in webhook payload")
    existing = list_conversations(search=awb, limit=1)
    if any(c["awb"] == awb for c in existing):
        return {"ok": True, "deduped": True, "awb": awb}
    res = await start_conversation(awb=awb, ndr_record=ndr)
    return {"ok": True, "deduped": False, "awb": awb, "conversation_id": res["conversation_id"]}


@app.post("/api/ops/poll-ndr")
async def api_poll_ndr(req: PollNDRRequest | None = None) -> dict[str, Any]:
    """Poll open NDRs from the TMS sandbox (paginated, rate-limited, deduped)."""
    api_key = ((req.tms_api_key if req else None) or settings.tms_api_key).strip()
    if not api_key:
        raise HTTPException(status_code=400, detail="TMS_API_KEY not configured")
    client = TMSClient(api_key=api_key)
    try:
        ndrs = await client.fetch_all_ndrs(status="open", max_pages=(req.max_pages if req else 2))
    except TMSError as exc:
        raise HTTPException(status_code=502, detail=f"TMS poll failed: {exc}") from exc

    existing_awbs = {c["awb"] for c in list_conversations(limit=500)}
    created = 0
    for ndr in ndrs:
        awb = ndr.get("awb")
        if not awb or awb in existing_awbs:
            continue
        res = await start_conversation(awb=awb, tms_api_key=api_key, ndr_record=ndr, tms_client=client)
        _eval_tms_keys[res["conversation_id"]] = api_key
        existing_awbs.add(awb)
        created += 1
    return {"ok": True, "fetched": len(ndrs), "created": created}


@app.get("/api/conversations")
async def api_list_conversations(
    status: str | None = Query(default=None),
    reason_code: str | None = Query(default=None),
    language: str | None = Query(default=None),
    outcome: str | None = Query(default=None),
    search: str | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
) -> list[dict[str, Any]]:
    convs = list_conversations(
        status=status,
        reason_code=reason_code,
        language=language,
        outcome=outcome,
        search=search,
        limit=limit,
    )
    # Redact phone/address in ops list response
    for c in convs:
        c.pop("customer_phone", None)
    return convs


@app.get("/api/conversations/{conversation_id}")
async def api_get_conversation(conversation_id: str) -> dict[str, Any]:
    conv = get_conversation(conversation_id)
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found")
    conv.pop("customer_phone", None)
    messages = get_messages(conversation_id)
    timeline = get_timeline(conv["awb"])
    return {"conversation": conv, "messages": messages, "timeline": timeline}


@app.post("/api/conversations")
async def api_start_demo_conversation(req: DemoStartRequest) -> dict[str, Any]:
    import uuid

    awb = req.awb or f"DLVDEMO{uuid.uuid4().hex[:6].upper()}"
    ndr_record = None
    if not req.awb or not (req.tms_api_key or settings.tms_api_key):
        ndr_record = {
            "ndr_id": f"NDRDEMO{uuid.uuid4().hex[:6].upper()}",
            "awb": awb,
            "brand": req.brand,
            "reason_code": req.reason_code,
            "courier_remark": req.reason_code.replace("_", " ").title(),
            "attempt_no": 1,
            "payment_mode": "COD",
            "cod_amount": req.cod_amount,
            "customer": {
                "name": req.customer_name,
                "phone": "9999999999",
                "preferred_language": req.language,
            },
            "address": {"line1": "Demo Address", "city": req.city, "pincode": "560001"},
        }
    result = await start_conversation(
        awb=awb,
        tms_api_key=req.tms_api_key or settings.tms_api_key,
        ndr_record=ndr_record,
    )
    if req.tms_api_key:
        _eval_tms_keys[result["conversation_id"]] = req.tms_api_key
    result["awb"] = awb
    return result


@app.post("/api/conversations/{conversation_id}/messages")
async def api_send_message(conversation_id: str, req: MessageRequest) -> dict[str, Any]:
    if not get_conversation(conversation_id):
        raise HTTPException(status_code=404, detail="Conversation not found")
    tms_key = _eval_tms_keys.get(conversation_id) or settings.tms_api_key
    return await process_customer_message(conversation_id, req.text, tms_api_key=tms_key)


@app.post("/api/conversations/{conversation_id}/takeover")
async def api_takeover(conversation_id: str, req: TakeoverRequest) -> dict[str, Any]:
    conv = get_conversation(conversation_id)
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found")
    new_status = "handoff" if req.enabled else "active"
    with get_conn() as conn:
        conn.execute(
            "UPDATE conversations SET human_takeover = ?, status = ?, updated_at = ? WHERE id = ?",
            (1 if req.enabled else 0, new_status, utc_now_iso(), conversation_id),
        )
    log_timeline(
        conv["awb"],
        "human_takeover_enabled" if req.enabled else "human_takeover_disabled",
        {},
        conversation_id=conversation_id,
    )
    return {"conversation_id": conversation_id, "human_takeover": req.enabled, "status": new_status}


@app.post("/api/conversations/{conversation_id}/ops-reply")
async def api_ops_reply(conversation_id: str, req: MessageRequest) -> dict[str, Any]:
    conv = get_conversation(conversation_id)
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found")
    save_message(conversation_id, "ops", req.text, mask_pii(req.text), {"type": "ops_reply"})
    log_timeline(conv["awb"], "ops_message_sent", {"preview": mask_pii(req.text)[:80]}, conversation_id=conversation_id)
    return {"ok": True}


@app.post("/api/conversations/{conversation_id}/reminder")
async def api_send_reminder(conversation_id: str) -> dict[str, Any]:
    try:
        return await send_reminder(conversation_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.get("/api/shipments/{awb}/timeline")
async def api_timeline(awb: str) -> dict[str, Any]:
    return {"awb": awb, "timeline": get_timeline(awb)}
