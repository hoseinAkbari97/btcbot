import httpx
import pytest

from app.services.exchange.nobitex import NobitexAdapter, NobitexError


def _mock_adapter(handler):
    adapter = NobitexAdapter(base_url="https://example.test")
    transport = httpx.MockTransport(handler)
    adapter._client = httpx.AsyncClient(transport=transport, base_url="https://example.test")
    return adapter


@pytest.mark.asyncio
async def test_get_orderbook_success():
    def handler(request):
        return httpx.Response(200, json={"status": "ok", "lastTradePrice": "42", "bids": [], "asks": []})

    adapter = _mock_adapter(handler)
    data = await adapter.get_orderbook("BTCUSDT")
    assert data["status"] == "ok"
    assert data["lastTradePrice"] == "42"
    await adapter.aclose()


@pytest.mark.asyncio
async def test_failed_response_raises():
    def handler(request):
        return httpx.Response(200, json={"status": "failed", "code": "InvalidSymbol", "message": "bad"})

    adapter = _mock_adapter(handler)
    with pytest.raises(NobitexError):
        await adapter.get_orderbook("BAD")
    await adapter.aclose()


@pytest.mark.asyncio
async def test_http_error_raises():
    def handler(request):
        return httpx.Response(400, json={"code": "BadRequest", "message": "nope"})

    adapter = _mock_adapter(handler)
    with pytest.raises(NobitexError):
        await adapter.get_orderbook("BTCUSDT")
    await adapter.aclose()


@pytest.mark.asyncio
async def test_timeout_raises():
    def handler(request):
        raise httpx.TimeoutException("timeout")

    adapter = _mock_adapter(handler)
    with pytest.raises(NobitexError):
        await adapter.get_ohlcv("BTCUSDT", "5", to_ts=100)
    await adapter.aclose()


@pytest.mark.asyncio
async def test_place_order_payload():
    captured = {}

    def handler(request):
        captured["path"] = request.url.path
        captured["body"] = request.content.decode()
        return httpx.Response(200, json={"status": "ok", "order": {"id": 1, "status": "Active"}})

    adapter = NobitexAdapter(base_url="https://example.test", token="tok")
    transport = httpx.MockTransport(handler)
    adapter._client = httpx.AsyncClient(transport=transport, base_url="https://example.test")
    data = await adapter.place_order(
        side="buy", src_currency="btc", dst_currency="usdt", amount="0.001", execution="market", client_order_id="c1"
    )
    assert data["status"] == "ok"
    assert "clientOrderId" in captured["body"]
    await adapter.aclose()


@pytest.mark.asyncio
async def test_normalize_symbol():
    from app.services.exchange.nobitex import NobitexAdapter
    assert NobitexAdapter.normalize_symbol("BTCUSDT") == ("btc", "usdt")
