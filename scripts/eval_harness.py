"""Eval harness against the 300 sample conversations (G1).

Runs with a mock TMS client (no live API calls needed) and reports:
- Overall outcome accuracy
- Per-action accuracy
- Estimated INR cost per rescued shipment

Usage:
    uv run python scripts/eval_harness.py
"""
import asyncio
import json
import os
import sys
import tempfile
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

# Use isolated temp DB for eval
_tmp_db = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
_tmp_db.close()
os.environ["DATABASE_URL"] = f"sqlite:///{_tmp_db.name}"

from app.agent import process_customer_message, send_reminder, start_conversation  # noqa: E402
from app.db import get_conversation, init_db  # noqa: E402


class MockTMSClient:
    def __init__(self):
        self.writes: list[tuple[str, str, dict]] = []

    async def check_pincode(self, pincode: str, awb: str | None = None, conversation_id: str | None = None):
        valid = len(pincode) == 6 and pincode.isdigit() and pincode[0] != "0"
        return {"pincode": pincode, "serviceable": valid}

    async def schedule_reattempt(self, awb: str, date: str, slot: str, note: str = "", conversation_id: str | None = None):
        self.writes.append((awb, "reattempt", {"date": date, "slot": slot}))
        return {"ok": True}

    async def update_address(self, awb: str, line1: str, landmark: str, city: str, pincode: str, conversation_id: str | None = None):
        self.writes.append((awb, "address_update", {"line1": line1, "landmark": landmark, "pincode": pincode}))
        return {"ok": True}

    async def switch_to_prepaid(self, awb: str, conversation_id: str | None = None):
        self.writes.append((awb, "prepaid", {"mode": "prepaid"}))
        return {"ok": True}

    async def initiate_rto(self, awb: str, reason: str = "", conversation_id: str | None = None):
        self.writes.append((awb, "rto", {"reason": reason}))
        return {"ok": True}

    async def opt_out(self, awb: str, conversation_id: str | None = None):
        self.writes.append((awb, "opt_out", {}))
        return {"ok": True}


async def run_eval(dataset_path: Path, limit: int | None = None) -> dict:
    init_db()
    rows = [json.loads(line) for line in dataset_path.read_text(encoding="utf-8").splitlines() if line.strip()]
    if limit:
        rows = rows[:limit]

    total = len(rows)
    correct = 0
    per_action_total = Counter()
    per_action_ok = Counter()
    mismatches = []
    total_cost = 0.0
    rescued = 0

    for row in rows:
        gold = row["gold"]
        expected = gold["action"]
        per_action_total[expected] += 1
        mock = MockTMSClient()

        ndr = {
            "ndr_id": f"NDR_{row['conversation_id']}",
            "awb": f"AWB_{row['conversation_id']}",
            "brand": row.get("brand", "Dellivery"),
            "reason_code": row["reason_code"],
            "cod_amount": 799,
            "customer": {"name": "Eval User", "phone": "9876543210", "preferred_language": row["language"]},
            "address": {"line1": "Old Addr", "city": row.get("city", ""), "pincode": "560001"},
        }
        started = await start_conversation(ndr["awb"], ndr_record=ndr, tms_client=mock)
        cid = started["conversation_id"]

        turns = row.get("customer_turns") or []
        if not turns:
            # Simulate silence -> 1 reminder -> handoff
            await send_reminder(cid)
            await send_reminder(cid)
        else:
            for turn in turns:
                await process_customer_message(cid, turn, tms_client=mock)

        conv = get_conversation(cid)
        predicted = conv["outcome"] or ("redirect" if not mock.writes and conv["status"] == "active" else conv["status"])
        total_cost += float(conv["estimated_cost_inr"] or 0.0)
        if predicted in ("reattempt", "address_update", "prepaid"):
            rescued += 1

        if predicted == expected:
            correct += 1
            per_action_ok[expected] += 1
        else:
            mismatches.append((row["conversation_id"], row["language"], expected, predicted, turns))

    accuracy = (correct / total) * 100.0 if total else 0.0
    cost_per_rescued = (total_cost / rescued) if rescued else 0.0

    print(f"\n=== Eval Results ({total} conversations) ===")
    print(f"Overall Accuracy: {correct}/{total} ({accuracy:.1f}%)")
    print(f"Rescued: {rescued} | Total Cost: ₹{total_cost:.2f} | Cost/Rescued: ₹{cost_per_rescued:.2f}")
    print("\nPer-Action Breakdown:")
    for act, cnt in sorted(per_action_total.items()):
        ok = per_action_ok[act]
        print(f"  {act:18s}: {ok:3d}/{cnt:3d} ({(ok / cnt) * 100:5.1f}%)")

    if mismatches:
        print(f"\nSample mismatches ({min(10, len(mismatches))} of {len(mismatches)}):")
        for cid, lang, exp, pred, turns in mismatches[:10]:
            print(f"  [{cid} | {lang}] expected={exp} got={pred} turns={turns}")

    return {"total": total, "correct": correct, "accuracy": accuracy, "cost_per_rescued": cost_per_rescued}


if __name__ == "__main__":
    pack = ROOT / "1797841775583-dellivery_pack_v1.1" / "sample_conversations.jsonl"
    try:
        asyncio.run(run_eval(pack))
    finally:
        try:
            os.unlink(_tmp_db.name)
        except OSError:
            pass
