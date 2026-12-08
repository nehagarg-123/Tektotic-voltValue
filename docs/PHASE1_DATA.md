# Phase 1 — Data generation, document benchmark and reference curves

## 1. Synthetic fleet simulator (v1.1)

`ml/simulate_fleet.py` generates a deterministic synthetic fleet. Default: 5,000 vehicles, seed `20261207`. It writes CSV, JSONL and metadata under `data/generated/`.

Each record contains vehicle model, age, odometer, battery chemistry/capacity, DC fast-charge share, charging sessions, climate, fault history, an incomplete `BatteryProfile`, and a labelled latent `true_soh_pct`.

### Equations

Equivalent full cycles: `EFC = (odometer_km x consumption_kWh_per_100km / 100) / pack_kWh`

- Calendar fade: `F_cal = k1 sqrt(age) + k2 age`
- Cycle fade: `F_cycle = (k3 EFC + 0.08 sqrt(EFC)) x (1 + 0.60 x DCFC_share)` (DCFC_share is a fraction)
- Climate: `+0.40 x age` hot, `0` moderate, `-0.10 x age` cool
- Faults: `1.20 thermal + 0.80 imbalance + 0.50 isolation + 0.25 other` (points per fault)
- **Hidden variation (new in v1.1):** `M ~ LogNormal(mean 1, sigma 0.25)` and `H ~ Normal(0, 0.6)`, scaled in over the first 2 years.

`SoH_true = clip(100 - (F_cal + F_cycle + F_climate) x M - F_fault - H, 60, 100)`

**Why v1.1 exists.** In v1.0 the label was an exact function of the visible fields, so a gradient-boosting model reached 0.43 SoH-point error (R2 0.97) simply by recovering the formula, and every Phase 3 metric would have looked perfect. M and H stand in for things no document reveals (cell-to-cell spread, state-of-charge habits, pack lot). Now the same oracle-style model has about 2.2 points of irreducible error without a measured SoH and about 1.5 with one. Check with `python ml/check_simulator.py`.

Measured SoH exists for about 42% of vehicles (v1.0 accidentally hid most of them, leaving 18%). It is the true SoH plus Normal(0, 0.75) noise. Other profile fields are randomly hidden at the rates in `missing_rates`.

**These coefficients are synthetic assumptions, not fitted to OEM data or validated electrochemical parameters.** Vehicle chemistry and pack sizes are illustrative and not verified OEM specifications. Do not use this simulator as a real-world SoH estimator.

## 2. Test-document corpus (v2: stratified and hard)

`data/generate_test_docs.py` creates 36 paired cases (72 PDFs):

- **3 layouts** (table, narrative, workshop form) x **3 wording dialects** (`oem`, `abbrev`, `retention`). Dialects change labels, value formats (units, month names, fractions such as capacity retention 0.846), field order, and whether a missing field is omitted or printed as "Not recorded".
- **Scenario quotas**, not evenly spaced rows: 12 cases with a measured SoH, 9 with faults, 6 with missing fields, young and old vehicles.
- **Edge cases:** 4 with no diagnostic report, 3 where the two documents disagree on odometer (expected answer is the highest reading), 3 with the odometer printed in miles (expected answer is converted to km).
- **24 scanned PDFs:** 6 cases with a scanned diagnostic only, 6 with a scanned service history only, 6 with both. Half are lightly degraded, half heavily (skew, shading, noise, blur, JPEG artefacts). Classic OCR reads all the light scans but fewer than half of the printed values on heavy scans (a Tesseract check gave 100% light, 46% heavy), while the pages stay easy for a person to read. This is meant to test a multimodal reader such as Gemini.
- Answers are computed from what is **printed**. Each PDF has a `.answer.json` sidecar (including `printed_strings`, dialect, scenario tags and scan parameters); each case has `answer.json` with scoring notes.

Score Phase 2 output with `python data/score_extraction.py --predictions preds.json` (per-field accuracy, hallucination rate on null fields, and per-slice breakdown). `--selftest` proves the scorer works.

## 3. Reference curves and external validation anchors

These published results are reference points for later comparison, not labels to copy into the synthetic simulator. Cohorts, vehicle mixes, observation windows and methodologies differ, so the figures are not directly interchangeable.

| Source | Published finding | How to use it later |
|---|---|---|
| Geotab (2026), analysis of 22,700+ EVs across 21 models | Average annual degradation reported as 2.3%; high-power DC fast charging group reported up to 3.0%/year versus 1.5%/year for low-power group; hot climates about 0.4 percentage points/year faster than mild climates | External fleet-level sanity-check ranges for annualized degradation, charging power and climate |
| Geotab (2024), analysis of about 5,000 EVs and 1.5 million days | Average degradation reported as 1.8%/year | Historical comparison; do not combine directly with the 2026 cohort |
| Geotab (2025), analysis of 22,700+ EVs | Average annual degradation reported as 2.3%; high-power DC fast charging associated with higher degradation (3.0% versus 1.5%/year) and hot climates with about 0.4%/year faster degradation | Cross-check the direction and approximate scale of charging/climate effects |
| Review: *Review of Cell Level Battery (Calendar and Cycling) Aging Models: Electric Vehicles* (Batteries, 2024) | Reviews calendar and cycle ageing studies across chemistries, temperatures and SOC conditions | Use to refine chemistry- and condition-dependent ageing assumptions; laboratory cell studies are not directly equivalent to vehicle fleet SoH |
| Journal of Energy Storage (2022), *Empirical calendar ageing model for electric vehicles and energy storage systems batteries* | Highlights temperature as an important driver of calendar ageing and reports an empirical model | Background for calendar-ageing model design; not a fleet-average target |

### References

1. Geotab, 2026, “How long do electric car batteries last? The updated guide to real-world EV battery health”: https://www.geotab.com/blog/ev-battery-health/
2. Geotab, 2024, “New Geotab data highlights how EV batteries can last 20 years or more”: https://www.geotab.com/uk/press-release/2024-battery-degradation/
3. Geotab, 2025, “How long do electric car batteries really last? The updated guide to real-world EV battery health”: https://www.geotab.com/uk/blog/ev-battery-health/
4. *Batteries* (2024), “Review of Cell Level Battery (Calendar and Cycling) Aging Models: Electric Vehicles”: https://www.mdpi.com/2313-0105/10/11/374
5. *Journal of Energy Storage* (2022), “Empirical calendar ageing model for electric vehicles and energy storage systems batteries”: https://www.sciencedirect.com/science/article/pii/S2352152X22016644
6. *Nature Energy* (2026), “Quantifying the impact of cell-to-cell inconsistency on electric vehicle battery degradation and utilization”: https://www.nature.com/articles/s41560-026-02131-5

## 4. Limitations and next validation work

- The simulator coefficients are not fitted to these public studies. The hot-climate coefficient (0.40) equals Geotab's reported figure by construction, so that comparison is not independent. The DC fast-charging effect is much weaker than the gap Geotab reports between its cohorts, which are confounded by vehicle and usage.
- The synthetic data has no independent measured ground truth. A model trained on it will still mostly learn the simulator's equations, now with realistic noise on top.
- Fleet averages cannot validate individual-vehicle predictions. We need real, consented diagnostic/telematics data with standardized capacity tests for that.
- The PDF corpus is intentionally synthetic and must not be presented as OEM documentation.
- Scanned PDFs are image-only. With our stack Gemini reads them directly; OCR (Tesseract) is only an optional fallback and will miss many values on the heavy scans.
