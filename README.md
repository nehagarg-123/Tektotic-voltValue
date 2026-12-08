# VoltValue: EV trade-in battery health estimator

Team Tektonic · Tekion TEK-QUBIT 2026. VoltValue reads an EV's diagnostic report and service history,
estimates battery State-of-Health (SoH) as a calibrated range, and turns it into an itemised trade-in offer
that a used-car manager can defend to a customer.

```
PDFs ──► Extract (rules + Gemini, reconciled) ──► Consistency checks ──► SoH range (P10/P50/P90)
                                                                            │
     Technician-verified SoH ◄── Human review ◄── Dashboard ◄── Price (waterfall + risk flags)
```

## What v2 does

| Stage | How | Honest limits |
|---|---|---|
| **Extract** | A deterministic parser (`backend/app/doc_parser.py`) and Gemini read every PDF independently. Agreement → 98% confidence; disagreement or vision-only reads are flagged for human review. Every value keeps the quote it came from. Works with no API key (rules only); scanned PDFs need Gemini. | Parser is tuned to Indian EV report layouts (km/miles, lakh digit grouping, "Not recorded"). |
| **Merge & check** | Several documents per appraisal (max 5). Detects odometer rollback, odometer below a service record, service before registration, capacity/chemistry mismatch against the model spec, and conflicts between documents. | Six supported models; others are flagged and use generic behaviour. |
| **Estimate** | Monotonic LightGBM (SoH can never rise with age, distance, throughput, fast charging or faults) + quantile models of residuals; missing fields handled by multiple imputation (unknown data widens the range, it is never guessed); split-conformal calibration; Bayesian fusion of a measured SoH with a conflict check; out-of-distribution widening; peer benchmark; 6-year projection on a semi-empirical ageing curve; value-of-information for a battery test. | **Trained and evaluated on synthetic simulator data only.** Hold-out: Tier A MAE 0.60 pts (90.8% P10–P90 coverage), Tier B 1.98 (79.1%), Tier C 2.13 (80.4%), baseline 2.26. These prove calibration against the simulator, not real-world accuracy. |
| **Price** | Peer-relative battery condition adjustment (capped), downside reserve on P50–P10 relieved by remaining warranty, fault reserves per category (same fault described twice is reserved once), offer range, proceed/inspect/hold decision. A waterfall reconciles to the rupee. | Pack cost, reserves, warranty terms are prototype values in `backend/app/pricing_config.json`. |
| **Close the loop** | Evidence review (edit/confirm, reviewer name, re-run), technician-verified SoH (re-runs at Tier A, feeds live monitoring), full audit trail, portfolio with compare, Model & trust page, printable battery certificate. | Monitoring is empty until technicians record measurements. |

Demo cases (`/api/samples`) are synthetic documents; they are labelled **DEMO** everywhere (badge, label prefix,
`source = demo_sample`) and can be hidden in the portfolio.

## Run it

Needs Python 3.11+, Node 20+, Docker (for PostgreSQL).

```bash
cp .env.example .env                 # paste GEMINI_API_KEY (optional; see LLM_MODE)
docker compose up -d db

cd backend
python -m venv venv && venv\Scripts\activate          # macOS/Linux: source venv/bin/activate
pip install -r requirements.txt
cd .. && python -m ml.train          # once, ~75 s: writes ml/artifacts/ (needs data/generated/fleet_synthetic.jsonl)
cd backend && uvicorn app.main:app --reload --port 8000

cd frontend && npm install && npm run dev   # http://localhost:3000 (proxies /api to API_URL, default :8000)
```

The schema upgrade is additive and automatic at start-up (`app/db.py::ensure_schema`): new tables and
nullable columns only, no data is dropped. Rows from earlier versions still open and can be re-run from the UI.

### Configuration

| Variable | Meaning |
|---|---|
| `GEMINI_API_KEY` | Enables LLM extraction and scanned-PDF reading. Without it the rule parser still handles text PDFs. Never commit `.env`. |
| `GEMINI_MODEL` | Model name, default `gemini-3.5-flash-lite`. |
| `LLM_MODE` | `auto` (rules + Gemini, default), `fallback` (Gemini only when rules miss fields or the PDF is scanned), `off` (rules only, no network). |
| `DATABASE_URL` | PostgreSQL URL; tests use SQLite. |
| `CORS_ORIGINS` | Frontend origin(s). |
| `API_URL` (frontend) | Backend base URL for the Next.js rewrite. |

### Tests

```bash
cd backend && pytest -q          # 30 tests, SQLite, LLM_MODE=off: no network or key needed
cd frontend && npx tsc --noEmit && npm run build
```

### Main endpoints

`POST /api/appraise` (multipart: `files`, `kinds`, `label`, `vin`, `base_value_inr`, `battery_capacity_kwh`) ·
`POST /api/appraisals/quick` · `GET /api/appraisals/{id}/report` · `PUT /api/appraisals/{id}/review` ·
`POST /api/appraisals/{id}/verification` · `DELETE /api/appraisals/{id}` · `GET /api/portfolio` ·
`POST /api/reprice` · `GET /api/model/card` · `GET /api/model/monitoring` · `GET /api/samples` ·
`POST /api/samples/{case_id}/appraise` · `POST /api/estimate` · `POST /extract` · `GET /api/health`.
Legacy `/appraise`, `/appraisals`, `/estimate` routes are kept.

## Before using with real vehicles

1. Collect technician-measured SoH (the verification form does this) and retrain/recalibrate on real data.
2. Replace the illustrative specs in `ml/vehicle_specs.py` and the commercial values in `backend/app/pricing_config.json` with OEM and dealership figures.
3. Use the Gemini paid tier (or `LLM_MODE=off`) for customer documents; the free tier may use inputs for training.

---

# Development history (phases 0–4)

Original phase 0 foundation. Layout:

```
backend/   FastAPI + SQLAlchemy + Gemini extraction (Phase 2, 4)
ml/        fleet simulator and LightGBM models (Phase 1, 3)
frontend/  Next.js + Tailwind (Phase 5)
data/      sample profile, synthetic test documents
docs/      shared profile schema
```

## One-time setup

Needs: Python 3.11+, Node 20+, Docker.

```bash
cp .env.example .env            # then paste your GEMINI_API_KEY into .env
docker compose up -d db         # PostgreSQL on :5432

cd backend
python -m venv .venv && source .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000

# new terminal
cd frontend && npm install && npm run dev
```

Open http://localhost:3000. The status card should show API ok, Database ok, and Gemini key set.
Click "Create test appraisal": a row appears, and it is stored in PostgreSQL.

## Phase 0 checklist

1. `curl localhost:8000/api/health` returns `"database": "ok"`.
2. `python scripts/test_gemini.py` (from `backend/`) prints "ready" and a filled BatteryProfile with all checks True.
3. `pytest` in `backend/` passes (uses SQLite, no Postgres needed):  `DATABASE_URL=sqlite:///./test.db pytest`
4. The frontend status card is green and the test appraisal persists after a page refresh.

## Shared contract

`backend/app/schemas.py::BatteryProfile` is the one schema. Extraction fills it, the model reads it, the UI edits it.
Regenerate the JSON copy after any change:

```bash
cd backend && python -c "import json;from app.schemas import BatteryProfile;print(json.dumps(BatteryProfile.model_json_schema(),indent=2))" > ../docs/profile.schema.json
```

## Notes
- Gemini model name comes from `GEMINI_MODEL`. Check Google's current model list if the call returns "model not found".
- Use only synthetic documents with the Gemini free tier.

## Phase 1 — Generate synthetic fleet and document benchmark

Install the data-generation dependencies:

```bash
python -m pip install -r data/requirements.txt
```

Generate 5,000 labelled synthetic EV records and 36 paired document cases (72 PDFs):

```bash
python ml/simulate_fleet.py --n 5000 --seed 20261207
python data/generate_test_docs.py --count 36 --seed 20261208
```

Outputs are written to `data/generated/` and `data/test_docs/`. Each individual PDF has an adjacent `.answer.json` file, and each case folder has a combined `answer.json`. Some PDFs are intentionally image-only scanned files for OCR testing. See `docs/PHASE1_DATA.md` for equations, assumptions, source references and limitations.

**Synthetic-data warning:** the SoH labels are generated by the simulator and are not real measured battery health. They are for software and pipeline testing only.

Validate the generated Phase 1 assets and their answer files:

```bash
python data/validate_phase1.py
```

Backend tests now use `backend/pytest.ini` to collect only `backend/tests/`; this prevents the manual `scripts/test_gemini.py` smoke-test script from being mistaken for a pytest test module.


## Phase 1 data
See `PHASE1_COMPLETION.md` for rebuild commands and `PHASE1_FIXES.md` for what changed after review.

## Phase 2 — Extract a BatteryProfile from PDFs

Set `GEMINI_API_KEY` in the root `.env` file, start the backend, then open `http://localhost:8000/docs` and use `POST /extract`. Upload a diagnostic or service-history PDF; the endpoint returns an `appraisal_id` and validated `BatteryProfile`. Upload another document with that `appraisal_id` to attach it to the same appraisal. Selectable PDF text is extracted with PyMuPDF; image-only/scanned PDFs are sent to Gemini as the original PDF. See `backend/PHASE2.md` for the request fields, curl example, tests, and limitations.

Run the backend tests without a live Gemini call:

```bash
cd backend
DATABASE_URL=sqlite:///./test.db python -m pytest
```

## Phase 3 — SoH model (synthetic development model)

Install ML dependencies from the repository root:

```bash
python -m pip install -r ml/requirements.txt
python -m ml.train
python -m ml.evaluate
```

Training reads `data/generated/fleet_synthetic.csv`, uses the shared
`BatteryProfile` fields, trains LightGBM quantile models (P10/P50/P90),
calibrates the interval on a separate calibration split, and writes:

- `ml/artifacts/soh_quantile_bundle.joblib`
- `ml/artifacts/metrics.json`

The backend exposes `POST /estimate` and accepts the shared BatteryProfile JSON.
Run the backend from `backend/` as before; it loads the model artifact from
`ml/artifacts/`. If no artifact exists, train it first from the repository root.

**Critical limitation:** Phase 3 currently trains and evaluates against synthetic
simulator labels only. Its scores demonstrate that the pipeline works, not that
the model is accurate on real EVs. Do not use this artifact to set real trade-in
prices until it has been validated on measured battery-health records.

## Phase 4 — Pricing and end-to-end appraisal

Phase 4 adds a transparent pricing service in `backend/app/pricing.py`. Its commercial assumptions are kept in `backend/app/pricing_config.json` and can be changed without editing Python code. The default pack-cost assumption is ₹18,000/kWh; replace this with verified model-specific supplier/OEM cost data before any real valuation. The current offer calculation is:

```text
SoH gap = max(0, 100 - predicted P50 SoH)
Degradation discount = pack replacement cost × SoH gap / 100 × degradation multiplier
Uncertainty reserve = pack replacement cost × (P90 - P10) / 100 × reserve rate
Offer = max(0, base vehicle value - min(base vehicle value, degradation discount + reserve))
```

A profile must contain `battery_capacity_kwh` and `base_value_inr` to calculate a price. If the source document does not state the vehicle's pre-battery market value, supply it as the `base_value_inr` form field; the API does not invent it. The service returns a battery grade and risk flags for thermal, imbalance and isolation faults, low estimated SoH, wide prediction intervals and missing measured SoH.

With the backend running and the Phase 3 model artifact trained, use `POST /appraise` in `http://localhost:8000/docs` to upload a diagnostic PDF. This runs extraction → SoH estimation → pricing and saves the document, extracted fields, appraisal and prediction in one database transaction. The `GET /appraisals` endpoint returns saved appraisals with their latest prediction for comparison. The earlier `/api/appraisals` CRUD routes remain available.

A terminal client is also included. From the repository root:

```bash
python -m pip install -r backend/requirements.txt
python backend/scripts/appraise_cli.py data/test_docs/<your-diagnostic-report>.pdf --base-value-inr 650000 --label "Nexon EV trade-in"
```

Change the PDF path and base value to your case. The script calls the running API and prints the saved appraisal ID and full result. For a service-history PDF, add `--kind service_history`.

**Pricing limitation:** the default pack cost, multipliers and grade thresholds are prototype assumptions, not verified market prices or OEM replacement quotes. Review `pricing_config.json` with domain/valuation stakeholders before using offers commercially. The SoH model is still trained on synthetic data only; a completed appraisal is a software-pipeline result, not a validated real-world valuation.
