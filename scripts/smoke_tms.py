"""Live smoke test against the hosted Dellivery TMS sandbox.

Usage:
    uv run python scripts/smoke_tms.py
"""
import asyncio
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.agent import process_customer_message, start_conversation  # noqa: E402
from app.db import init_db  # noqa: E402
from app.tms_client import TMSClient  # noqa: E402


async def main() -> None:
    init_db()
    anon = TMSClient(api_key="")
    tenant = await anon.create_tenant("dellivery-ndr-smoke")
    api_key = tenant.get("api_key") or tenant.get("key") or tenant.get("token")
    if not api_key:
        print("Tenant response:", tenant)
        return
    print("Created sandbox tenant key (masked):", api_key[:6] + "...")

    tms = TMSClient(api_key=api_key)
    page = await tms.list_ndrs(status="open", page=1, per_page=5)
    items = page.get("items") or page.get("data") or page.get("ndrs") or []
    print(f"Fetched {len(items)} open NDRs")

    pin = await tms.check_pincode("560038")
    print("Pincode 560038:", pin)

    if items:
        awb = items[0]["awb"]
        started = await start_conversation(awb=awb, tms_api_key=api_key, tms_client=tms)
        print("Started conv:", started["conversation_id"], "->", started["messages"][0]["text"])
        reply = await process_customer_message(
            started["conversation_id"], "Please deliver tomorrow evening", tms_client=tms
        )
        print("Turn 1:", reply["messages"][0]["text"])
        confirm = await process_customer_message(
            started["conversation_id"], "Yes, correct", tms_client=tms
        )
        print("Turn 2:", confirm["messages"][0]["text"])


if __name__ == "__main__":
    asyncio.run(main())
