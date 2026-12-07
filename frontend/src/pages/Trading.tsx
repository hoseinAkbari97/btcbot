import { useEffect, useState } from "react";

interface Bot {
  id: string;
  account_id: string;
  mode: string;
  status: string;
  strategy_name: string;
  strategy_version?: string | null;
  symbol: string;
  timeframe: string;
  live_enabled: boolean;
}

interface Order {
  id: string;
  bot_id: string | null;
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
  bot_id?: string | null;
  symbol: string;
  side: string;
  quantity: string;
  avg_entry_price: string;
  realized_pnl: string;
}

interface Perf {
  bot_id: string;
  strategy_name: string;
  strategy_version: string | null;
  mode: string;
  status: string;
  orders: number;
  trade_count: number;
  win_rate: number;
  profit_factor: number | null;
  realized_pnl: string;
  unrealized_pnl: string;
  fees: string;
  exposure: string;
  open_positions: number;
  allocated_capital: string;
}

interface Intel {
  agent_id: string;
  asset: string;
  sentiment: string;
  confidence: number;
  findings: Record<string, unknown>;
  source: string;
  observed_at: string;
}

export function Trading() {
  const [bots, setBots] = useState<Bot[]>([]);
  const [orders, setOrders] = useState<Order[]>([]);
  const [positions, setPositions] = useState<Position[]>([]);
  const [perf, setPerf] = useState<Perf[]>([]);
  const [intel, setIntel] = useState<Intel[]>([]);
  const [status, setStatus] = useState<Record<string, unknown> | null>(null);
  const [selectedBot, setSelectedBot] = useState<string | null>(null);
  const [strategies, setStrategies] = useState<string[]>([]);
  const [form, setForm] = useState({
    account_id: "default",
    mode: "DEMO",
    symbol: "BTCUSDT",
    timeframe: "5m",
    strategy_name: "donchian_agent",
    risk_config: "{}",
  });

  async function refresh() {
    const b = await fetch("/api/v1/trading/bots").then((r) => r.json());
    setBots(b);
    const o = await fetch("/api/v1/trading/orders?mode=DEMO").then((r) => r.json());
    setOrders(o);
    const p = await fetch("/api/v1/trading/positions?mode=DEMO").then((r) => r.json());
    setPositions(p);
    const pf = await fetch("/api/v1/trading/performance").then((r) => r.json());
    setPerf(pf);
    const ic = await fetch("/api/v1/trading/intelligence?asset=BTC").then((r) => r.json());
    setIntel(ic);
    if (selectedBot) {
      const s = await fetch(`/api/v1/trading/bots/${selectedBot}/status`).then((r) => r.json());
      setStatus(s);
    }
  }

  useEffect(() => {
    fetch("/api/v1/trading/strategies")
      .then((r) => r.json())
      .then((d) => setStrategies(d))
      .catch(() => setStrategies([]));
    refresh();
    const id = window.setInterval(refresh, 5000);
    return () => window.clearInterval(id);
  }, [selectedBot]);

  async function createBot() {
    let risk_config = {};
    try {
      risk_config = JSON.parse(form.risk_config || "{}");
    } catch {
      risk_config = {};
    }
    await fetch("/api/v1/trading/bots", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        account_id: form.account_id,
        mode: form.mode,
        symbol: form.symbol,
        timeframe: form.timeframe,
        strategy_name: form.strategy_name,
        risk_config,
      }),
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

  async function runIntel() {
    await fetch("/api/v1/trading/intelligence/run?asset=BTC", { method: "POST" });
    await refresh();
  }

  async function startAllDemo() {
    await fetch("/api/v1/trading/bots/start-all-demo", { method: "POST" });
    await refresh();
  }

  async function stopAll() {
    await fetch("/api/v1/trading/bots/stop-all", { method: "POST" });
    await refresh();
  }

  return (
    <main className="workspace">
      <header className="topbar">
        <div>
          <span className="eyebrow">TRADING TERMINAL</span>
          <h1>Multi-agent trading</h1>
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
          <select value={form.strategy_name} onChange={(e) => setForm({ ...form, strategy_name: e.target.value })}>
            {strategies.length ? strategies.map((s) => <option key={s}>{s}</option>) : <option>donchian_agent</option>}
          </select>
          <input value={form.risk_config} onChange={(e) => setForm({ ...form, risk_config: e.target.value })} placeholder='risk json' style={{ width: 200 }} />
          <button onClick={createBot}>Create</button>
          <button onClick={startAllDemo}>Start all DEMO</button>
          <button onClick={stopAll}>Stop all</button>
          <button onClick={runIntel}>Run intelligence</button>
        </div>
      </section>

      <section className="panel" style={{ padding: 16, marginBottom: 16 }}>
        <h3>Bots</h3>
        {bots.map((b) => (
          <div key={b.id} style={{ display: "flex", gap: 8, alignItems: "center", marginBottom: 8, flexWrap: "wrap" }}>
            <span>{b.id}</span>
            <span>{b.mode}</span>
            <span>{b.status}</span>
            <span>{b.strategy_name}{b.strategy_version ? ` v${b.strategy_version}` : ""}</span>
            <span>{b.symbol}</span>
            <button onClick={() => startBot(b.id)}>Start</button>
            <button onClick={() => stopBot(b.id)}>Stop</button>
            <button onClick={() => emergencyStop(b.id)}>Emergency Stop</button>
            <button onClick={() => setSelectedBot(b.id)}>Select</button>
          </div>
        ))}
      </section>

      {status && (
        <section className="panel" style={{ padding: 16, marginBottom: 16 }}>
          <h3>Status {selectedBot}</h3>
          <pre style={{ fontSize: 12 }}>{JSON.stringify(status, null, 2)}</pre>
        </section>
      )}

      <section className="panel" style={{ padding: 16, marginBottom: 16 }}>
        <h3>Performance comparison</h3>
        <table style={{ width: "100%", fontSize: 12 }}>
          <thead><tr><th>Bot</th><th>Strategy</th><th>Ver</th><th>Status</th><th>Orders</th><th>Trades</th><th>Win %</th><th>PF</th><th>Realized</th><th>Unrealized</th><th>Fees</th><th>Exposure</th><th>Open</th></tr></thead>
          <tbody>
            {perf.map((p) => (
              <tr key={p.bot_id}>
                <td>{p.bot_id}</td>
                <td>{p.strategy_name}</td>
                <td>{p.strategy_version}</td>
                <td>{p.status}</td>
                <td>{p.orders}</td>
                <td>{p.trade_count}</td>
                <td>{Math.round((p.win_rate || 0) * 100)}</td>
                <td>{p.profit_factor ?? "—"}</td>
                <td>{p.realized_pnl}</td>
                <td>{p.unrealized_pnl}</td>
                <td>{p.fees}</td>
                <td>{p.exposure}</td>
                <td>{p.open_positions}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>

      <section className="panel" style={{ padding: 16, marginBottom: 16 }}>
        <h3>Orders</h3>
        <table style={{ width: "100%", fontSize: 12 }}>
          <thead><tr><th>Bot</th><th>Side</th><th>Qty</th><th>Fill</th><th>Fee</th><th>Slip</th><th>Status</th></tr></thead>
          <tbody>
            {orders.map((o) => (
              <tr key={o.id}>
                <td>{o.bot_id}</td><td>{o.side}</td><td>{o.quantity}</td><td>{o.avg_fill_price}</td><td>{o.fee}</td><td>{o.slippage}</td><td>{o.status}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>

      <section className="panel" style={{ padding: 16, marginBottom: 16 }}>
        <h3>Positions</h3>
        {positions.map((p) => (
          <div key={p.id}>{p.bot_id} {p.side} {p.quantity} @ {p.avg_entry_price} realized {p.realized_pnl}</div>
        ))}
      </section>

      <section className="panel" style={{ padding: 16 }}>
        <h3>Intelligence</h3>
        {intel.map((i, idx) => (
          <div key={idx} style={{ marginBottom: 8, fontSize: 12 }}>
            <strong>{i.agent_id}</strong> {i.sentiment} ({i.confidence}) source {i.source} at {i.observed_at}
            <div>{JSON.stringify(i.findings)}</div>
          </div>
        ))}
      </section>
    </main>
  );
}
