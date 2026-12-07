import { useEffect, useState } from "react";

interface Bot {
  id: string;
  account_id: string;
  mode: string;
  status: string;
  strategy_name: string;
  symbol: string;
  timeframe: string;
  live_enabled: boolean;
}

interface Order {
  id: string;
  side: string;
  symbol: string;
  quantity: string;
  avg_fill_price: string | null;
  fee: string;
  slippage: string;
  status: string;
}

interface Position {
  id: string;
  symbol: string;
  side: string;
  quantity: string;
  avg_entry_price: string;
  realized_pnl: string;
}

export function Trading() {
  const [bots, setBots] = useState<Bot[]>([]);
  const [orders, setOrders] = useState<Order[]>([]);
  const [positions, setPositions] = useState<Position[]>([]);
  const [status, setStatus] = useState<Record<string, unknown> | null>(null);
  const [selectedBot, setSelectedBot] = useState<string | null>(null);
  const [form, setForm] = useState({
    account_id: "default",
    mode: "DEMO",
    symbol: "BTCUSDT",
    timeframe: "5m",
    strategy_name: "donchian",
  });

  async function refresh() {
    const b = await fetch("/api/v1/trading/bots").then((r) => r.json());
    setBots(b);
    const o = await fetch("/api/v1/trading/orders?mode=DEMO").then((r) => r.json());
    setOrders(o);
    const p = await fetch("/api/v1/trading/positions?mode=DEMO").then((r) => r.json());
    setPositions(p);
    if (selectedBot) {
      const s = await fetch(`/api/v1/trading/bots/${selectedBot}/status`).then((r) => r.json());
      setStatus(s);
    }
  }

  useEffect(() => {
    refresh();
    const id = window.setInterval(refresh, 5000);
    return () => window.clearInterval(id);
  }, [selectedBot]);

  async function createBot() {
    await fetch("/api/v1/trading/bots", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(form),
    });
    await refresh();
  }

  async function startBot(id: string) {
    await fetch(`/api/v1/trading/bots/${id}/start`, { method: "POST" });
    setSelectedBot(id);
    await refresh();
  }

  async function stopBot(id: string) {
    await fetch(`/api/v1/trading/bots/${id}/stop`, { method: "POST" });
    await refresh();
  }

  async function emergencyStop(id: string) {
    await fetch(`/api/v1/trading/bots/${id}/emergency-stop`, { method: "POST" });
    await refresh();
  }

  return (
    <main className="workspace">
      <header className="topbar">
        <div>
          <span className="eyebrow">TRADING TERMINAL</span>
          <h1>Trading bot</h1>
        </div>
        <div className="research-badge">DEMO / LIVE</div>
      </header>

      <section className="panel" style={{ padding: 16, marginBottom: 16 }}>
        <h3>Create bot</h3>
        <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
          <input value={form.account_id} onChange={(e) => setForm({ ...form, account_id: e.target.value })} placeholder="account" />
          <select value={form.mode} onChange={(e) => setForm({ ...form, mode: e.target.value })}>
            <option>DEMO</option>
            <option>LIVE</option>
          </select>
          <input value={form.symbol} onChange={(e) => setForm({ ...form, symbol: e.target.value })} placeholder="symbol" />
          <input value={form.timeframe} onChange={(e) => setForm({ ...form, timeframe: e.target.value })} placeholder="timeframe" />
          <input value={form.strategy_name} onChange={(e) => setForm({ ...form, strategy_name: e.target.value })} placeholder="strategy" />
          <button onClick={createBot}>Create</button>
        </div>
      </section>

      <section className="panel" style={{ padding: 16, marginBottom: 16 }}>
        <h3>Bots</h3>
        {bots.map((b) => (
          <div key={b.id} style={{ display: "flex", gap: 8, alignItems: "center", marginBottom: 8 }}>
            <span>{b.id}</span>
            <span>{b.mode}</span>
            <span>{b.status}</span>
            <span>{b.symbol}</span>
            <button onClick={() => startBot(b.id)}>Start</button>
            <button onClick={() => stopBot(b.id)}>Stop</button>
            <button onClick={() => emergencyStop(b.id)}>Emergency Stop</button>
          </div>
        ))}
      </section>

      {status && (
        <section className="panel" style={{ padding: 16, marginBottom: 16 }}>
          <h3>Status</h3>
          <pre style={{ fontSize: 12 }}>{JSON.stringify(status, null, 2)}</pre>
        </section>
      )}

      <section className="panel" style={{ padding: 16, marginBottom: 16 }}>
        <h3>Orders</h3>
        <table style={{ width: "100%", fontSize: 12 }}>
          <thead><tr><th>Side</th><th>Qty</th><th>Fill</th><th>Fee</th><th>Slip</th><th>Status</th></tr></thead>
          <tbody>
            {orders.map((o) => (
              <tr key={o.id}>
                <td>{o.side}</td><td>{o.quantity}</td><td>{o.avg_fill_price}</td><td>{o.fee}</td><td>{o.slippage}</td><td>{o.status}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>

      <section className="panel" style={{ padding: 16 }}>
        <h3>Positions</h3>
        {positions.map((p) => (
          <div key={p.id}>{p.side} {p.quantity} @ {p.avg_entry_price} realized {p.realized_pnl}</div>
        ))}
      </section>
    </main>
  );
}
