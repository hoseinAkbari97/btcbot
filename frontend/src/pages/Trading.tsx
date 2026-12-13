import { useEffect, useMemo, useState } from "react";

type Json = Record<string, unknown> | null;

interface Bot {
  id: string;
  account_id: string;
  mode: string;
  status: string;
  strategy_name: string;
  strategy_version?: string | null;
  symbol: string;
  timeframe: string;
  initial_capital: string;
  live_enabled: boolean;
  started_at?: string | null;
}

interface Order {
  id: string;
  bot_id: string | null;
  client_order_id?: string;
  side: string;
  symbol: string;
  order_type?: string;
  quantity: string;
  filled_quantity?: string;
  avg_fill_price: string | null;
  price?: string | null;
  fee: string;
  fee_role?: string | null;
  slippage: string;
  status: string;
  expires_at?: string | null;
}

interface Position {
  id: string;
  bot_id?: string | null;
  symbol: string;
  side: string;
  quantity: string;
  avg_entry_price: string;
  realized_pnl: string;
  unrealized_pnl: string;
  entry_fee?: string;
  exit_fee?: string;
  gross_pnl?: string | null;
  net_pnl?: string | null;
  exit_price?: string | null;
  exit_reason?: string | null;
  closed_at?: string | null;
}

interface Perf {
  bot_id: string;
  strategy_name: string;
  strategy_version: string | null;
  mode: string;
  status: string;
  health: string | null;
  initial_capital: string;
  orders: number;
  trade_count: number;
  win_rate: number;
  profit_factor: number | null;
  gross_pnl: string;
  realized_pnl: string;
  unrealized_pnl: string;
  net_pnl: string;
  return_pct: string;
  equity: string;
  fees: string;
  exposure: string;
  open_positions: number;
  allocated_capital: string;
}

interface EventRow {
  id: string;
  timestamp: string;
  bot_id: string | null;
  event_type: string;
  market: string;
  strategy_name: string | null;
  payload: string | null;
}

interface Intel {
  agent_id: string;
  asset: string;
  sentiment: string;
  confidence: number;
  findings: Record<string, unknown>;
  source: string;
  source_url?: string | null;
  observed_at: string;
  published_at?: string | null;
  data_freshness?: string;
  fingerprint?: string;
}

interface Benchmark {
  available: boolean;
  reason?: string;
  initial_capital?: string;
  final_equity?: string;
  net_pnl?: string;
  net_return_pct?: string;
  gross_return_pct?: string;
  fees?: string;
  orders_placed?: number;
  bars?: number;
  start?: string;
  end?: string;
  note?: string;
}

const SYMBOL = "BTCUSDT";
const TIMEFRAME = "1h";

function money(value: string | number | null | undefined, digits = 2) {
  if (value === null || value === undefined || value === "") return "—";
  const numeric = Number(value);
  if (!Number.isFinite(numeric)) return String(value);
  return numeric.toLocaleString(undefined, { maximumFractionDigits: digits });
}

function parsePayload(raw: string | null): Json {
  if (!raw) return null;
  try {
    return JSON.parse(raw) as Record<string, unknown>;
  } catch {
    return null;
  }
}

function healthClass(health: string | null | undefined, status?: string) {
  if (health === "HEALTHY") return "up";
  if (health === "STALE" || health === "ERROR" || health === "HALTED" || status === "ERROR") return "down";
  return "";
}

export function Trading() {
  const [bots, setBots] = useState<Bot[]>([]);
  const [orders, setOrders] = useState<Order[]>([]);
  const [positions, setPositions] = useState<Position[]>([]);
  const [perf, setPerf] = useState<Perf[]>([]);
  const [intel, setIntel] = useState<Intel[]>([]);
  const [events, setEvents] = useState<EventRow[]>([]);
  const [benchmark, setBenchmark] = useState<Benchmark | null>(null);
  const [selectedBot, setSelectedBot] = useState<string | null>(null);
  const [status, setStatus] = useState<Record<string, unknown> | null>(null);
  const [strategies, setStrategies] = useState<string[]>([]);
  const [message, setMessage] = useState<string | null>(null);
  const [form, setForm] = useState({
    account_id: "competition",
    strategy_name: "donchian_breakout",
    initial_capital: "1000",
  });

  const botIds = useMemo(() => new Set(bots.map((b) => b.id)), [bots]);
  const benchmarkStart = useMemo(() => {
    const dates = bots.map((b) => b.started_at).filter(Boolean) as string[];
    return dates.length ? dates.sort()[0] : null;
  }, [bots]);
  const capital = useMemo(() => {
    const values = bots.map((b) => Number(b.initial_capital)).filter((v) => v > 0);
    return values.length ? Math.min(...values) : 1000;
  }, [bots]);

  async function refresh() {
    try {
      const scope = `symbol=${SYMBOL}&timeframe=${TIMEFRAME}`;
      const [b, pf, o, p, e, i] = await Promise.all([
        fetch(`/api/v1/trading/bots?${scope}`).then((r) => r.json()),
        fetch(`/api/v1/trading/performance?${scope}`).then((r) => r.json()),
        fetch(`/api/v1/trading/orders?mode=DEMO&limit=300`).then((r) => r.json()),
        fetch(`/api/v1/trading/positions?mode=DEMO`).then((r) => r.json()),
        fetch(`/api/v1/trading/events?symbol=${SYMBOL}&limit=400`).then((r) => r.json()),
        fetch(`/api/v1/trading/intelligence?asset=BTC&limit=20`).then((r) => r.json()),
      ]);
      setBots(Array.isArray(b) ? b : []);
      setPerf(Array.isArray(pf) ? pf : []);
      setOrders(Array.isArray(o) ? o : []);
      setPositions(Array.isArray(p) ? p : []);
      setEvents(Array.isArray(e) ? e : []);
      setIntel(Array.isArray(i) ? i : []);
      if (selectedBot) {
        const s = await fetch(`/api/v1/trading/bots/${selectedBot}/status`).then((r) => r.json());
        setStatus(s);
      }
    } catch (error) {
      setMessage(`Refresh failed: ${String(error)}`);
    }
  }

  useEffect(() => {
    fetch("/api/v1/trading/strategies")
      .then((r) => r.json())
      .then((d) => setStrategies(Array.isArray(d) ? d : []))
      .catch(() => setStrategies([]));
    refresh();
    const id = window.setInterval(refresh, 5000);
    return () => window.clearInterval(id);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [selectedBot]);

  useEffect(() => {
    if (!benchmarkStart) return;
    const params = new URLSearchParams({
      symbol: SYMBOL,
      timeframe: TIMEFRAME,
      capital: String(capital),
      start: benchmarkStart,
    });
    fetch(`/api/v1/trading/benchmark?${params}`)
      .then((r) => r.json())
      .then(setBenchmark)
      .catch(() => setBenchmark({ available: false, reason: "benchmark request failed" }));
    const id = window.setInterval(() => {
      fetch(`/api/v1/trading/benchmark?${params}`)
        .then((r) => r.json())
        .then(setBenchmark)
        .catch(() => undefined);
    }, 60_000);
    return () => window.clearInterval(id);
  }, [benchmarkStart, capital]);

  async function act(path: string, label: string) {
    const res = await fetch(path, { method: "POST" });
    const body = await res.json().catch(() => ({}));
    if (!res.ok) {
      setMessage(`${label} failed: ${body.detail ?? res.status}`);
    } else {
      setMessage(`${label} ok`);
    }
    await refresh();
  }

  async function createBot() {
    const res = await fetch("/api/v1/trading/bots", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        account_id: form.account_id,
        mode: "DEMO",
        symbol: SYMBOL,
        timeframe: TIMEFRAME,
        strategy_name: form.strategy_name,
        initial_capital: form.initial_capital,
      }),
    });
    const body = await res.json().catch(() => ({}));
    setMessage(res.ok ? `Created ${body.id}` : `Create failed: ${body.detail ?? res.status}`);
    await refresh();
  }

  async function cancelOrder(order: Order) {
    if (!order.bot_id || !order.client_order_id) return;
    await act(
      `/api/v1/trading/bots/${order.bot_id}/orders/${encodeURIComponent(order.client_order_id)}/cancel`,
      "Cancel order",
    );
  }

  const scopedOrders = orders.filter((o) => o.bot_id && botIds.has(o.bot_id));
  const scopedPositions = positions.filter((p) => p.bot_id && botIds.has(p.bot_id));
  const openPositions = scopedPositions.filter((p) => !p.closed_at);
  const scopedEvents = events.filter((e) => e.bot_id && botIds.has(e.bot_id));
  const decisions = scopedEvents.filter((e) => e.event_type === "STRATEGY_EVALUATION").slice(0, 15);
  const runs = scopedEvents.filter((e) => ["TRADE_CLOSED", "RISK_REJECTED", "ORDER_RESTING", "SIGNAL_OUTCOME", "BOT_HALTED"].includes(e.event_type)).slice(0, 12);
  const totalEquity = perf.reduce((sum, p) => sum + Number(p.equity || 0), 0);
  const totalPnl = perf.reduce((sum, p) => sum + Number(p.net_pnl || 0), 0);
  const running = perf.filter((p) => p.status === "RUNNING").length;

  return (
    <main className="workspace">
      <header className="topbar">
        <div>
          <span className="eyebrow">STAGE 3AF · DEMO COMPETITION</span>
          <h1>Three independent agents on {SYMBOL} · {TIMEFRAME}</h1>
        </div>
        <div className="research-badge">DEMO ONLY · LIVE DISABLED</div>
      </header>

      {message && <div className="experiment-alert notice">{message}</div>}

      <section className="status-grid">
        <div className="panel status-card">
          <div className="status-heading"><span>AGENTS</span><span className={`status-dot ${running === 3 ? "up" : ""}`} /></div>
          <strong>{running} / {bots.length} running</strong>
          <small>Same Nobitex market data · separate portfolios</small>
        </div>
        <div className="panel status-card">
          <div className="status-heading"><span>TOTAL EQUITY</span><span className="status-dot up" /></div>
          <strong>{money(totalEquity)}</strong>
          <small>Start {money(perf.reduce((s, p) => s + Number(p.initial_capital || 0), 0))}</small>
        </div>
        <div className="panel status-card">
          <div className="status-heading"><span>NET P&amp;L</span><span className={`status-dot ${totalPnl >= 0 ? "up" : "down"}`} /></div>
          <strong style={{ color: totalPnl >= 0 ? "#12b886" : "#fa5252" }}>{money(totalPnl)}</strong>
          <small>After simulated fees and slippage</small>
        </div>
        <div className="panel status-card">
          <div className="status-heading"><span>BENCHMARK</span><span className="status-dot" /></div>
          <strong>{benchmark?.available ? `${money(benchmark.net_return_pct)}%` : "—"}</strong>
          <small>{benchmark?.available ? `Buy & hold · fees ${money(benchmark.fees)}` : benchmark?.reason ?? "waiting for bot start"}</small>
        </div>
      </section>

      <section className="panel" style={{ padding: 16, marginBottom: 16 }}>
        <div className="experiment-list-head">
          <div>
            <h2 style={{ fontSize: 14, margin: 0 }}>Competition agents</h2>
            <p className="experiment-hint" style={{ margin: "4px 0 0" }}>
              Every order, fill and closed trade carries its bot id. Start-all and stop-all are scoped to {SYMBOL} / {TIMEFRAME}.
            </p>
          </div>
          <div className="experiment-buttons" style={{ margin: 0 }}>
            <button onClick={() => act(`/api/v1/trading/bots/start-all-demo?symbol=${SYMBOL}&timeframe=${TIMEFRAME}`, "Start all")}>Start all</button>
            <button className="secondary" onClick={() => act(`/api/v1/trading/bots/stop-all?symbol=${SYMBOL}&timeframe=${TIMEFRAME}`, "Stop all")}>Stop all</button>
            <button className="secondary" onClick={() => act("/api/v1/trading/intelligence/run?asset=BTC", "Intelligence run")}>Run intelligence</button>
            <a className="secondary" style={{ padding: "9px 13px", border: "1px solid #2b3848", borderRadius: 3, color: "#9fadc0", textDecoration: "none", font: "600 10px 'IBM Plex Mono'" }} href={`/api/v1/trading/events/export?symbol=${SYMBOL}`}>
              Export JSONL
            </a>
          </div>
        </div>
        <div className="experiment-table-wrap">
          <table className="data-table">
            <thead>
              <tr><th>Bot</th><th>Strategy</th><th>Status</th><th>Health</th><th>Capital</th><th>Equity</th><th>Net P&amp;L</th><th>Return</th><th>Fees</th><th>Open</th><th>Controls</th></tr>
            </thead>
            <tbody>
              {perf.map((p) => (
                <tr key={p.bot_id}>
                  <td>{p.bot_id}</td>
                  <td>{p.strategy_name}<small>v{p.strategy_version ?? "—"}</small></td>
                  <td><span className="status-pill">{p.status}</span></td>
                  <td>{p.health ?? "—"}</td>
                  <td>{money(p.initial_capital)}</td>
                  <td>{money(p.equity)}</td>
                  <td style={{ color: Number(p.net_pnl) >= 0 ? "#12b886" : "#fa5252" }}>{money(p.net_pnl)}</td>
                  <td>{money(p.return_pct)}%</td>
                  <td>{money(p.fees)}</td>
                  <td>{p.open_positions}</td>
                  <td>
                    <div className="experiment-buttons" style={{ margin: 0 }}>
                      <button className="secondary" onClick={() => act(`/api/v1/trading/bots/${p.bot_id}/start`, "Start")}>Start</button>
                      <button className="secondary" onClick={() => act(`/api/v1/trading/bots/${p.bot_id}/stop`, "Stop")}>Stop</button>
                      <button className="danger" onClick={() => act(`/api/v1/trading/bots/${p.bot_id}/emergency-stop`, "Emergency stop")}>Emergency</button>
                      <button className="secondary" onClick={() => setSelectedBot(p.bot_id)}>Inspect</button>
                    </div>
                  </td>
                </tr>
              ))}
              {!perf.length && <tr><td colSpan={11} className="empty-row">No agents for {SYMBOL} / {TIMEFRAME}. Create one below.</td></tr>}
            </tbody>
          </table>
        </div>
      </section>

      <section className="panel" style={{ padding: 16, marginBottom: 16 }}>
        <h2 style={{ fontSize: 14, margin: 0 }}>Buy &amp; hold benchmark</h2>
        <p className="experiment-hint">{benchmark?.note ?? "Computed from observed Nobitex candles; it never places an order."}</p>
        {benchmark?.available ? (
          <div className="status-grid" style={{ marginBottom: 0 }}>
            <div><span className="eyebrow">START CAPITAL</span><strong style={{ display: "block", marginTop: 6 }}>{money(benchmark.initial_capital)}</strong></div>
            <div><span className="eyebrow">FINAL EQUITY</span><strong style={{ display: "block", marginTop: 6 }}>{money(benchmark.final_equity)}</strong></div>
            <div><span className="eyebrow">NET RETURN</span><strong style={{ display: "block", marginTop: 6 }}>{money(benchmark.net_return_pct)}%</strong></div>
            <div><span className="eyebrow">FEES / ORDERS</span><strong style={{ display: "block", marginTop: 6 }}>{money(benchmark.fees)} / {benchmark.orders_placed}</strong></div>
          </div>
        ) : (
          <p className="experiment-hint warning">{benchmark?.reason ?? "Benchmark becomes available once an agent has started."}</p>
        )}
      </section>

      <section className="panel" style={{ padding: 16, marginBottom: 16 }}>
        <h2 style={{ fontSize: 14, margin: 0 }}>Recent decisions</h2>
        <p className="experiment-hint">One evaluation per closed candle. Includes candle identity, features, reason and intelligence consumed.</p>
        <div className="experiment-table-wrap">
          <table className="data-table">
            <thead><tr><th>Time</th><th>Bot</th><th>Candle</th><th>Decision</th><th>Reason</th><th>Equity</th></tr></thead>
            <tbody>
              {decisions.map((e) => {
                const payload = parsePayload(e.payload);
                const candle = (payload?.candle ?? {}) as Record<string, unknown>;
                const decision = (payload?.decision ?? {}) as Record<string, unknown>;
                return (
                  <tr key={e.id}>
                    <td>{new Date(e.timestamp).toLocaleTimeString()}</td>
                    <td>{e.bot_id}</td>
                    <td>{typeof candle.open_time === "string" ? new Date(candle.open_time).toLocaleString() : "—"}<small>close {String(candle.close ?? "—")}</small></td>
                    <td>{String(decision.side ?? decision.kind ?? "HOLD")}</td>
                    <td style={{ maxWidth: 360 }}>{String(decision.reason ?? "—")}</td>
                    <td>{String(payload?.equity ?? "—")}</td>
                  </tr>
                );
              })}
              {!decisions.length && <tr><td colSpan={6} className="empty-row">No evaluations yet.</td></tr>}
            </tbody>
          </table>
        </div>
      </section>

      <section className="panel" style={{ padding: 16, marginBottom: 16 }}>
        <h2 style={{ fontSize: 14, margin: 0 }}>Positions</h2>
        <p className="experiment-hint">Open and completed trades, net of simulated entry and exit fees.</p>
        <div className="experiment-table-wrap">
          <table className="data-table">
            <thead><tr><th>Bot</th><th>State</th><th>Qty</th><th>Entry</th><th>Exit</th><th>Gross</th><th>Fees</th><th>Net</th><th>Reason</th></tr></thead>
            <tbody>
              {scopedPositions.slice(0, 40).map((p) => (
                <tr key={p.id}>
                  <td>{p.bot_id}</td>
                  <td>{p.closed_at ? "CLOSED" : "OPEN"}</td>
                  <td>{p.quantity}</td>
                  <td>{money(p.avg_entry_price)}</td>
                  <td>{money(p.exit_price)}</td>
                  <td>{money(p.gross_pnl)}</td>
                  <td>{money(Number(p.entry_fee ?? 0) + Number(p.exit_fee ?? 0))}</td>
                  <td style={{ color: Number(p.net_pnl ?? p.realized_pnl) >= 0 ? "#12b886" : "#fa5252" }}>{money(p.net_pnl ?? p.realized_pnl)}</td>
                  <td>{p.exit_reason ?? "—"}</td>
                </tr>
              ))}
              {!scopedPositions.length && <tr><td colSpan={9} className="empty-row">No positions.</td></tr>}
            </tbody>
          </table>
        </div>
      </section>

      <section className="panel" style={{ padding: 16, marginBottom: 16 }}>
        <h2 style={{ fontSize: 14, margin: 0 }}>Orders</h2>
        <p className="experiment-hint">Simulated market and limit orders. Resting orders can be canceled; expiry and partial fills are recorded.</p>
        <div className="experiment-table-wrap">
          <table className="data-table">
            <thead><tr><th>Bot</th><th>Side</th><th>Type</th><th>Filled / Qty</th><th>Avg fill</th><th>Fee</th><th>Role</th><th>Slip</th><th>Status</th><th></th></tr></thead>
            <tbody>
              {scopedOrders.slice(0, 40).map((o) => (
                <tr key={o.id}>
                  <td>{o.bot_id}</td>
                  <td>{o.side}</td>
                  <td>{o.order_type ?? "MARKET"}</td>
                  <td>{o.filled_quantity ?? "0"} / {o.quantity}</td>
                  <td>{money(o.avg_fill_price)}</td>
                  <td>{money(o.fee)}</td>
                  <td>{o.fee_role ?? "—"}</td>
                  <td>{money(o.slippage)}</td>
                  <td>{o.status}</td>
                  <td>{["SUBMITTED", "PARTIALLY_FILLED"].includes(o.status) && <button className="danger" onClick={() => cancelOrder(o)}>Cancel</button>}</td>
                </tr>
              ))}
              {!scopedOrders.length && <tr><td colSpan={10} className="empty-row">No orders.</td></tr>}
            </tbody>
          </table>
        </div>
      </section>

      <section className="panel" style={{ padding: 16, marginBottom: 16 }}>
        <h2 style={{ fontSize: 14, margin: 0 }}>Trade &amp; risk events</h2>
        <div className="experiment-table-wrap">
          <table className="data-table">
            <thead><tr><th>Time</th><th>Bot</th><th>Event</th><th>Detail</th></tr></thead>
            <tbody>
              {runs.map((e) => {
                const payload = parsePayload(e.payload);
                const detail =
                  e.event_type === "TRADE_CLOSED"
                    ? `net ${String(payload?.net_pnl ?? "—")} · ${String(payload?.exit_reason ?? "")}`
                    : String(payload?.reason ?? payload?.note ?? payload?.error ?? "—");
                return (
                  <tr key={e.id}><td>{new Date(e.timestamp).toLocaleTimeString()}</td><td>{e.bot_id}</td><td>{e.event_type}</td><td>{detail}</td></tr>
                );
              })}
              {!runs.length && <tr><td colSpan={4} className="empty-row">No trade or risk events yet.</td></tr>}
            </tbody>
          </table>
        </div>
      </section>

      <section className="panel" style={{ padding: 16, marginBottom: 16 }}>
        <h2 style={{ fontSize: 14, margin: 0 }}>Intelligence (advisory only)</h2>
        <p className="experiment-hint">Persisted observations with source and timestamps. They cannot place orders or bypass risk.</p>
        {intel.slice().reverse().map((i) => (
          <div key={`${i.agent_id}-${i.fingerprint ?? i.observed_at}`} style={{ borderTop: "1px solid #182230", padding: "10px 0", fontSize: 12 }}>
            <strong>{i.agent_id}</strong>{" "}
            <span className="status-pill">{i.sentiment} / {i.confidence}</span>{" "}
            <span style={{ color: "#6b7a8e" }}>{i.data_freshness ?? "unknown"}</span>
            <div style={{ marginTop: 4 }}>
              {i.source_url ? <a href={i.source_url} target="_blank" rel="noreferrer" style={{ color: "#4dabf7" }}>{String(i.findings.title ?? i.source_url)}</a> : String(i.findings.title ?? "No headline")}
            </div>
            <div style={{ color: "#5d6a7e", marginTop: 4 }}>
              published {i.published_at ? new Date(i.published_at).toLocaleString() : "unavailable"} · observed {new Date(i.observed_at).toLocaleString()} · source {i.source}
            </div>
          </div>
        ))}
        {!intel.length && <p className="experiment-hint">No observations yet. Use “Run intelligence”.</p>}
      </section>

      {status && (
        <section className="panel" style={{ padding: 16, marginBottom: 16 }}>
          <h2 style={{ fontSize: 14, margin: 0 }}>Inspector · {selectedBot}</h2>
          <pre style={{ fontSize: 11, overflow: "auto", color: "#aeb9c8" }}>{JSON.stringify(status, null, 2)}</pre>
        </section>
      )}

      <section className="panel" style={{ padding: 16 }}>
        <h2 style={{ fontSize: 14, margin: 0 }}>Create a DEMO agent</h2>
        <p className="experiment-hint">Prefer the documented seed command for the three competition agents; this form is for additional experiments.</p>
        <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
          <input value={form.account_id} onChange={(e) => setForm({ ...form, account_id: e.target.value })} placeholder="account" />
          <input value={form.initial_capital} onChange={(e) => setForm({ ...form, initial_capital: e.target.value })} placeholder="capital" />
          <select value={form.strategy_name} onChange={(e) => setForm({ ...form, strategy_name: e.target.value })}>
            {(strategies.length ? strategies : ["donchian_breakout", "ma_trend", "mean_reversion"]).map((s) => <option key={s}>{s}</option>)}
          </select>
          <button onClick={createBot}>Create DEMO bot</button>
        </div>
      </section>
    </main>
  );
}
