import uuid

from fastapi.testclient import TestClient

from app.main import app

# Startup recovery resumes bots left STOPPING by an interrupted run, so each
# test run must use its own account to avoid a false duplicate-configuration
# conflict against that stale state.
ACCOUNT = f"t-{uuid.uuid4().hex[:8]}"


def test_trading_create_and_start_bot():
    with TestClient(app) as client:
        r = client.post("/api/v1/trading/bots", json={"account_id": ACCOUNT, "mode": "DEMO", "symbol": "BTCUSDT", "timeframe": "5m"})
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


def test_risk_changes_require_explicit_approval():
    with TestClient(app) as client:
        r = client.post(
            "/api/v1/trading/bots",
            json={"account_id": "t", "mode": "DEMO", "symbol": "ETHUSDT", "timeframe": "5m"},
        )
        assert r.status_code == 200
        bid = r.json()["id"]

        proposed = client.post(f"/api/v1/trading/bots/{bid}/risk", json={"max_daily_loss": 1})
        assert proposed.status_code == 200
        body = proposed.json()
        assert body["status"] == "approval_required"
        assert body["requires_explicit_approval"] is True
        assert body["risk_config"].get("max_daily_loss") != 1
        assert body["proposed_risk_config"]["max_daily_loss"] == 1

        approved = client.post(
            f"/api/v1/trading/bots/{bid}/risk?approve=true",
            json={"max_daily_loss": 1},
        )
        assert approved.status_code == 200
        assert approved.json()["requires_explicit_approval"] is False
        assert approved.json()["risk_config"]["max_daily_loss"] == 1
