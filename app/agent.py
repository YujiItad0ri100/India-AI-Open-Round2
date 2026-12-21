import json
import logging
import re
import uuid
from datetime import timedelta
from typing import Any

from groq import AsyncGroq

from app import templates as T
from app.brand_config import get_brand_config
from app.config import get_settings
from app.db import (
    get_conn,
    get_conversation,
    get_messages,
    is_opted_out,
    log_timeline,
    mark_opted_out,
    save_message,
    utc_now_iso,
)
from app.safety import (
    contains_forbidden_promise,
    detect_abuse,
    detect_language,
    detect_opt_out,
    detect_promise_request,
    extract_pincode_candidates,
    is_confirmation_yes,
    is_valid_pincode_format,
    ist_today,
    mask_pii,
    resolve_reattempt_date,
    valid_reattempt_dates,
)
from app.tms_client import TMSClient, TMSError

logger = logging.getLogger(__name__)


def _extract_slot(text: str) -> str | None:
    low = text.lower()
    if re.search(r"\b(morning|subah|mrng|am)\b|सुबह|காலை", low):
        return "morning"
    if re.search(r"\b(afternoon|dopahar|noon|pm)\b|दोपहर|மதியம்", low):
        return "afternoon"
    if re.search(r"\b(evening|shaam|sham|eve|night)\b|शाम|மாலை", low):
        return "evening"
    return None


def _extract_day_offset(text: str) -> int | None:
    low = text.lower()
    if re.search(r"\b(day\s+after\s+tomorrow|parso|parson)\b|परसों|நாளை\s*மறுநாள்", low):
        return 2
    if re.search(r"\b(tomorrow|tmrw|tmr|kal)\b|कल|நாளை", low):
        return 1
    if re.search(r"\b(today|aaj)\b|आज|இன்று", low):
        return 0
    if re.search(r"\bin\s*3\s*days?\b|3\s*दिन", low):
        return 3
    return None


def _extract_address_fields(text: str) -> dict[str, str | None]:
    result: dict[str, str | None] = {"line1": None, "landmark": None, "pincode": None}
    cands = extract_pincode_candidates(text)
    if cands:
        result["pincode"] = cands[-1]

    # Landmark extraction
    lm_patterns = [
        r"(?:near|opposite|opp\.?|behind|beside)\s+([^,\n]+?)(?:,\s*(?:pincode|pin|பின்கோட்|பின்கோடு|पिनकोड|\d{5,6})|$)",
        r"([^,\n]+?)\s+(?:ke\s+paas|के\s+पास|அருகில்)",
    ]
    for pat in lm_patterns:
        m = re.search(pat, text, flags=re.IGNORECASE)
        if m:
            lm = m.group(1).strip(" .,-।")
            if lm and len(lm) >= 2:
                result["landmark"] = lm
                break

    # Line1 extraction (rough heuristic before landmark/pincode)
    cleaned = re.sub(
        r"(?:the\s+address\s+is\s+wrong\.?\s*it\s+is|address\s+galat\s+hai\.?|new\s+address\s+is|address\s+is|"
        r"मेरा\s+पता\s+गलत\s+है[।.]?|पता\s+गलत\s+है[।.]?|முகவரி\s+தவறு[।.]?)",
        "",
        text,
        flags=re.IGNORECASE,
    ).strip(" .,-:।")
    parts = [p.strip() for p in re.split(r"[,;\n]", cleaned) if p.strip()]
    line_parts: list[str] = []
    for p in parts:
        if re.search(
            r"(?:near|opp|behind|ke\s+paas|के\s+पास|அருகில்|pincode|pin\s*:?\s*\d{5,6}|पिनकोड|பின்கோட்|பின்கோடு|(?<!\d)\d{5,6}(?!\d))",
            p,
            re.IGNORECASE,
        ):
            break
        line_parts.append(p)
    if line_parts:
        result["line1"] = ", ".join(line_parts).strip(" .,-।")
    return result


def _detect_prepaid_intent(text: str) -> bool:
    return bool(
        re.search(
            r"\b(prepaid|online|upi|pay\s+online|card|link|gpay|phonepe|paytm)\b|"
            r"ऑनलाइन|प्रीपेड|लिंक|भुगतान|ஆன்லைன்|ஆன்லைனில்|முன்பணம்|யுபிஐ",
            text,
            re.IGNORECASE,
        )
    )


def _detect_rto_intent(text: str) -> bool:
    return bool(
        re.search(
            r"\b(return|rto|cancel|never\s+ordered|didn'?t\s+order|not\s+ordered|"
            r"don'?t\s+want|refuse|nahi\s+chahiye|nahi\s+mangaya|cancel\s+kar|wapas|waapis)\b|"
            r"नहीं\s*चाहिए|वापस|रद्द|ऑर्डर\s*नहीं|வேண்டாம்|திருப்பி|ரத்து|ஆர்டர்\s*செய்யவில்லை",
            text,
            re.IGNORECASE,
        )
    )


def _extract_with_rules(text: str, reason_code: str, collected: dict[str, Any]) -> dict[str, Any]:
    """Deterministic fallback intent/slot extractor (works with no LLM key)."""
    intent = "unknown"
    day_offset = _extract_day_offset(text)
    slot = _extract_slot(text)
    addr = _extract_address_fields(text)

    if _detect_prepaid_intent(text):
        intent = "prepaid"
    elif addr["pincode"] or addr["landmark"] or (reason_code == "ADDRESS_ISSUE" and addr["line1"]):
        intent = "address_update"
    elif day_offset is not None or slot is not None:
        intent = "reattempt"
    elif _detect_rto_intent(text):
        intent = "rto"
    elif is_confirmation_yes(text):
        intent = "confirm_yes"

    return {
        "intent": intent,
        "day_offset": day_offset,
        "date": None,
        "slot": slot,
        "line1": addr["line1"],
        "landmark": addr["landmark"],
        "pincode": addr["pincode"],
        "reply": None,
        "input_tokens": 0,
        "output_tokens": 0,
    }


async def _extract_with_groq(
    text: str,
    masked_text: str,
    conv: dict[str, Any],
    history: list[dict[str, Any]],
) -> dict[str, Any]:
    """Call Groq with PII-masked input to extract structured intent & slots."""
    settings = get_settings()
    if not settings.has_groq_key:
        return _extract_with_rules(text, conv["reason_code"], conv["collected"])

    brand_cfg = get_brand_config(conv.get("brand"))
    today_iso = ist_today().date().isoformat()
    valid_dates = valid_reattempt_dates()
    hist_lines = [f"{m['role']}: {m['masked_text']}" for m in history[-6:]]

    system_prompt = (
        "You are Dellivery's multilingual NDR rescue assistant.\n"
        f"Brand: {conv.get('brand') or 'Dellivery'} | Tone: {brand_cfg['tone']}.\n"
        f"Failure reason: {conv['reason_code']}.\n"
        f"Language to reply in: {conv['language']} (en=English, hinglish=Roman Hindi+English, hi=Devanagari Hindi, ta=Tamil script).\n"
        f"Today (IST): {today_iso}. Valid re-attempt dates (no Sundays): {valid_dates}.\n"
        "STRICT RULES:\n"
        "- Never promise refunds, discounts, cashback, or free delivery.\n"
        "- Return ONLY valid JSON with keys:\n"
        '  {"intent": "reattempt"|"address_update"|"prepaid"|"rto"|"confirm_yes"|"off_topic"|"unknown",\n'
        '   "day_offset": 0|1|2|3|null, "date": "YYYY-MM-DD"|null, "slot": "morning"|"afternoon"|"evening"|null,\n'
        '   "line1": string|null, "landmark": string|null, "pincode": string|null, "reply": string|null}\n'
        "- Keep any pincode exactly as the customer typed it (even if 5 digits so our validator rejects it).\n"
    )
    user_prompt = (
        f"History:\n" + "\n".join(hist_lines) + "\n\n"
        f"Latest customer message (PII-masked): {masked_text}\n"
        f"Already collected: {json.dumps(conv.get('collected') or {}, ensure_ascii=False)}"
    )

    try:
        client = AsyncGroq(api_key=settings.groq_api_key)
        resp = await client.chat.completions.create(
            model=settings.groq_model,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            temperature=0.1,
            max_tokens=300,
            response_format={"type": "json_object"},
        )
        raw = resp.choices[0].message.content or "{}"
        data = json.loads(raw)
        usage = resp.usage
        in_tok = int(getattr(usage, "prompt_tokens", 0) or 0)
        out_tok = int(getattr(usage, "completion_tokens", 0) or 0)
        return {
            "intent": data.get("intent", "unknown"),
            "day_offset": data.get("day_offset"),
            "date": data.get("date"),
            "slot": data.get("slot"),
            "line1": data.get("line1"),
            "landmark": data.get("landmark"),
            "pincode": str(data["pincode"]).strip() if data.get("pincode") is not None else None,
            "reply": data.get("reply"),
            "input_tokens": in_tok,
            "output_tokens": out_tok,
        }
    except Exception as exc:
        logger.warning("Groq call failed (%s); falling back to rules", exc)
        return _extract_with_rules(text, conv["reason_code"], conv["collected"])


def _update_conv(conversation_id: str, **fields: Any) -> None:
    if not fields:
        return
    fields["updated_at"] = utc_now_iso()
    cols = ", ".join(f"{k} = ?" for k in fields.keys())
    vals = list(fields.values()) + [conversation_id]
    with get_conn() as conn:
        conn.execute(f"UPDATE conversations SET {cols} WHERE id = ?", vals)


def _add_cost(conversation_id: str, in_tok: int, out_tok: int) -> None:
    settings = get_settings()
    delta = (
        (in_tok / 1000.0) * settings.llm_cost_inr_per_1k_input_tokens
        + (out_tok / 1000.0) * settings.llm_cost_inr_per_1k_output_tokens
    )
    with get_conn() as conn:
        conn.execute(
            """
            UPDATE conversations
            SET llm_input_tokens = llm_input_tokens + ?,
                llm_output_tokens = llm_output_tokens + ?,
                estimated_cost_inr = estimated_cost_inr + ?,
                updated_at = ?
            WHERE id = ?
            """,
            (in_tok, out_tok, delta, utc_now_iso(), conversation_id),
        )


def _known_pii(conv: dict[str, Any]) -> tuple[list[str], list[str]]:
    phones = [conv["customer_phone"]] if conv.get("customer_phone") else []
    addr = conv.get("current_address") or {}
    addrs = [addr["line1"]] if addr.get("line1") else []
    return phones, addrs


async def start_conversation(
    awb: str,
    tms_api_key: str | None = None,
    ndr_record: dict[str, Any] | None = None,
    tms_client: TMSClient | None = None,
) -> dict[str, Any]:
    """Fetch NDR from TMS (if not supplied), create conversation, send opening message."""
    settings = get_settings()
    client = tms_client or TMSClient(api_key=tms_api_key or settings.tms_api_key)

    ndr = ndr_record
    if ndr is None:
        ndr = await client.get_ndr_by_awb(awb)
        if ndr is None:
            # Try shipment endpoint as fallback
            shipment = await client.get_shipment(awb)
            ndr = shipment.get("ndr") or shipment

    reason_code = ndr.get("reason_code") or "CUSTOMER_NOT_REACHABLE"
    customer = ndr.get("customer") or {}
    address = ndr.get("address") or {}
    brand = ndr.get("brand") or "Dellivery"
    city = address.get("city") or ndr.get("city") or ""
    pref_lang = customer.get("preferred_language") or ndr.get("language") or "en"
    lang = pref_lang if pref_lang in ("en", "hinglish", "hi", "ta") else "en"
    cod_amount = ndr.get("cod_amount") or 0

    conv_id = f"conv_{uuid.uuid4().hex[:12]}"
    now = utc_now_iso()
    opted = is_opted_out(awb)

    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO conversations (
                id, awb, ndr_id, brand, reason_code, courier_remark, language, city,
                customer_name, customer_phone, current_address_json, cod_amount,
                payment_mode, attempt_no, status, opted_out, estimated_cost_inr,
                created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                conv_id,
                awb,
                ndr.get("ndr_id"),
                brand,
                reason_code,
                ndr.get("courier_remark"),
                lang,
                city,
                customer.get("name"),
                customer.get("phone"),
                json.dumps(address, ensure_ascii=False),
                cod_amount,
                ndr.get("payment_mode") or "COD",
                int(ndr.get("attempt_no") or 1),
                "opted_out" if opted else "active",
                1 if opted else 0,
                settings.whatsapp_session_cost_inr,
                now,
                now,
            ),
        )

    log_timeline(
        awb,
        "ndr_fetched",
        {"reason_code": reason_code, "brand": brand, "language": lang},
        conversation_id=conv_id,
    )

    if opted:
        return {"conversation_id": conv_id, "messages": []}

    table = T.OPENING_TEMPLATES.get(reason_code, T.OPENING_TEMPLATES["CUSTOMER_NOT_REACHABLE"])
    opening = T.pick(table, lang, brand=brand, awb=awb, cod_amount=cod_amount)
    save_message(conv_id, "assistant", opening, mask_pii(opening), {"type": "opening"})
    log_timeline(awb, "message_sent", {"type": "opening", "language": lang}, conversation_id=conv_id)
    return {"conversation_id": conv_id, "messages": [{"text": opening}]}


async def send_reminder(conversation_id: str) -> dict[str, Any]:
    """Send at most 1 reminder; after that hand over to ops."""
    settings = get_settings()
    conv = get_conversation(conversation_id)
    if not conv:
        raise ValueError("Conversation not found")
    if conv["opted_out"] or conv["status"] in ("resolved", "closed", "opted_out"):
        return {"messages": [], "status": conv["status"]}

    if conv["reminder_count"] >= settings.max_reminders:
        _update_conv(conversation_id, status="handoff", outcome=conv["outcome"] or "no_reply")
        log_timeline(conv["awb"], "handoff_to_ops", {"reason": "no_reply_after_reminder"}, conversation_id=conversation_id)
        return {"messages": [], "status": "handoff"}

    text = T.pick(T.REMINDER_REPLY, conv["language"], brand=conv.get("brand") or "Dellivery", awb=conv["awb"])
    save_message(conversation_id, "assistant", text, mask_pii(text), {"type": "reminder"})
    _update_conv(conversation_id, reminder_count=conv["reminder_count"] + 1)
    log_timeline(conv["awb"], "reminder_sent", {"count": conv["reminder_count"] + 1}, conversation_id=conversation_id)
    return {"messages": [{"text": text}], "status": "active"}


async def _execute_pending_action(
    conv: dict[str, Any],
    action: dict[str, Any],
    client: TMSClient,
) -> tuple[str, dict[str, Any]]:
    awb = conv["awb"]
    conv_id = conv["id"]
    lang = conv["language"]
    kind = action["action"]

    if kind == "reattempt":
        resp = await client.schedule_reattempt(
            awb=awb,
            date=action["date"],
            slot=action["slot"],
            note="Customer confirmed via NDR rescue chat",
            conversation_id=conv_id,
        )
        return T.pick(T.DONE_REATTEMPT, lang, date=action["date"], slot=action["slot"]), resp

    if kind == "address_update":
        resp = await client.update_address(
            awb=awb,
            line1=action["line1"],
            landmark=action.get("landmark") or "",
            city=action.get("city") or conv.get("city") or "",
            pincode=action["pincode"],
            conversation_id=conv_id,
        )
        return T.pick(T.DONE_ADDRESS, lang, pincode=action["pincode"]), resp

    if kind == "prepaid":
        resp = await client.switch_to_prepaid(awb=awb, conversation_id=conv_id)
        return T.pick(T.DONE_PREPAID, lang), resp

    if kind == "rto":
        resp = await client.initiate_rto(awb=awb, reason="Customer confirmed RTO via chat", conversation_id=conv_id)
        return T.pick(T.DONE_RTO, lang), resp

    raise ValueError(f"Unknown action kind: {kind}")


async def process_customer_message(
    conversation_id: str,
    text: str,
    tms_api_key: str | None = None,
    tms_client: TMSClient | None = None,
) -> dict[str, Any]:
    """Process one incoming customer message via the compiled LangGraph workflow."""
    from app.graph import ndr_graph

    conv = get_conversation(conversation_id)
    if not conv:
        raise ValueError("Conversation not found")

    settings = get_settings()
    client = tms_client or TMSClient(api_key=tms_api_key or settings.tms_api_key)

    final_state = await ndr_graph.ainvoke(
        {
            "conversation_id": conversation_id,
            "conv": conv,
            "text": text,
            "tms_client": client,
            "extract_fn": _extract_with_groq,
            "execute_action_fn": _execute_pending_action,
            "add_cost_fn": _add_cost,
        }
    )

    if final_state.get("suppress_reply") or not final_state.get("reply_text"):
        return {"messages": []}
    return {"messages": [{"text": final_state["reply_text"]}]}
