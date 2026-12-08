
"use client";

import { ChangeEvent, useEffect, useMemo, useState } from "react";

type Profile = {
  model: string | null;
  battery_chemistry: string | null;
  battery_capacity_kwh: number | null;
  registration_year: number | null;
  registration_month: number | null;
  odometer_km: number | null;
  dc_fast_charge_pct: number | null;
  charging_sessions_total: number | null;
  climate: string | null;
  measured_soh_pct: number | null;
  faults: {
    code?: string | null;
    description?: string | null;
    category: string;
  }[];
  base_value_inr: number | null;
  battery_events: string[];
};

type Estimate = {
  soh_p10: number;
  soh_p50: number;
  soh_p90: number;
  confidence: string;
  drivers: {
    feature?: string;
    name?: string;
    impact?: number;
    direction?: string;
    value?: unknown;
  }[];
  model_version: string;
  synthetic_model_warning?: string;
};

type Pricing = {
  currency: string;
  base_value_inr: number;
  replacement_pack_cost_inr: number;
  soh_gap_pct: number;
  degradation_discount_inr: number;
  uncertainty_reserve_inr: number;
  total_battery_adjustment_inr: number;
  offer_inr: number;
  grade: string;
  risk_flags: string[];
  formula: string;
  pricing_config_version: string;
};

type Result = {
  appraisal_id: number;
  document_id: number;
  status: string;
  extraction_mode: string;
  profile: Profile;
  estimate: Estimate;
  pricing: Pricing;
  message: string;
};

type Saved = {
  id: number;
  label: string | null;
  status: string;
  profile: Profile;
  prediction?: {
    soh_p10: number;
    soh_p50: number;
    soh_p90: number;
    grade: string;
    offer_inr: number;
    drivers: unknown[];
    flags: string[];
    model_version: string;
  } | null;
};

const API = "";

const emptyProfile: Profile = {
  model: null,
  battery_chemistry: null,
  battery_capacity_kwh: null,
  registration_year: null,
  registration_month: null,
  odometer_km: null,
  dc_fast_charge_pct: null,
  charging_sessions_total: null,
  climate: null,
  measured_soh_pct: null,
  faults: [],
  base_value_inr: null,
  battery_events: [],
};

const money = (v?: number | null) =>
  v == null
    ? "—"
    : new Intl.NumberFormat("en-IN", {
        style: "currency",
        currency: "INR",
        maximumFractionDigits: 0,
      }).format(v);

const pct = (v?: number | null) =>
  v == null ? "—" : `${v.toFixed(1)}%`;

export default function Home() {
  const [file, setFile] = useState<File | null>(null);
  const [kind, setKind] = useState("diagnostic");
  const [label, setLabel] = useState("");
  const [baseValue, setBaseValue] = useState("");
  const [batteryCapacity, setBatteryCapacity] = useState("");

  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [result, setResult] = useState<Result | null>(null);
  const [profile, setProfile] = useState<Profile>(emptyProfile);
  const [estimate, setEstimate] = useState<Estimate | null>(null);
  const [pricing, setPricing] = useState<Pricing | null>(null);
  const [saved, setSaved] = useState<Saved[]>([]);
  const [selected, setSelected] = useState<number[]>([]);
  const [tab, setTab] = useState<"appraise" | "compare">("appraise");

  const load = async () => {
    try {
      const rows = await fetch(`${API}/appraisals`);

      if (rows.ok) {
        setSaved(await rows.json());
      }
    } catch {
      // Saved appraisal history remains unchanged if the API is unavailable.
    }
  };

  useEffect(() => {
    load();
  }, []);

  const runAppraisal = async () => {
    if (!file) {
      setError("Choose a diagnostic or service-history PDF first.");
      return;
    }

    // Validate manual battery capacity if the user entered it.
    let capacity: number | null = null;

    if (batteryCapacity.trim() !== "") {
      capacity = Number(batteryCapacity);

      if (!Number.isFinite(capacity) || capacity <= 0) {
        setError(
          "Enter a valid battery capacity greater than zero."
        );
        return;
      }
    }

    // Validate base vehicle value if entered.
    if (baseValue.trim() !== "") {
      const value = Number(baseValue);

      if (!Number.isFinite(value) || value < 0) {
        setError("Enter a valid base vehicle value.");
        return;
      }
    }

    setBusy(true);
    setError("");
    setResult(null);

    const form = new FormData();

    form.append("file", file);
    form.append("kind", kind);

    if (label.trim()) {
      form.append("label", label.trim());
    }

    if (baseValue.trim() !== "") {
      form.append("base_value_inr", baseValue.trim());
    }

    if (capacity !== null) {
      form.append("battery_capacity_kwh", String(capacity));
    }

    try {
      const res = await fetch(`${API}/api/appraise`, {
        method: "POST",
        body: form,
      });

      const body = await res.json();

      if (!res.ok) {
        throw new Error(
          body.detail || body.message || `Request failed (${res.status})`
        );
      }

      setResult(body);
      setProfile(body.profile);
      setEstimate(body.estimate);
      setPricing(body.pricing);

      setBatteryCapacity("");

      await load();
    } catch (e) {
      setError(
        e instanceof Error
          ? e.message
          : "Appraisal failed. Check the backend logs."
      );
    } finally {
      setBusy(false);
    }
  };

  const update = (key: keyof Profile, value: string) => {
    setProfile((p) => ({
      ...p,
      [key]:
        value === ""
          ? null
          : [
              "battery_capacity_kwh",
              "registration_year",
              "registration_month",
              "odometer_km",
              "dc_fast_charge_pct",
              "charging_sessions_total",
              "measured_soh_pct",
              "base_value_inr",
            ].includes(key)
          ? Number(value)
          : value,
    }));
  };

  const recalculate = async () => {
    setBusy(true);
    setError("");

    try {
      const er = await fetch(`${API}/estimate`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(profile),
      });

      const est = await er.json();

      if (!er.ok) {
        throw new Error(est.detail || "Could not estimate SoH");
      }

      const pr = await fetch(`${API}/api/reprice`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          profile,
          estimate: est,
        }),
      });

      const price = await pr.json();

      if (!pr.ok) {
        throw new Error(
          price.detail || "Could not calculate revised offer"
        );
      }

      setEstimate(est);
      setPricing(price);
    } catch (e) {
      setError(
        e instanceof Error ? e.message : "Recalculation failed"
      );
    } finally {
      setBusy(false);
    }
  };

  const comparison = useMemo(
    () => saved.filter((x) => selected.includes(x.id)),
    [saved, selected]
  );

  const onFile = (e: ChangeEvent<HTMLInputElement>) => {
    setFile(e.target.files?.[0] || null);
  };

  return (
    <main className="min-h-screen">
      <header className="topbar no-print">
        <div className="shell topbar-inner">
          <a className="brand" href="#top">
            <span className="brand-mark">V</span>
            <span>
              volt<span className="brand-light">value</span>
              <small>BATTERY INTELLIGENCE</small>
            </span>
          </a>

          <nav>
            <button
              className={tab === "appraise" ? "nav-active" : ""}
              onClick={() => setTab("appraise")}
            >
              New appraisal
            </button>

            <button
              className={tab === "compare" ? "nav-active" : ""}
              onClick={() => setTab("compare")}
            >
              Compare appraisals
            </button>
          </nav>

          <div className="tekion-brand">
            <img src="/tekion_logo.png" alt="TEKION" />
          </div>
        </div>
      </header>

      <section className="hero" id="top">
        <div className="shell hero-inner">
          <div>
            <div className="eyebrow">
              USED EV · BATTERY HEALTH & VALUATION
            </div>

            <h1>
              Know the battery.
              <br />
              <em>Know the value.</em>
            </h1>

            <p>
              Turn diagnostic reports and service records into a
              transparent battery health assessment and trade-in estimate.
            </p>
          </div>
        </div>
      </section>

      <div className="shell content">
        {tab === "appraise" ? (
          <>
            <section className="section-head">
              <div>
                <div className="eyebrow">WORKSPACE / NEW</div>
                <h2>Start an appraisal</h2>
                <p>
                  Upload a PDF. VoltValue extracts the profile, estimates
                  SoH and calculates an indicative offer.
                </p>
              </div>
            </section>

            <section className="upload-grid no-print">
              <div className="panel upload-panel">
                <label className="field-label">
                  Diagnostic or service-history PDF
                </label>

                <label className="dropzone">
                  <input
                    type="file"
                    accept="application/pdf,.pdf"
                    onChange={onFile}
                  />

                  <span className="upload-icon">↑</span>

                  <b>
                    {file
                      ? file.name
                      : "Drop your PDF here or browse"}
                  </b>

                  <small>
                    {file
                      ? `${(file.size / 1024 / 1024).toFixed(2)} MB · PDF selected`
                      : "PDF only · Maximum 20 MB"}
                  </small>
                </label>

                <div className="form-row">
                  <label>
                    Document type
                    <select
                      value={kind}
                      onChange={(e) => setKind(e.target.value)}
                    >
                      <option value="diagnostic">
                        Diagnostic report
                      </option>
                      <option value="service_history">
                        Service history
                      </option>
                      <option value="other">Other</option>
                    </select>
                  </label>

                  <label>
                    Vehicle / appraisal label
                    <input
                      value={label}
                      onChange={(e) => setLabel(e.target.value)}
                      placeholder="e.g. Nexon EV · MH12AB1234"
                    />
                  </label>
                </div>

                <label className="field-label">
                  Base vehicle value{" "}
                  <span>(INR, optional if present in report)</span>
                </label>

                <input
                  className="wide-input"
                  type="number"
                  min="0"
                  value={baseValue}
                  onChange={(e) => setBaseValue(e.target.value)}
                  placeholder="e.g. 850000"
                />

                <label className="field-label">
                  Battery pack capacity{" "}
                  <span>(kWh, optional if present in report)</span>
                </label>

                <input
                  className="wide-input"
                  type="number"
                  min="0.1"
                  step="0.1"
                  value={batteryCapacity}
                  onChange={(e) => setBatteryCapacity(e.target.value)}
                  placeholder="e.g. 40.5"
                />

                <button
                  className="primary-btn"
                  disabled={busy || !file}
                  onClick={runAppraisal}
                >
                  {busy ? (
                    <>
                      <span className="spinner" />
                      Processing report…
                    </>
                  ) : (
                    "Run battery appraisal →"
                  )}
                </button>
              </div>

              <aside className="panel process-panel">
                <div className="eyebrow">HOW IT WORKS</div>

                <h3>From document to decision.</h3>

                <ol>
                  <li>
                    <span>1</span>
                    <div>
                      <b>Document extraction</b>
                      <small>
                        PyMuPDF for text PDFs; Gemini reads scanned PDFs.
                      </small>
                    </div>
                  </li>

                  <li>
                    <span>2</span>
                    <div>
                      <b>Profile validation</b>
                      <small>
                        Fields are checked against the shared battery schema.
                      </small>
                    </div>
                  </li>

                  <li>
                    <span>3</span>
                    <div>
                      <b>Battery estimation</b>
                      <small>
                        Quantile model returns P10, P50 and P90 SoH.
                      </small>
                    </div>
                  </li>

                  <li>
                    <span>4</span>
                    <div>
                      <b>Trade-in valuation</b>
                      <small>
                        Transparent battery adjustment and risk flags.
                      </small>
                    </div>
                  </li>
                </ol>
              </aside>
            </section>

            {error && (
              <div className="error-banner no-print">{error}</div>
            )}

            {result && estimate && pricing && (
              <>
                <section className="section-head result-heading">
                  <div>

                    <h2>Battery assessment</h2>
                  </div>

                  <button
                    className="outline-btn no-print"
                    onClick={() => window.print()}
                  >
                    ↓ Print / Save PDF
                  </button>
                </section>

                <section className="result-grid">
                  <div className="panel soh-card">
                    <div className="card-kicker">
                      ESTIMATED STATE OF HEALTH
                    </div>

                    <div className="soh-number">
                      {pct(estimate.soh_p50)}
                      <span> P50</span>
                    </div>

                    <div className="range-track">
                      <div className="range-fill" />
                    </div>

                    <div className="range-labels">
                      <span>P10 · {pct(estimate.soh_p10)}</span>
                      <span>P90 · {pct(estimate.soh_p90)}</span>
                    </div>

                    <div className="confidence-row">
                      <span>Model confidence</span>
                      <b>{estimate.confidence}</b>
                    </div>

                    <div className="confidence-row">
                      <span>Battery grade</span>
                      <b className={`grade grade-${pricing.grade.toLowerCase()}`}>
                        {pricing.grade}
                      </b>
                    </div>

                    <small className="model-warning">
                      {estimate.synthetic_model_warning ||
                        "Model trained on synthetic fleet data; validate with real-world battery records."}
                    </small>
                  </div>

                  <div className="panel offer-card">
                    <div className="card-kicker">
                      INDICATIVE TRADE-IN OFFER
                    </div>

                    <div className="offer-number">
                      {money(pricing.offer_inr)}
                    </div>

                    <div className="offer-sub">
                      After estimated battery adjustment
                    </div>

                    <div className="price-lines">
                      <div>
                        <span>Base vehicle value</span>
                        <b>{money(pricing.base_value_inr)}</b>
                      </div>

                      <div>
                        <span>Degradation discount</span>
                        <b>− {money(pricing.degradation_discount_inr)}</b>
                      </div>

                      <div>
                        <span>Uncertainty reserve</span>
                        <b>− {money(pricing.uncertainty_reserve_inr)}</b>
                      </div>

                      <div className="price-total">
                        <span>Battery adjustment</span>
                        <b>{money(pricing.total_battery_adjustment_inr)}</b>
                      </div>
                    </div>
                  </div>
                </section>

                <section className="panel editor-panel no-print">
                  <div className="panel-title">
                    <div>
                      <div className="eyebrow">HUMAN REVIEW</div>
                      <h3>Review extracted battery profile</h3>
                    </div>

                    <button
                      className="primary-btn compact"
                      onClick={recalculate}
                      disabled={busy}
                    >
                      {busy
                        ? "Recalculating…"
                        : "Recalculate from edited profile →"}
                    </button>
                  </div>

                  <div className="profile-grid">
                    <label>
                      Vehicle model
                      <select
                        value={profile.model || ""}
                        onChange={(e) => update("model", e.target.value)}
                      >
                        <option value="">Not stated</option>
                        {[
                          "nexon",
                          "zs",
                          "kona",
                          "tiago",
                          "comet",
                          "atto3",
                          "other",
                        ].map((x) => (
                          <option key={x} value={x}>
                            {x.toUpperCase()}
                          </option>
                        ))}
                      </select>
                    </label>

                    <label>
                      Battery chemistry
                      <select
                        value={profile.battery_chemistry || ""}
                        onChange={(e) =>
                          update("battery_chemistry", e.target.value)
                        }
                      >
                        <option value="">Not stated</option>
                        {["LFP", "NMC", "NCA", "OTHER"].map((x) => (
                          <option key={x}>{x}</option>
                        ))}
                      </select>
                    </label>

                    <label>
                      Pack capacity (kWh)
                      <input
                        type="number"
                        min="0.1"
                        step="0.1"
                        value={profile.battery_capacity_kwh ?? ""}
                        onChange={(e) =>
                          update("battery_capacity_kwh", e.target.value)
                        }
                      />
                    </label>

                    <label>
                      Registration year
                      <input
                        type="number"
                        value={profile.registration_year ?? ""}
                        onChange={(e) =>
                          update("registration_year", e.target.value)
                        }
                      />
                    </label>

                    <label>
                      Odometer (km)
                      <input
                        type="number"
                        value={profile.odometer_km ?? ""}
                        onChange={(e) =>
                          update("odometer_km", e.target.value)
                        }
                      />
                    </label>

                    <label>
                      DC fast-charge share (%)
                      <input
                        type="number"
                        min="0"
                        max="100"
                        value={profile.dc_fast_charge_pct ?? ""}
                        onChange={(e) =>
                          update("dc_fast_charge_pct", e.target.value)
                        }
                      />
                    </label>

                    <label>
                      Climate
                      <select
                        value={profile.climate || ""}
                        onChange={(e) => update("climate", e.target.value)}
                      >
                        <option value="">Not stated</option>
                        {["hot", "moderate", "cool"].map((x) => (
                          <option key={x}>{x}</option>
                        ))}
                      </select>
                    </label>

                    <label>
                      Measured SoH (%)
                      <input
                        type="number"
                        min="30"
                        max="100"
                        value={profile.measured_soh_pct ?? ""}
                        onChange={(e) =>
                          update("measured_soh_pct", e.target.value)
                        }
                      />
                    </label>

                    <label>
                      Base vehicle value (₹)
                      <input
                        type="number"
                        min="0"
                        value={profile.base_value_inr ?? ""}
                        onChange={(e) =>
                          update("base_value_inr", e.target.value)
                        }
                      />
                    </label>
                  </div>

                  <div className="fault-list">
                    <b>Detected fault codes</b>

                    {profile.faults.length ? (
                      profile.faults.map((f, i) => (
                        <span key={i} className="fault-chip">
                          {f.code || "Fault"} · {f.category}
                        </span>
                      ))
                    ) : (
                      <span className="muted">
                        No fault codes extracted.
                      </span>
                    )}
                  </div>
                </section>

                <section className="detail-grid">
                  <div className="panel">
                    <div className="eyebrow">MODEL EXPLANATION</div>
                    <h3>Key estimation drivers</h3>

                    {estimate.drivers?.length ? (
                      estimate.drivers.slice(0, 5).map((d, i) => (
                        <div className="driver-row" key={i}>
                          <span>
                            {d.feature || d.name || `Factor ${i + 1}`}
                          </span>
                          <b>
                            {d.direction ||
                              (typeof d.impact === "number"
                                ? d.impact >= 0
                                  ? "↑"
                                  : "↓"
                                : "—")}
                          </b>
                        </div>
                      ))
                    ) : (
                      <p className="muted">
                        No driver explanation returned by the model.
                      </p>
                    )}
                  </div>

                  <div className="panel">
                    <div className="eyebrow">RISK REVIEW</div>
                    <h3>Flags to investigate</h3>

                    {pricing.risk_flags.length ? (
                      pricing.risk_flags.map((f, i) => (
                        <div className="risk-row" key={i}>
                          <span>!</span>
                          {f}
                        </div>
                      ))
                    ) : (
                      <p className="muted">No risk flags returned.</p>
                    )}
                  </div>
                </section>
              </>
            )}
          </>
        ) : (
          <>
            <section className="section-head">
              <div>
                <div className="eyebrow">WORKSPACE / COMPARISON</div>
                <h2>Compare appraisals</h2>
                <p>
                  Select up to two saved appraisals to compare battery
                  condition and indicative offers.
                </p>
              </div>

              <button className="outline-btn" onClick={load}>
                ↻ Refresh
              </button>
            </section>

            <div className="compare-layout">
              <div className="panel saved-panel">
                <h3>
                  Saved appraisals <span>{saved.length}</span>
                </h3>

                {saved.length === 0 && (
                  <p className="muted">
                    No saved appraisals yet. Run an appraisal first.
                  </p>
                )}

                {saved.map((row) => (
                  <label className="saved-row" key={row.id}>
                    <input
                      type="checkbox"
                      checked={selected.includes(row.id)}
                      disabled={
                        !selected.includes(row.id) && selected.length >= 2
                      }
                      onChange={(e) =>
                        setSelected((s) =>
                          e.target.checked
                            ? [...s, row.id]
                            : s.filter((id) => id !== row.id)
                        )
                      }
                    />

                    <span>
                      <b>
                        #{row.id} · {row.label || "EV appraisal"}
                      </b>
                      <small>
                        {row.status} · {row.profile?.model || "Model not stated"}
                      </small>
                    </span>

                    <strong>
                      {row.prediction
                        ? money(row.prediction.offer_inr)
                        : "—"}
                    </strong>
                  </label>
                ))}
              </div>

              <div className="panel comparison-panel">
                <div className="eyebrow">SIDE-BY-SIDE</div>
                <h3>Valuation comparison</h3>

                {comparison.length === 0 ? (
                  <p className="muted">
                    Choose one or two records from the list.
                  </p>
                ) : (
                  <div className="compare-cards">
                    {comparison.map((row) => (
                      <div className="compare-card" key={row.id}>
                        <small>APPRAISAL #{row.id}</small>
                        <h4>{row.label || "EV appraisal"}</h4>

                        <b className="compare-price">
                          {money(row.prediction?.offer_inr)}
                        </b>

                        <div className="compare-metric">
                          <span>SoH range</span>
                          <b>
                            {row.prediction
                              ? `${pct(row.prediction.soh_p10)} – ${pct(
                                  row.prediction.soh_p90
                                )}`
                              : "—"}
                          </b>
                        </div>

                        <div className="compare-metric">
                          <span>Median SoH</span>
                          <b>{pct(row.prediction?.soh_p50)}</b>
                        </div>

                        <div className="compare-metric">
                          <span>Grade</span>
                          <b>{row.prediction?.grade || "—"}</b>
                        </div>

                        <div className="compare-metric">
                          <span>Odometer</span>
                          <b>
                            {row.profile?.odometer_km?.toLocaleString(
                              "en-IN"
                            ) ?? "—"}{" "}
                            km
                          </b>
                        </div>

                        <div className="compare-metric">
                          <span>Model</span>
                          <b>{row.profile?.model || "—"}</b>
                        </div>

                        <div className="compare-metric">
                          <span>Risk flags</span>
                          <b>{row.prediction?.flags?.length ?? 0}</b>
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </div>
          </>
        )}

        <footer>
          <span>
            VOLT<span>VALUE</span> · BATTERY INTELLIGENCE
          </span>
          <span>Built for transparent used-EV decisions</span>
        </footer>
      </div>
    </main>
  );
}
