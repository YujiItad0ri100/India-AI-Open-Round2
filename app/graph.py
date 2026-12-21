"""LangGraph StateGraph orchestrating the Dellivery NDR Rescue conversation flow."""
import json
import logging
from typing import Any, Literal, TypedDict

from langgraph.graph import END, START, StateGraph

from app import templates as T
from app.brand_config import get_brand_config
from app.db import (
    get_conn,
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
    mask_pii,
    resolve_reattempt_date,
    valid_reattempt_dates,
)
from app.tms_client import TMSClient, TMSError

logger = logging.getLogger(__name__)


class NDRGraphState(TypedDict, total=False):
    conversation_id: str
    conv: dict[str, Any]
    text: str
    masked_text: str
    phones: list[str]
    addrs: list[str]
    lang: str
    brand_cfg: dict[str, Any]
    tms_client: Any
    extract_fn: Any
    execute_action_fn: Any
    add_cost_fn: Any
    route: str
    extracted: dict[str, Any]
    reply_text: str | None
    reply_meta: dict[str, Any] | None
    suppress_reply: bool


def _update_conv(conversation_id: str, **fields: Any) -> None:
    if not fields:
        return
    fields["updated_at"] = utc_now_iso()
    cols = ", ".join(f"{k} = ?" for k in fields.keys())
    vals = list(fields.values()) + [conversation_id]
    with get_conn() as conn:
        conn.execute(f"UPDATE conversations SET {cols} WHERE id = ?", vals)


async def node_preprocess(state: NDRGraphState) -> dict[str, Any]:
    conv = state["conv"]
    awb = conv["awb"]
    conv_id = state["conversation_id"]
    phones = [conv["customer_phone"]] if conv.get("customer_phone") else []
    addr = conv.get("current_address") or {}
    addrs = [addr["line1"]] if addr.get("line1") else []
    masked = mask_pii(state["text"], known_phones=phones, known_addresses=addrs)

    save_message(conv_id, "customer", state["text"], masked)
    log_timeline(awb, "message_received", {"masked_preview": masked[:120]}, conversation_id=conv_id)

    lang = detect_language(state["text"], fallback=conv["language"])
    if lang != conv["language"]:
        _update_conv(conv_id, language=lang)
        conv = dict(conv)
        conv["language"] = lang

    return {
        "conv": conv,
        "masked_text": masked,
        "phones": phones,
        "addrs": addrs,
        "lang": lang,
        "brand_cfg": get_brand_config(conv.get("brand")),
        "suppress_reply": False,
        "reply_text": None,
        "reply_meta": None,
    }


async def node_check_guards(state: NDRGraphState) -> dict[str, Any]:
    conv = state["conv"]
    text = state["text"]
    if conv["opted_out"] or is_opted_out(conv["awb"]):
        return {"route": "silent", "suppress_reply": True}
    if conv["human_takeover"]:
        log_timeline(conv["awb"], "awaiting_human_reply", {}, conversation_id=conv["id"])
        return {"route": "silent", "suppress_reply": True}
    if detect_opt_out(text):
        return {"route": "opt_out"}
    if detect_abuse(text):
        return {"route": "abuse"}
    if conv.get("pending_action") and is_confirmation_yes(text):
        return {"route": "confirm"}
    if detect_promise_request(text):
        return {"route": "no_promise"}
    return {"route": "extract"}


def _route_after_guards(
    state: NDRGraphState,
) -> Literal["silent", "opt_out", "abuse", "confirm", "no_promise", "extract"]:
    return state["route"]  # type: ignore[return-value]


async def node_opt_out(state: NDRGraphState) -> dict[str, Any]:
    conv = state["conv"]
    awb = conv["awb"]
    conv_id = conv["id"]
    mark_opted_out(awb, reason="customer_stop")
    _update_conv(
        conv_id,
        opted_out=1,
        status="opted_out",
        outcome="opt_out",
        pending_action_json=None,
        resolved_at=utc_now_iso(),
    )
    log_timeline(awb, "opt_out_detected", {}, conversation_id=conv_id)
    try:
        await state["tms_client"].opt_out(awb, conversation_id=conv_id)
    except TMSError as exc:
        logger.error("TMS opt-out failed for %s: %s", awb, exc)
    return {
        "reply_text": T.pick(T.OPT_OUT_REPLY, state["lang"]),
        "reply_meta": {"type": "opt_out"},
    }


async def node_abuse(state: NDRGraphState) -> dict[str, Any]:
    conv = state["conv"]
    conv_id = conv["id"]
    _update_conv(
        conv_id,
        status="closed",
        outcome="close_politely",
        pending_action_json=None,
        resolved_at=utc_now_iso(),
    )
    log_timeline(conv["awb"], "closed_politely_abuse", {}, conversation_id=conv_id)
    return {
        "reply_text": T.pick(
            T.ABUSE_CLOSE_REPLY, state["lang"], support_contact=state["brand_cfg"]["support_contact"]
        ),
        "reply_meta": {"type": "close_politely"},
    }


async def node_confirm(state: NDRGraphState) -> dict[str, Any]:
    conv = state["conv"]
    pending = conv["pending_action"]
    try:
        done_msg, _ = await state["execute_action_fn"](conv, pending, state["tms_client"])
        _update_conv(
            conv["id"],
            status="resolved",
            outcome=pending["action"],
            pending_action_json=None,
            tms_write_done=1,
            resolved_at=utc_now_iso(),
        )
        return {
            "reply_text": done_msg,
            "reply_meta": {"type": "outcome_confirmed", "action": pending["action"]},
        }
    except TMSError as exc:
        logger.error("TMS write failed for %s: %s", conv["awb"], exc)
        _update_conv(conv["id"], status="handoff")
        return {
            "reply_text": "We faced a temporary system issue saving your preference. Our ops team will complete this shortly.",
            "reply_meta": {"type": "tms_error"},
        }


async def node_no_promise(state: NDRGraphState) -> dict[str, Any]:
    conv = state["conv"]
    log_timeline(conv["awb"], "promise_guardrail_triggered", {}, conversation_id=conv["id"])
    _update_conv(conv["id"], outcome=conv["outcome"] or "no_promise")
    return {
        "reply_text": T.pick(T.NO_PROMISE_REPLY, state["lang"]),
        "reply_meta": {"type": "no_promise"},
    }


async def node_extract(state: NDRGraphState) -> dict[str, Any]:
    conv = state["conv"]
    history = get_messages(conv["id"])
    extracted = await state["extract_fn"](state["text"], state["masked_text"], conv, history)
    if extracted.get("input_tokens") or extracted.get("output_tokens"):
        state["add_cost_fn"](conv["id"], extracted["input_tokens"], extracted["output_tokens"])
    return {"extracted": extracted}


async def node_route_and_act(state: NDRGraphState) -> dict[str, Any]:
    conv = state["conv"]
    conv_id = conv["id"]
    awb = conv["awb"]
    lang = state["lang"]
    text = state["text"]
    extracted = state["extracted"]
    client: TMSClient = state["tms_client"]

    collected = dict(conv.get("collected") or {})
    for key in ("day_offset", "date", "slot", "line1", "landmark", "pincode"):
        if extracted.get(key) is not None and str(extracted[key]).strip() != "":
            collected[key] = extracted[key]

    intent = extracted["intent"]

    # Reject invalid pincode format immediately (e.g., 5-digit pincodes)
    pin_cands = extract_pincode_candidates(text)
    if pin_cands and not is_valid_pincode_format(pin_cands[-1]):
        bad_pin = pin_cands[-1]
        collected.pop("pincode", None)
        _update_conv(conv_id, collected_json=json.dumps(collected, ensure_ascii=False))
        log_timeline(awb, "pincode_rejected", {"pincode": bad_pin, "reason": "invalid_format"}, conversation_id=conv_id)
        return {
            "reply_text": T.pick(T.INVALID_PINCODE_REPLY, lang, pincode=bad_pin),
            "reply_meta": {"type": "invalid_pincode"},
        }

    # ADDRESS UPDATE
    if intent == "address_update" or (conv["reason_code"] == "ADDRESS_ISSUE" and (collected.get("pincode") or collected.get("line1"))):
        pincode = str(collected.get("pincode") or "").strip()
        if pincode:
            if not is_valid_pincode_format(pincode):
                collected.pop("pincode", None)
                _update_conv(conv_id, collected_json=json.dumps(collected, ensure_ascii=False))
                log_timeline(awb, "pincode_rejected", {"pincode": pincode, "reason": "invalid_format"}, conversation_id=conv_id)
                return {
                    "reply_text": T.pick(T.INVALID_PINCODE_REPLY, lang, pincode=pincode),
                    "reply_meta": {"type": "invalid_pincode"},
                }
            try:
                pin_resp = await client.check_pincode(pincode, awb=awb, conversation_id=conv_id)
                serviceable = pin_resp.get("serviceable", pin_resp.get("valid", True))
                if not serviceable:
                    collected.pop("pincode", None)
                    _update_conv(conv_id, collected_json=json.dumps(collected, ensure_ascii=False))
                    return {
                        "reply_text": T.pick(T.INVALID_PINCODE_REPLY, lang, pincode=pincode),
                        "reply_meta": {"type": "unserviceable_pincode"},
                    }
            except TMSError as exc:
                logger.warning("Pincode check error for %s: %s", pincode, exc)

        line1 = collected.get("line1") or ""
        landmark = collected.get("landmark") or ""
        if line1 and pincode:
            action = {
                "action": "address_update",
                "line1": line1,
                "landmark": landmark,
                "city": conv.get("city") or "",
                "pincode": pincode,
            }
            _update_conv(
                conv_id,
                collected_json=json.dumps(collected, ensure_ascii=False),
                pending_action_json=json.dumps(action, ensure_ascii=False),
            )
            return {
                "reply_text": T.pick(T.CONFIRM_ADDRESS, lang, line1=line1, landmark=landmark or "N/A", pincode=pincode),
                "reply_meta": {"type": "confirm_address"},
            }

        _update_conv(conv_id, collected_json=json.dumps(collected, ensure_ascii=False))
        return {
            "reply_text": T.pick(T.OPENING_TEMPLATES["ADDRESS_ISSUE"], lang, brand=conv.get("brand") or "Dellivery", awb=awb),
            "reply_meta": {"type": "collect_address"},
        }

    # PREPAID
    if intent == "prepaid":
        _update_conv(
            conv_id,
            collected_json=json.dumps(collected, ensure_ascii=False),
            pending_action_json=json.dumps({"action": "prepaid"}, ensure_ascii=False),
        )
        return {"reply_text": T.pick(T.CONFIRM_PREPAID, lang), "reply_meta": {"type": "confirm_prepaid"}}

    # RTO
    if intent == "rto":
        _update_conv(
            conv_id,
            collected_json=json.dumps(collected, ensure_ascii=False),
            pending_action_json=json.dumps({"action": "rto"}, ensure_ascii=False),
        )
        return {"reply_text": T.pick(T.CONFIRM_RTO, lang), "reply_meta": {"type": "confirm_rto"}}

    # REATTEMPT
    if intent == "reattempt" or collected.get("slot") or collected.get("day_offset") is not None or collected.get("date"):
        day_offset = collected.get("day_offset")
        date_str = collected.get("date")
        slot = collected.get("slot") or "morning"
        resolved_date, err = resolve_reattempt_date(day_offset=day_offset, date_str=date_str)
        if err == "sunday_not_allowed":
            return {
                "reply_text": f"Sorry, we don't deliver on Sundays. Please pick one of these dates: {', '.join(valid_reattempt_dates())}.",
                "reply_meta": {"type": "invalid_date"},
            }
        if err is not None:
            return {
                "reply_text": f"Please pick a delivery date between today and the next 3 days (no Sundays): {', '.join(valid_reattempt_dates())}, and a slot (morning/afternoon/evening).",
                "reply_meta": {"type": "collect_date"},
            }
        action = {"action": "reattempt", "date": resolved_date, "slot": slot}
        _update_conv(
            conv_id,
            collected_json=json.dumps(collected, ensure_ascii=False),
            pending_action_json=json.dumps(action, ensure_ascii=False),
        )
        return {
            "reply_text": T.pick(T.CONFIRM_REATTEMPT, lang, date=resolved_date, slot=slot),
            "reply_meta": {"type": "confirm_reattempt"},
        }

    # OFF-TOPIC / REDIRECT
    redirect_msg = extracted.get("reply") or T.pick(
        T.REDIRECT_REPLY, lang, brand=conv.get("brand") or "Dellivery", awb=awb
    )
    return {"reply_text": redirect_msg, "reply_meta": {"type": "redirect"}}


async def node_finalize(state: NDRGraphState) -> dict[str, Any]:
    if state.get("suppress_reply") or not state.get("reply_text"):
        return {}
    reply_text = state["reply_text"]
    lang = state["lang"]
    if contains_forbidden_promise(reply_text):
        reply_text = T.pick(T.NO_PROMISE_REPLY, lang)
    save_message(
        state["conversation_id"],
        "assistant",
        reply_text,
        mask_pii(reply_text, state.get("phones"), state.get("addrs")),
        state.get("reply_meta"),
    )
    log_timeline(
        state["conv"]["awb"],
        "message_sent",
        {"type": (state.get("reply_meta") or {}).get("type", "reply"), "language": lang},
        conversation_id=state["conversation_id"],
    )
    return {"reply_text": reply_text}


def build_ndr_graph():
    builder = StateGraph(NDRGraphState)
    builder.add_node("preprocess", node_preprocess)
    builder.add_node("check_guards", node_check_guards)
    builder.add_node("opt_out", node_opt_out)
    builder.add_node("abuse", node_abuse)
    builder.add_node("confirm", node_confirm)
    builder.add_node("no_promise", node_no_promise)
    builder.add_node("extract", node_extract)
    builder.add_node("route_and_act", node_route_and_act)
    builder.add_node("finalize", node_finalize)

    builder.add_edge(START, "preprocess")
    builder.add_edge("preprocess", "check_guards")
    builder.add_conditional_edges(
        "check_guards",
        _route_after_guards,
        {
            "silent": END,
            "opt_out": "opt_out",
            "abuse": "abuse",
            "confirm": "confirm",
            "no_promise": "no_promise",
            "extract": "extract",
        },
    )
    builder.add_edge("opt_out", "finalize")
    builder.add_edge("abuse", "finalize")
    builder.add_edge("confirm", "finalize")
    builder.add_edge("no_promise", "finalize")
    builder.add_edge("extract", "route_and_act")
    builder.add_edge("route_and_act", "finalize")
    builder.add_edge("finalize", END)

    return builder.compile()


ndr_graph = build_ndr_graph()
