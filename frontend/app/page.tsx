"use client";

import { useCallback, useEffect, useState } from "react";
import Dashboard from "./components/Dashboard";
import Intake from "./components/Intake";
import ModelTrust from "./components/ModelTrust";
import Portfolio from "./components/Portfolio";
import type { Report } from "./lib/api";
import { api } from "./lib/api";

type View = "appraise" | "portfolio" | "trust";
type Health = { database: string; gemini_key_set: boolean; llm_mode: string; extractors: string[]; model: { ready: boolean; version?: string; error?: string } };

export default function Home() {
  const [view, setView] = useState<View>("appraise");
  const [report, setReport] = useState<Report | null>(null);
  const [health, setHealth] = useState<Health | null>(null);
  const [healthErr, setHealthErr] = useState("");
  const [openErr, setOpenErr] = useState("");

  const checkHealth = useCallback(() => {
    api<Health>("/api/health").then((h) => { setHealth(h); setHealthErr(""); }).catch((e) => setHealthErr(e.message));
  }, []);
  useEffect(() => { checkHealth(); }, [checkHealth]);

  const open = async (id: number) => {
    setOpenErr("");
    try {
      setReport(await api<Report>(`/api/appraisals/${id}/report`));
      setView("appraise");
      window.scrollTo({ top: 0, behavior: "smooth" });
    } catch (e) {
      setOpenErr(e instanceof Error ? e.message : "Could not open appraisal");
    }
  };

  const gemini = !!health && health.extractors.includes("gemini");

  return (
    <main>
      <header className="topbar no-print">
        <div className="shell topbar-inner">
          <button className="brand" onClick={() => { setView("appraise"); setReport(null); }}>
            <span className="brand-mark">⚡</span>
            <span>volt<span className="brand-light">value</span><small>EV BATTERY INTELLIGENCE</small></span>
          </button>
          <nav>
            {([["appraise", report ? "Appraisal" : "New appraisal"], ["portfolio", "Portfolio"], ["trust", "Model & trust"]] as [View, string][]).map(([v, t]) => (
              <button key={v} className={view === v ? "nav-active" : ""} onClick={() => setView(v)}>{t}</button>
            ))}
          </nav>
          <div className="status" title={healthErr || (health ? `Model ${health.model.version || "not ready"} · extractors: ${health.extractors.join(", ")}` : "")}>
            <span className={`dot ${healthErr || (health && !health.model.ready) ? "bad" : health ? "good" : ""}`} />
            {healthErr ? "API offline" : !health ? "Connecting…" : health.model.ready ? `Live · ${gemini ? "Parser + Gemini" : "Parser only"}` : "Model not trained"}
          </div>
          <div className="tekion-brand"><img src="/tekion_logo.png" alt="Tekion" /></div>
        </div>
      </header>

      {view === "appraise" && !report && (
        <section className="hero no-print">
          <div className="shell">
            <div className="eyebrow">USED-EV TRADE-IN · BATTERY HEALTH &amp; VALUATION</div>
            <h1>Turn battery uncertainty into<br /><em>a number a dealer can price on.</em></h1>
            <p>Upload the diagnostic report and service history. VoltValue extracts evidence-backed battery data, estimates a calibrated State-of-Health range, and builds a fully itemised trade-in offer — in seconds.</p>
          </div>
        </section>
      )}

      <div className="shell content">
        {healthErr && <div className="alert critical">The VoltValue API is not reachable. Start it with <code>uvicorn app.main:app --port 8000</code> in <code>backend/</code>. <button className="link" onClick={checkHealth}>Retry</button></div>}
        {health && !health.model.ready && <div className="alert warning">The SoH model is not trained yet. Run <code>python -m ml.train</code> from the project root. ({health.model.error})</div>}
        {openErr && <div className="alert critical">{openErr}</div>}
        {view === "appraise" && (report
          ? <Dashboard report={report} onChange={setReport} onNew={() => setReport(null)} />
          : <Intake onDone={(r) => { setReport(r); window.scrollTo({ top: 0, behavior: "smooth" }); }} gemini={gemini} />)}
        {view === "portfolio" && <Portfolio onOpen={open} />}
        {view === "trust" && <ModelTrust />}
        <footer className="no-print">
          <span>VOLT<span>VALUE</span> · EV BATTERY INTELLIGENCE</span>
          <span>Estimates come from a model trained on synthetic data · prototype pricing assumptions</span>
        </footer>
      </div>
    </main>
  );
}
