import json
import os
import sqlite3
import threading
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.config import get_settings

_lock = threading.RLock()


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _get_db_path() -> str:
    """Return a writable SQLite path in both local and serverless runtimes.

    Vercel's function filesystem is read-only except for /tmp. Relative SQLite
    URLs (the local-development default) therefore need a serverless fallback.
    An explicit DATABASE_URL always takes precedence.
    """
    configured = get_settings().sqlite_path
    is_vercel = bool(
        os.environ.get("VERCEL")
        or os.environ.get("AWS_LAMBDA_FUNCTION_NAME")
        or os.environ.get("VERCEL_ENV")
    )

    if is_vercel and not Path(configured).is_absolute():
        configured = f"/tmp/{Path(configured).name or 'ndr_rescue.db'}"

    path = Path(configured)
    path.parent.mkdir(parents=True, exist_ok=True)
    return str(path)


@contextmanager
def get_conn():
    with _lock:
        conn = sqlite3.connect(_get_db_path(), check_same_thread=False)
        conn.row_factory = sqlite3.Row
        # WAL requires companion files in the database directory. Vercel's
        # /tmp is writable, but a per-instance SQLite database is ephemeral.
        # Keep WAL for local files; avoid it for serverless /tmp storage.
        if not _get_db_path().startswith("/tmp/"):
            conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA foreign_keys=ON;")
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()


def init_db() -> None:
    with get_conn() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS conversations (
                id TEXT PRIMARY KEY,
                awb TEXT NOT NULL,
                ndr_id TEXT,
                brand TEXT,
                reason_code TEXT NOT NULL,
                courier_remark TEXT,
                language TEXT NOT NULL DEFAULT 'en',
                city TEXT,
                customer_name TEXT,
                customer_phone TEXT,
                current_address_json TEXT,
                cod_amount REAL,
                payment_mode TEXT DEFAULT 'COD',
                attempt_no INTEGER DEFAULT 1,
                status TEXT NOT NULL DEFAULT 'active',
                outcome TEXT,
                pending_action_json TEXT,
                collected_json TEXT,
                reminder_count INTEGER NOT NULL DEFAULT 0,
                human_takeover INTEGER NOT NULL DEFAULT 0,
                opted_out INTEGER NOT NULL DEFAULT 0,
                tms_api_key_hash TEXT,
                tms_write_done INTEGER NOT NULL DEFAULT 0,
                llm_input_tokens INTEGER NOT NULL DEFAULT 0,
                llm_output_tokens INTEGER NOT NULL DEFAULT 0,
                estimated_cost_inr REAL NOT NULL DEFAULT 0.0,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                resolved_at TEXT
            );

            CREATE TABLE IF NOT EXISTS messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                conversation_id TEXT NOT NULL,
                role TEXT NOT NULL,
                text TEXT NOT NULL,
                masked_text TEXT NOT NULL,
                metadata_json TEXT,
                created_at TEXT NOT NULL,
                FOREIGN KEY (conversation_id) REFERENCES conversations(id)
            );

            CREATE TABLE IF NOT EXISTS timeline_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                awb TEXT NOT NULL,
                conversation_id TEXT,
                event_type TEXT NOT NULL,
                detail_json TEXT,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS idempotency_ledger (
                idempotency_key TEXT PRIMARY KEY,
                awb TEXT NOT NULL,
                action TEXT NOT NULL,
                payload_json TEXT NOT NULL,
                response_json TEXT,
                status TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS opt_outs (
                awb TEXT PRIMARY KEY,
                reason TEXT,
                created_at TEXT NOT NULL
            );

            CREATE INDEX IF NOT EXISTS idx_conv_awb ON conversations(awb);
            CREATE INDEX IF NOT EXISTS idx_conv_status ON conversations(status);
            CREATE INDEX IF NOT EXISTS idx_msg_conv ON messages(conversation_id);
            CREATE INDEX IF NOT EXISTS idx_tl_awb ON timeline_events(awb);
            """
        )


def log_timeline(
    awb: str,
    event_type: str,
    detail: dict[str, Any] | None = None,
    conversation_id: str | None = None,
) -> None:
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO timeline_events (awb, conversation_id, event_type, detail_json, created_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (awb, conversation_id, event_type, json.dumps(detail or {}, ensure_ascii=False), utc_now_iso()),
        )


def get_timeline(awb: str) -> list[dict[str, Any]]:
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM timeline_events WHERE awb = ? ORDER BY id ASC",
            (awb,),
        ).fetchall()
    return [
        {
            "id": r["id"],
            "awb": r["awb"],
            "conversation_id": r["conversation_id"],
            "event_type": r["event_type"],
            "detail": json.loads(r["detail_json"] or "{}"),
            "created_at": r["created_at"],
        }
        for r in rows
    ]


def save_message(
    conversation_id: str,
    role: str,
    text: str,
    masked_text: str,
    metadata: dict[str, Any] | None = None,
) -> int:
    with get_conn() as conn:
        cur = conn.execute(
            """
            INSERT INTO messages (conversation_id, role, text, masked_text, metadata_json, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                conversation_id,
                role,
                text,
                masked_text,
                json.dumps(metadata or {}, ensure_ascii=False),
                utc_now_iso(),
            ),
        )
        return int(cur.lastrowid)


def get_messages(conversation_id: str) -> list[dict[str, Any]]:
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM messages WHERE conversation_id = ? ORDER BY id ASC",
            (conversation_id,),
        ).fetchall()
    return [
        {
            "id": r["id"],
            "conversation_id": r["conversation_id"],
            "role": r["role"],
            "text": r["text"],
            "masked_text": r["masked_text"],
            "metadata": json.loads(r["metadata_json"] or "{}"),
            "created_at": r["created_at"],
        }
        for r in rows
    ]


def row_to_conv(row: sqlite3.Row | None) -> dict[str, Any] | None:
    if row is None:
        return None
    return {
        "id": row["id"],
        "awb": row["awb"],
        "ndr_id": row["ndr_id"],
        "brand": row["brand"],
        "reason_code": row["reason_code"],
        "courier_remark": row["courier_remark"],
        "language": row["language"],
        "city": row["city"],
        "customer_name": row["customer_name"],
        "customer_phone": row["customer_phone"],
        "current_address": json.loads(row["current_address_json"] or "{}"),
        "cod_amount": row["cod_amount"],
        "payment_mode": row["payment_mode"],
        "attempt_no": row["attempt_no"],
        "status": row["status"],
        "outcome": row["outcome"],
        "pending_action": json.loads(row["pending_action_json"]) if row["pending_action_json"] else None,
        "collected": json.loads(row["collected_json"] or "{}"),
        "reminder_count": row["reminder_count"],
        "human_takeover": bool(row["human_takeover"]),
        "opted_out": bool(row["opted_out"]),
        "tms_write_done": bool(row["tms_write_done"]),
        "llm_input_tokens": row["llm_input_tokens"],
        "llm_output_tokens": row["llm_output_tokens"],
        "estimated_cost_inr": row["estimated_cost_inr"],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
        "resolved_at": row["resolved_at"],
    }


def get_conversation(conversation_id: str) -> dict[str, Any] | None:
    with get_conn() as conn:
        row = conn.execute(
            "SELECT * FROM conversations WHERE id = ?",
            (conversation_id,),
        ).fetchone()
    return row_to_conv(row)


def list_conversations(
    status: str | None = None,
    reason_code: str | None = None,
    language: str | None = None,
    outcome: str | None = None,
    search: str | None = None,
    limit: int = 100,
) -> list[dict[str, Any]]:
    clauses: list[str] = []
    params: list[Any] = []
    if status:
        clauses.append("status = ?")
        params.append(status)
    if reason_code:
        clauses.append("reason_code = ?")
        params.append(reason_code)
    if language:
        clauses.append("language = ?")
        params.append(language)
    if outcome:
        clauses.append("outcome = ?")
        params.append(outcome)
    if search:
        clauses.append("(awb LIKE ? OR id LIKE ? OR brand LIKE ? OR city LIKE ?)")
        like = f"%{search}%"
        params.extend([like, like, like, like])
    where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    params.append(limit)
    with get_conn() as conn:
        rows = conn.execute(
            f"SELECT * FROM conversations {where} ORDER BY updated_at DESC LIMIT ?",
            params,
        ).fetchall()
    return [row_to_conv(r) for r in rows if r is not None]


def is_opted_out(awb: str) -> bool:
    with get_conn() as conn:
        row = conn.execute("SELECT awb FROM opt_outs WHERE awb = ?", (awb,)).fetchone()
    return row is not None


def mark_opted_out(awb: str, reason: str = "customer_stop") -> None:
    with get_conn() as conn:
        conn.execute(
            "INSERT OR IGNORE INTO opt_outs (awb, reason, created_at) VALUES (?, ?, ?)",
            (awb, reason, utc_now_iso()),
        )


def get_idempotent_record(idempotency_key: str) -> dict[str, Any] | None:
    with get_conn() as conn:
        row = conn.execute(
            "SELECT * FROM idempotency_ledger WHERE idempotency_key = ?",
            (idempotency_key,),
        ).fetchone()
    if not row:
        return None
    return {
        "idempotency_key": row["idempotency_key"],
        "awb": row["awb"],
        "action": row["action"],
        "payload": json.loads(row["payload_json"]),
        "response": json.loads(row["response_json"]) if row["response_json"] else None,
        "status": row["status"],
    }


def upsert_idempotent_record(
    idempotency_key: str,
    awb: str,
    action: str,
    payload: dict[str, Any],
    status: str,
    response: dict[str, Any] | None = None,
) -> None:
    now = utc_now_iso()
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO idempotency_ledger (idempotency_key, awb, action, payload_json, response_json, status, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(idempotency_key) DO UPDATE SET
                status = excluded.status,
                response_json = excluded.response_json,
                updated_at = excluded.updated_at
            """,
            (
                idempotency_key,
                awb,
                action,
                json.dumps(payload, sort_keys=True, ensure_ascii=False),
                json.dumps(response, ensure_ascii=False) if response is not None else None,
                status,
                now,
                now,
            ),
        )


def get_metrics() -> dict[str, Any]:
    with get_conn() as conn:
        rows = conn.execute("SELECT * FROM conversations").fetchall()
    total = len(rows)
    contacted = total
    rescued_outcomes = {"reattempt", "address_update", "prepaid"}
    resolved_rows = [r for r in rows if r["status"] in ("resolved", "closed", "opted_out", "handoff")]
    rescued = sum(1 for r in rows if r["outcome"] in rescued_outcomes)
    rto = sum(1 for r in rows if r["outcome"] == "rto")
    opted_out = sum(1 for r in rows if r["opted_out"])
    handoff = sum(1 for r in rows if r["status"] == "handoff" or r["human_takeover"])
    active = sum(1 for r in rows if r["status"] == "active")

    resolve_seconds: list[float] = []
    total_cost = 0.0
    for r in rows:
        total_cost += float(r["estimated_cost_inr"] or 0.0)
        if r["resolved_at"] and r["created_at"]:
            try:
                t0 = datetime.fromisoformat(r["created_at"])
                t1 = datetime.fromisoformat(r["resolved_at"])
                resolve_seconds.append(max(0.0, (t1 - t0).total_seconds()))
            except ValueError:
                pass

    resolve_seconds.sort()
    median_ttr_sec = 0.0
    if resolve_seconds:
        mid = len(resolve_seconds) // 2
        if len(resolve_seconds) % 2 == 1:
            median_ttr_sec = resolve_seconds[mid]
        else:
            median_ttr_sec = (resolve_seconds[mid - 1] + resolve_seconds[mid]) / 2.0

    rescued_pct = round((rescued / total) * 100.0, 1) if total else 0.0
    cost_per_rescued = round(total_cost / rescued, 2) if rescued else 0.0

    return {
        "total": total,
        "contacted": contacted,
        "active": active,
        "resolved": len(resolved_rows),
        "rescued": rescued,
        "rescued_pct": rescued_pct,
        "rto": rto,
        "opted_out": opted_out,
        "handoff": handoff,
        "median_time_to_resolve_sec": round(median_ttr_sec, 1),
        "total_estimated_cost_inr": round(total_cost, 2),
        "cost_per_rescued_inr": cost_per_rescued,
    }
