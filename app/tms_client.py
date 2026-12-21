import asyncio
import hashlib
import json
import logging
import random
import time
from collections import deque
from typing import Any

import httpx

from app.config import get_settings
from app.db import get_idempotent_record, log_timeline, upsert_idempotent_record

logger = logging.getLogger(__name__)


class TMSError(Exception):
    def __init__(self, message: str, status_code: int | None = None, body: Any = None):
        super().__init__(message)
        self.status_code = status_code
        self.body = body


class _SlidingWindowLimiter:
    """Async per-key rate limiter enforcing <= max_per_min requests per 60s."""

    def __init__(self, max_per_min: int = 30):
        self.max_per_min = max_per_min
        self._windows: dict[str, deque[float]] = {}
        self._locks: dict[str, asyncio.Lock] = {}

    async def acquire(self, key: str) -> None:
        lock = self._locks.setdefault(key, asyncio.Lock())
        async with lock:
            now = time.monotonic()
            dq = self._windows.setdefault(key, deque())
            while dq and now - dq[0] >= 60.0:
                dq.popleft()
            if len(dq) >= self.max_per_min:
                sleep_for = max(0.05, 60.0 - (now - dq[0]) + 0.05)
                logger.info("TMS rate limit hit; sleeping %.2fs", sleep_for)
                await asyncio.sleep(sleep_for)
                now = time.monotonic()
                while dq and now - dq[0] >= 60.0:
                    dq.popleft()
            dq.append(time.monotonic())


_limiter = _SlidingWindowLimiter(max_per_min=get_settings().rate_limit_per_min)


def make_idempotency_key(awb: str, action: str, payload: dict[str, Any]) -> str:
    canonical = json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    digest = hashlib.sha256(f"{awb}:{action}:{canonical}".encode("utf-8")).hexdigest()[:24]
    return f"ndr-{awb}-{action}-{digest}"


class TMSClient:
    def __init__(
        self,
        api_key: str | None = None,
        base_url: str | None = None,
        max_retries: int = 5,
        timeout_sec: float = 15.0,
        transport: httpx.AsyncBaseTransport | None = None,
    ):
        settings = get_settings()
        self.api_key = (api_key or settings.tms_api_key or "").strip()
        self.base_url = (base_url or settings.tms_base_url).rstrip("/")
        self.max_retries = max_retries
        self.timeout_sec = timeout_sec
        self._transport = transport

    def _headers(self, idempotency_key: str | None = None) -> dict[str, str]:
        headers = {"Content-Type": "application/json", "Accept": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        if idempotency_key:
            headers["Idempotency-Key"] = idempotency_key
        return headers

    def _limiter_key(self) -> str:
        return hashlib.sha256(self.api_key.encode("utf-8")).hexdigest()[:12] if self.api_key else "anon"

    async def _request(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        json_body: dict[str, Any] | None = None,
        idempotency_key: str | None = None,
        awb_for_log: str | None = None,
        conversation_id: str | None = None,
    ) -> Any:
        url = f"{self.base_url}{path}"
        last_exc: Exception | None = None

        async with httpx.AsyncClient(timeout=self.timeout_sec, transport=self._transport) as client:
            for attempt in range(1, self.max_retries + 1):
                await _limiter.acquire(self._limiter_key())
                try:
                    resp = await client.request(
                        method,
                        url,
                        params=params,
                        json=json_body,
                        headers=self._headers(idempotency_key=idempotency_key),
                    )
                except (httpx.TimeoutException, httpx.TransportError) as exc:
                    last_exc = exc
                    backoff = min(8.0, (0.4 * (2 ** (attempt - 1))) + random.uniform(0, 0.25))
                    logger.warning(
                        "TMS %s %s network error (attempt %d/%d): %s; retrying in %.2fs",
                        method,
                        path,
                        attempt,
                        self.max_retries,
                        type(exc).__name__,
                        backoff,
                    )
                    if awb_for_log:
                        log_timeline(
                            awb_for_log,
                            "tms_retry",
                            {"method": method, "path": path, "attempt": attempt, "reason": type(exc).__name__},
                            conversation_id=conversation_id,
                        )
                    if attempt == self.max_retries:
                        break
                    await asyncio.sleep(backoff)
                    continue

                if resp.status_code == 429:
                    retry_after_raw = resp.headers.get("Retry-After", "2")
                    try:
                        wait = float(retry_after_raw)
                    except ValueError:
                        wait = 2.0
                    wait = min(30.0, max(0.5, wait))
                    logger.warning("TMS 429 on %s %s; waiting %.2fs", method, path, wait)
                    if attempt == self.max_retries:
                        raise TMSError(f"TMS rate limited after {attempt} attempts", 429, resp.text)
                    await asyncio.sleep(wait)
                    continue

                if resp.status_code >= 500:
                    backoff = min(8.0, (0.4 * (2 ** (attempt - 1))) + random.uniform(0, 0.25))
                    logger.warning(
                        "TMS %s %s returned %d (attempt %d/%d); retrying in %.2fs",
                        method,
                        path,
                        resp.status_code,
                        attempt,
                        self.max_retries,
                        backoff,
                    )
                    if awb_for_log:
                        log_timeline(
                            awb_for_log,
                            "tms_retry",
                            {"method": method, "path": path, "attempt": attempt, "status_code": resp.status_code},
                            conversation_id=conversation_id,
                        )
                    last_exc = TMSError(f"TMS {resp.status_code}", resp.status_code, resp.text)
                    if attempt == self.max_retries:
                        break
                    await asyncio.sleep(backoff)
                    continue

                if resp.status_code >= 400:
                    body: Any
                    try:
                        body = resp.json()
                    except Exception:
                        body = resp.text
                    raise TMSError(f"TMS {method} {path} failed: {resp.status_code}", resp.status_code, body)

                if not resp.content:
                    return {}
                try:
                    return resp.json()
                except Exception:
                    return {"raw": resp.text}

        raise TMSError(f"TMS {method} {path} failed after {self.max_retries} attempts: {last_exc}")

    async def _idempotent_write(
        self,
        awb: str,
        action: str,
        path: str,
        payload: dict[str, Any],
        conversation_id: str | None = None,
    ) -> dict[str, Any]:
        idem_key = make_idempotency_key(awb, action, payload)
        existing = get_idempotent_record(idem_key)
        if existing and existing["status"] == "succeeded":
            logger.info("Idempotency ledger hit for %s (%s); skipping duplicate write", awb, action)
            log_timeline(
                awb,
                "tms_write_deduped",
                {"action": action, "idempotency_key": idem_key},
                conversation_id=conversation_id,
            )
            return existing["response"] or {"deduped": True}

        upsert_idempotent_record(idem_key, awb, action, payload, status="pending")
        log_timeline(
            awb,
            "tms_write_attempt",
            {"action": action, "path": path, "idempotency_key": idem_key},
            conversation_id=conversation_id,
        )
        try:
            resp = await self._request(
                "POST",
                path,
                json_body=payload,
                idempotency_key=idem_key,
                awb_for_log=awb,
                conversation_id=conversation_id,
            )
            upsert_idempotent_record(idem_key, awb, action, payload, status="succeeded", response=resp)
            log_timeline(
                awb,
                "tms_write_succeeded",
                {"action": action, "idempotency_key": idem_key},
                conversation_id=conversation_id,
            )
            return resp
        except Exception as exc:
            upsert_idempotent_record(
                idem_key,
                awb,
                action,
                payload,
                status="failed",
                response={"error": str(exc)},
            )
            log_timeline(
                awb,
                "tms_write_failed",
                {"action": action, "idempotency_key": idem_key, "error": str(exc)},
                conversation_id=conversation_id,
            )
            raise

    # --- Sandbox & Read Endpoints ---
    async def create_tenant(self, name: str) -> dict[str, Any]:
        return await self._request("POST", "/v1/sandbox/tenants", json_body={"name": name})

    async def create_sandbox_ndr(
        self,
        reason_code: str,
        language: str = "en",
        customer_name: str = "Test Customer",
    ) -> dict[str, Any]:
        return await self._request(
            "POST",
            "/v1/sandbox/ndr",
            json_body={"reason_code": reason_code, "language": language, "customer_name": customer_name},
        )

    async def list_ndrs(
        self,
        status: str | None = "open",
        page: int = 1,
        per_page: int = 50,
        awb: str | None = None,
    ) -> dict[str, Any]:
        params: dict[str, Any] = {"page": page, "per_page": per_page}
        if awb:
            params["awb"] = awb
        elif status:
            params["status"] = status
        return await self._request("GET", "/v1/ndr", params=params, awb_for_log=awb)

    async def fetch_all_ndrs(self, status: str = "open", max_pages: int = 50) -> list[dict[str, Any]]:
        results: list[dict[str, Any]] = []
        page = 1
        while page <= max_pages:
            data = await self.list_ndrs(status=status, page=page, per_page=50)
            items = data.get("items") or data.get("data") or data.get("ndrs") or []
            if isinstance(items, list):
                results.extend(items)
            next_page = data.get("next_page")
            if not next_page:
                break
            page = int(next_page) if isinstance(next_page, (int, str)) and str(next_page).isdigit() else page + 1
        return results

    async def get_ndr_by_awb(self, awb: str) -> dict[str, Any] | None:
        data = await self.list_ndrs(status=None, awb=awb)
        items = data.get("items") or data.get("data") or data.get("ndrs") or []
        if isinstance(items, list) and items:
            return items[0]
        if isinstance(data, dict) and data.get("awb") == awb:
            return data
        return None

    async def get_shipment(self, awb: str) -> dict[str, Any]:
        return await self._request("GET", f"/v1/shipments/{awb}", awb_for_log=awb)

    async def check_pincode(self, pincode: str, awb: str | None = None, conversation_id: str | None = None) -> dict[str, Any]:
        resp = await self._request("GET", f"/v1/pincodes/{pincode}", awb_for_log=awb, conversation_id=conversation_id)
        if awb:
            log_timeline(
                awb,
                "pincode_checked",
                {"pincode": pincode, "serviceable": bool(resp.get("serviceable", resp.get("valid", False)))},
                conversation_id=conversation_id,
            )
        return resp

    # --- Write Endpoints (Idempotent) ---
    async def schedule_reattempt(
        self,
        awb: str,
        date: str,
        slot: str,
        note: str = "Customer confirmed via chat",
        conversation_id: str | None = None,
    ) -> dict[str, Any]:
        payload = {"date": date, "slot": slot, "note": note}
        return await self._idempotent_write(awb, "reattempt", f"/v1/shipments/{awb}/reattempt", payload, conversation_id)

    async def update_address(
        self,
        awb: str,
        line1: str,
        landmark: str,
        city: str,
        pincode: str,
        conversation_id: str | None = None,
    ) -> dict[str, Any]:
        payload = {"line1": line1, "landmark": landmark, "city": city, "pincode": pincode}
        return await self._idempotent_write(awb, "address_update", f"/v1/shipments/{awb}/address", payload, conversation_id)

    async def switch_to_prepaid(self, awb: str, conversation_id: str | None = None) -> dict[str, Any]:
        payload = {"mode": "prepaid"}
        return await self._idempotent_write(awb, "prepaid", f"/v1/shipments/{awb}/payment-mode", payload, conversation_id)

    async def initiate_rto(self, awb: str, reason: str = "Customer refused", conversation_id: str | None = None) -> dict[str, Any]:
        payload = {"reason": reason}
        return await self._idempotent_write(awb, "rto", f"/v1/shipments/{awb}/rto", payload, conversation_id)

    async def opt_out(self, awb: str, conversation_id: str | None = None) -> dict[str, Any]:
        payload: dict[str, Any] = {}
        return await self._idempotent_write(awb, "opt_out", f"/v1/shipments/{awb}/opt-out", payload, conversation_id)
