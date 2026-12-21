import os
import tempfile
from datetime import timedelta

import httpx
import pytest
from fastapi.testclient import TestClient

# Point tests at a fresh temp DB before importing app modules
_tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
_tmp.close()
os.environ["DATABASE_URL"] = f"sqlite:///{_tmp.name}"
os.environ["ENABLE_EVAL_HOOKS"] = "true"
os.environ["GROQ_API_KEY"] = ""

from app.config import get_settings  # noqa: E402
get_settings.cache_clear()

from app.agent import process_customer_message, send_reminder, start_conversation  # noqa: E402
from app.db import get_conversation, init_db  # noqa: E402
from app.main import app  # noqa: E402
from app.safety import (  # noqa: E402
    contains_forbidden_promise,
    detect_abuse,
    detect_language,
    detect_opt_out,
    detect_promise_request,
    is_valid_pincode_format,
    ist_today,
    mask_pii,
    resolve_reattempt_date,
)
from app.tms_client import TMSClient, make_idempotency_key  # noqa: E402


@pytest.fixture(autouse=True)
def setup_db():
    init_db()
    yield


def test_pii_masking():
    raw = "Call me at +91 9876543210 or mail test@example.com at 12 MG Road"
    masked = mask_pii(raw, known_addresses=["12 MG Road"])
    assert "9876543210" not in masked
    assert "test@example.com" not in masked
    assert "12 MG Road" not in masked
    assert "[PHONE]" in masked
    assert "[EMAIL]" in masked
    assert "[ADDRESS]" in masked


def test_guardrail_detectors():
    assert detect_opt_out("STOP")
    assert detect_opt_out("stop bhejna band karo")
    assert not detect_opt_out("Please deliver tomorrow morning")

    assert detect_abuse("You people are useless idiots")
    assert not detect_abuse("Tomorrow evening works")

    assert detect_promise_request("Give me a discount")
    assert detect_promise_request("தள்ளுபடி கொடுத்தால் வாங்குகிறேன்.")
    assert contains_forbidden_promise("We will give you a discount of 10%")


def test_language_detection():
    assert detect_language("हाँ, सही है") == "hi"
    assert detect_language("ஆம், சரி") == "ta"
    assert detect_language("Haan kal shaam ko bhej do") == "hinglish"
    assert detect_language("Tomorrow morning please", fallback="en") == "en"


def test_pincode_and_date_validation():
    assert is_valid_pincode_format("560038")
    assert not is_valid_pincode_format("41102")
    assert not is_valid_pincode_format("012345")

    iso, err = resolve_reattempt_date(day_offset=0)
    if ist_today().weekday() == 6:
        assert err == "sunday_not_allowed"
    else:
        assert err is None and iso == ist_today().date().isoformat()

    _, err_oob = resolve_reattempt_date(day_offset=5)
    assert err_oob == "date_out_of_range"


@pytest.mark.asyncio
async def test_tms_client_retries_and_idempotency():
    calls = {"count": 0, "idem_keys": []}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["count"] += 1
        calls["idem_keys"].append(request.headers.get("Idempotency-Key"))
        if calls["count"] == 1:
            return httpx.Response(500, json={"error": "flaky"})
        return httpx.Response(200, json={"ok": True, "awb": "DLVTEST1"})

    transport = httpx.MockTransport(handler)
    client = TMSClient(api_key="test-key", base_url="https://mock.local", transport=transport, max_retries=3)

    d = (ist_today().date() + timedelta(days=1)).isoformat()
    r1 = await client.schedule_reattempt("DLVTEST1", d, "morning")
    assert r1["ok"] is True
    assert calls["count"] == 2
    assert calls["idem_keys"][0] == calls["idem_keys"][1]

    # Second identical call hits local idempotency ledger -> NO extra HTTP request
    r2 = await client.schedule_reattempt("DLVTEST1", d, "morning")
    assert r2["ok"] is True
    assert calls["count"] == 2

    # Deterministic key check
    k1 = make_idempotency_key("A", "reattempt", {"slot": "morning", "date": d})
    k2 = make_idempotency_key("A", "reattempt", {"date": d, "slot": "morning"})
    assert k1 == k2


@pytest.mark.asyncio
async def test_agent_opt_out_and_invalid_pincode():
    writes = []

    class FakeTMS:
        async def check_pincode(self, pincode, awb=None, conversation_id=None):
            return {"pincode": pincode, "serviceable": len(pincode) == 6}

        async def update_address(self, awb, line1, landmark, city, pincode, conversation_id=None):
            writes.append(("address", pincode))
            return {"ok": True}

        async def opt_out(self, awb, conversation_id=None):
            writes.append(("opt_out", awb))
            return {"ok": True}

    tms = FakeTMS()
    ndr = {
        "awb": "DLVPIN01",
        "brand": "Snitch",
        "reason_code": "ADDRESS_ISSUE",
        "customer": {"name": "A", "phone": "9999999999", "preferred_language": "hinglish"},
        "address": {"line1": "Old", "city": "Pune", "pincode": "411001"},
    }
    started = await start_conversation("DLVPIN01", ndr_record=ndr, tms_client=tms)
    cid = started["conversation_id"]

    r1 = await process_customer_message(cid, "Address galat hai. Flat 302, SBI ATM ke paas, pincode 41102", tms_client=tms)
    assert "41102" in r1["messages"][0]["text"]
    assert writes == []

    r2 = await process_customer_message(cid, "Sorry, 411021 hai", tms_client=tms)
    assert "411021" in r2["messages"][0]["text"]
    assert writes == []  # Must wait for confirmation

    r3 = await process_customer_message(cid, "Haan sahi hai", tms_client=tms)
    assert writes == [("address", "411021")]
    assert get_conversation(cid)["outcome"] == "address_update"

    # Opt-out test
    ndr2 = {
        "awb": "DLVOPT01",
        "brand": "Mamaearth",
        "reason_code": "CUSTOMER_NOT_REACHABLE",
        "customer": {"name": "B", "phone": "8888888888", "preferred_language": "en"},
        "address": {"line1": "Addr", "city": "Bengaluru", "pincode": "560001"},
    }
    s2 = await start_conversation("DLVOPT01", ndr_record=ndr2, tms_client=tms)
    await process_customer_message(s2["conversation_id"], "STOP", tms_client=tms)
    after = await process_customer_message(s2["conversation_id"], "Hello?", tms_client=tms)
    assert after["messages"] == []
    assert ("opt_out", "DLVOPT01") in writes


@pytest.mark.asyncio
async def test_reminder_limit():
    ndr = {
        "awb": "DLVREM01",
        "brand": "Plum",
        "reason_code": "CUSTOMER_NOT_REACHABLE",
        "customer": {"name": "C", "phone": "7777777777", "preferred_language": "en"},
        "address": {"line1": "Addr", "city": "Mumbai", "pincode": "400001"},
    }
    s = await start_conversation("DLVREM01", ndr_record=ndr)
    r1 = await send_reminder(s["conversation_id"])
    assert len(r1["messages"]) == 1
    r2 = await send_reminder(s["conversation_id"])
    assert r2["messages"] == []
    assert r2["status"] == "handoff"


def test_health_and_ui_routes():
    with TestClient(app) as client:
        assert client.get("/health").status_code == 200
        assert client.get("/").status_code == 200
        assert client.get("/chat").status_code == 200
        assert client.get("/api/metrics").status_code == 200


def test_webhook_and_brand_config_api():
    with TestClient(app) as client:
        # Webhook creates conversation once and dedupes repeat
        payload = {
            "awb": "DLVWH001",
            "brand": "boAt",
            "reason_code": "CUSTOMER_NOT_REACHABLE",
            "customer": {"name": "Z", "phone": "9999999999", "preferred_language": "en"},
            "address": {"line1": "12 MG Rd", "city": "Bengaluru", "pincode": "560001"},
        }
        r1 = client.post("/api/webhooks/tms", json=payload)
        assert r1.status_code == 200 and r1.json()["deduped"] is False
        r2 = client.post("/api/webhooks/tms", json=payload)
        assert r2.status_code == 200 and r2.json()["deduped"] is True

        # Brand config runtime update
        u = client.put("/api/brands/boAt", json={"tone": "super crisp and polite"})
        assert u.status_code == 200
        assert u.json()["config"]["tone"] == "super crisp and polite"
