import { NavLink, Route, Routes } from "react-router-dom";

import { Dashboard } from "./pages/Dashboard";
import { Trading } from "./pages/Trading";
import { ExperimentCompare } from "./pages/ExperimentCompare";
import { ExperimentDetail } from "./pages/ExperimentDetail";
import { Experiments } from "./pages/Experiments";
import { Hypotheses } from "./pages/Hypotheses";
import { Validation } from "./pages/Validation";

export default function App() {
  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="brand">
          <span className="brand-icon">BQ</span>
          <div>
            <strong>BTC QUANT</strong>
            <span>RESEARCH TERMINAL</span>
          </div>
        </div>
        <nav aria-label="Primary navigation">
          <span className="nav-label">WORKSPACE</span>
          <NavLink
            to="/"
            end
            className={({ isActive }) => `nav-button${isActive ? " selected" : ""}`}
          >
            <i>◈</i>
            <span>Market overview</span>
          </NavLink>
          <NavLink
            to="/trading"
            className={({ isActive }) => `nav-button${isActive ? " selected" : ""}`}
          >
            <i>₿</i>
            <span>Trading</span>
          </NavLink>
          <NavLink
            to="/experiments"
            className={({ isActive }) => `nav-button${isActive ? " selected" : ""}`}
          >
            <i>⚗</i>
            <span>Experiments</span>
          </NavLink>
          <NavLink
            to="/validation"
            className={({ isActive }) => `nav-button${isActive ? " selected" : ""}`}
          >
            <i>◷</i>
            <span>Validation</span>
          </NavLink>
          <NavLink
            to="/hypotheses"
            className={({ isActive }) => `nav-button${isActive ? " selected" : ""}`}
          >
            <i>◇</i>
            <span>Hypotheses</span>
          </NavLink>
        </nav>
        <div className="sidebar-footer">
          <span className="pulse" />
          LOCAL RESEARCH
          <small>NO LIVE EXECUTION</small>
        </div>
      </aside>
      <div className="workspace-host">
        <Routes>
          <Route path="/" element={<Dashboard />} />
          <Route path="/trading" element={<Trading />} />
          <Route path="/experiments" element={<Experiments />} />
          <Route path="/experiments/compare" element={<ExperimentCompare />} />
          <Route path="/experiments/:id" element={<ExperimentDetail />} />
          <Route path="/validation" element={<Validation />} />
          <Route path="/hypotheses" element={<Hypotheses />} />
        </Routes>
      </div>
    </div>
  );
}
