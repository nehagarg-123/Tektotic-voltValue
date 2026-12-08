# ml/ (Phase 1 and 3)

- `simulate_fleet.py` (Phase 1): generates a labelled synthetic fleet into `../data/generated/`.
- `train.py` (Phase 3): LightGBM quantile models (p10, p50, p90) + conformal calibration, saved to `artifacts/`.
- `evaluate.py` (Phase 3): error vs a naive age/km baseline, range coverage, comparison with published curves.

The input contract is `backend/app/schemas.py::BatteryProfile`. Do not invent a second schema.
