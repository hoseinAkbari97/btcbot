from fastapi.testclient import TestClient

from app.main import app


def test_trading_create_and_start_bot():
    with TestClient(app) as client:
        r = client.post("/api/v1/trading/bots", json={"account_id": "t", "mode": "DEMO", "symbol": "BTCUSDT", "timeframe": "5m"})
        assert r.status_code == 200
        bot = r.json()
        bid = bot["id"]
        r2 = client.post(f"/api/v1/trading/bots/{bid}/start")
        assert r2.status_code == 200
        import time
        time.sleep(6)
        st = client.get(f"/api/v1/trading/bots/{bid}/status").json()
        assert st["status"] == "RUNNING"
        assert st["last_price"] is not None
        client.post(f"/api/v1/trading/bots/{bid}/stop")


def test_live_mode_requires_activation():
    with TestClient(app) as client:
        r = client.post("/api/v1/trading/bots", json={"account_id": "t", "mode": "LIVE", "symbol": "BTCUSDT", "timeframe": "5m", "live_enabled": False})
        assert r.status_code == 403
        r2 = client.post("/api/v1/trading/bots", json={"account_id": "t", "mode": "LIVE", "symbol": "BTCUSDT", "timeframe": "5m", "live_enabled": True})
        assert r2.status_code == 200
