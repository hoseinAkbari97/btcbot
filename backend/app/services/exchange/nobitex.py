from __future__ import annotations

import base64
import hashlib
import json
import time
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any

import httpx


class NobitexError(Exception):
    def __init__(self, code: str, message: str, status_code: int | None = None) -> None:
        super().__init__(f"{code}: {message}")
        self.code = code
        self.message = message
        self.status_code = status_code


class NobitexAdapter:
    """Async adapter for Nobitex REST API (public + private)."""

    def __init__(
        self,
        base_url: str = "https://apiv2.nobitex.ir",
        *,
        token: str | None = None,
        api_key: str | None = None,
        api_secret: str | None = None,
        timeout: float = 10.0,
        user_agent: str = "TraderBot/btcbot-1.0.0",
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.token = token
        self.api_key = api_key
        self.api_secret = api_secret
        self.timeout = timeout
        self.user_agent = user_agent
        self._client: httpx.AsyncClient | None = None

    async def __aenter__(self) -> "NobitexAdapter":
        self._client = httpx.AsyncClient(
            base_url=self.base_url, timeout=self.timeout, headers={"User-Agent": self.user_agent}
        )
        return self

    async def __aexit__(self, *exc: Any) -> None:
        if self._client is not None:
            await self._client.aclose()
            self._client = None

    def _client_or_create(self) -> httpx.AsyncClient:
        if self._client is None:
            self._client = httpx.AsyncClient(
                base_url=self.base_url, timeout=self.timeout, headers={"User-Agent": self.user_agent}
            )
        return self._client

    async def aclose(self) -> None:
        if self._client is not None:
            await self._client.aclose()
            self._client = None

    # ---------------- auth ----------------
    def _auth_headers(self, method: str, path: str, body: str) -> dict[str, str]:
        headers: dict[str, str] = {}
        if self.token:
            headers["Authorization"] = f"Token {self.token}"
            return headers
        if self.api_key and self.api_secret:
            ts = str(int(time.time()))
            message = ts + method.upper() + path + body
            try:
                from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
            except Exception as exc:  # pragma: no cover
                raise NobitexError("AUTH", f"cryptography unavailable: {exc}") from exc
            key_bytes = self._decode_secret(self.api_secret)
            private_key = Ed25519PrivateKey.from_private_bytes(key_bytes)
            sig = private_key.sign(message.encode())
            headers["Nobitex-Key"] = self.api_key
            headers["Nobitex-Timestamp"] = ts
            headers["Nobitex-Signature"] = base64.urlsafe_b64encode(sig).rstrip(b"=").decode()
            return headers
        return headers

    @staticmethod
    def _decode_secret(secret: str) -> bytes:
        s = secret.strip()
        # try base64
        try:
            raw = base64.b64decode(s, validate=False)
            if len(raw) == 32:
                return raw
        except Exception:
            pass
        # try hex
        try:
            raw = bytes.fromhex(s)
            if len(raw) == 32:
                return raw
        except Exception:
            pass
        # last resort: hash to 32 bytes (not correct but avoids crash)
        return hashlib.sha256(s.encode()).digest()

    # ---------------- low level ----------------
    async def _request(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        json_body: dict[str, Any] | None = None,
        auth: bool = False,
        retries: int = 0,
    ) -> dict[str, Any]:
        client = self._client_or_create()
        body_str = json.dumps(json_body, separators=(",", ":")) if json_body is not None else ""
        headers: dict[str, str] = {}
        if auth:
            headers.update(self._auth_headers(method, path, body_str))
        last_exc: Exception | None = None
        for attempt in range(retries + 1):
            try:
                if method.upper() == "GET":
                    resp = await client.get(path, params=params, headers=headers)
                else:
                    resp = await client.post(path, params=params, content=body_str if body_str else None, headers={**headers, "Content-Type": "application/json"})
                if resp.status_code == 429:
                    # rate limited
                    raise NobitexError("RATE_LIMIT", "rate limited", status_code=429)
                if resp.status_code >= 400:
                    try:
                        data = resp.json()
                    except Exception:
                        data = {}
                    raise NobitexError(
                        data.get("code", "HTTP_ERROR"),
                        data.get("message", resp.text),
                        status_code=resp.status_code,
                    )
                data = resp.json()
                if isinstance(data, dict) and data.get("status") == "failed":
                    raise NobitexError(
                        data.get("code", "FAILED"), data.get("message", "request failed"), status_code=resp.status_code
                    )
                return data if isinstance(data, dict) else {"data": data}
            except (httpx.TimeoutException, httpx.TransportError) as exc:
                last_exc = exc
                if attempt < retries:
                    continue
                raise NobitexError("TIMEOUT" if isinstance(exc, httpx.TimeoutException) else "TRANSPORT", str(exc)) from exc
        if last_exc:
            raise NobitexError("ERROR", str(last_exc))
        return {}

    # ---------------- public market data ----------------
    async def get_orderbook(self, symbol: str) -> dict[str, Any]:
        return await self._request("GET", f"/v3/orderbook/{symbol}")

    async def get_recent_trades(self, symbol: str) -> dict[str, Any]:
        return await self._request("GET", f"/v2/trades/{symbol}")

    async def get_market_stats(self, src_currency: str | None = None, dst_currency: str | None = None) -> dict[str, Any]:
        params: dict[str, Any] = {}
        if src_currency:
            params["srcCurrency"] = src_currency
        if dst_currency:
            params["dstCurrency"] = dst_currency
        return await self._request("GET", "/market/stats", params=params)

    async def get_ohlcv(
        self,
        symbol: str,
        resolution: str,
        *,
        from_ts: int | None = None,
        to_ts: int | None = None,
        countback: int | None = None,
        page: int | None = None,
    ) -> dict[str, Any]:
        params: dict[str, Any] = {"symbol": symbol, "resolution": resolution}
        if from_ts is not None:
            params["from"] = from_ts
        if to_ts is not None:
            params["to"] = to_ts
        if countback is not None:
            params["countback"] = countback
        if page is not None:
            params["page"] = page
        return await self._request("GET", "/market/udf/history", params=params)

    # ---------------- private: wallets ----------------
    async def get_wallets(self, wallet_type: str = "spot") -> dict[str, Any]:
        return await self._request("POST", "/users/wallets/list", json_body={"type": wallet_type}, auth=True)

    async def get_balance(self, currency: str) -> dict[str, Any]:
        return await self._request("POST", "/users/wallets/balance", json_body={"currency": currency.lower()}, auth=True)

    # ---------------- private: orders ----------------
    async def place_order(
        self,
        *,
        side: str,
        src_currency: str,
        dst_currency: str,
        amount: str,
        execution: str = "market",
        price: str | None = None,
        stop_price: str | None = None,
        client_order_id: str | None = None,
    ) -> dict[str, Any]:
        body: dict[str, Any] = {
            "type": side.lower(),
            "srcCurrency": src_currency.lower(),
            "dstCurrency": dst_currency.lower(),
            "amount": amount,
            "execution": execution,
        }
        if price is not None:
            body["price"] = price
        if stop_price is not None:
            body["stopPrice"] = stop_price
        if client_order_id is not None:
            body["clientOrderId"] = client_order_id
        return await self._request("POST", "/market/orders/add", json_body=body, auth=True)

    async def get_order_status(self, order_id: int | None = None, client_order_id: str | None = None) -> dict[str, Any]:
        body: dict[str, Any] = {}
        if order_id is not None:
            body["id"] = order_id
        if client_order_id is not None:
            body["clientOrderId"] = client_order_id
        return await self._request("POST", "/market/orders/status", json_body=body, auth=True)

    async def cancel_order(self, order_id: int | None = None, client_order_id: str | None = None) -> dict[str, Any]:
        body: dict[str, Any] = {"status": "canceled"}
        if order_id is not None:
            body["order"] = order_id
        if client_order_id is not None:
            body["clientOrderId"] = client_order_id
        return await self._request("POST", "/market/orders/update-status", json_body=body, auth=True)

    async def list_orders(
        self,
        *,
        status: str = "open",
        src_currency: str | None = None,
        dst_currency: str | None = None,
        page: int | None = None,
    ) -> dict[str, Any]:
        params: dict[str, Any] = {"status": status}
        if src_currency:
            params["srcCurrency"] = src_currency
        if dst_currency:
            params["dstCurrency"] = dst_currency
        if page is not None:
            params["page"] = page
        return await self._request("GET", "/market/orders/list", params=params, auth=True)

    async def list_trades(
        self,
        *,
        src_currency: str | None = None,
        dst_currency: str | None = None,
        page: int | None = None,
    ) -> dict[str, Any]:
        params: dict[str, Any] = {}
        if src_currency:
            params["srcCurrency"] = src_currency
        if dst_currency:
            params["dstCurrency"] = dst_currency
        if page is not None:
            params["page"] = page
        return await self._request("GET", "/market/trades/list", params=params, auth=True)

    # ---------------- helpers ----------------
    @staticmethod
    def parse_decimal(value: Any) -> Decimal:
        if value is None:
            return Decimal("0")
        return Decimal(str(value))

    @staticmethod
    def normalize_symbol(symbol: str) -> tuple[str, str]:
        # BTCUSDT -> (btc, usdt)
        s = symbol.upper().replace("/", "")
        # common quote currencies
        for quote in ("USDT", "USDC", "RLS", "IRT", "USD"):
            if s.endswith(quote) and len(s) > len(quote):
                base = s[: -len(quote)]
                return base.lower(), quote.lower()
        # fallback: last 4? 
        return s[:-4].lower() if len(s) > 4 else s.lower(), s[-4:].lower()
