# Phase 1 data assets

This directory contains the Phase 1 synthetic test corpus and its reproducible generators.

## Generated assets

- `generated/fleet_synthetic.csv`: flattened labelled fleet table (default 5,000 rows).
- `generated/fleet_synthetic.jsonl`: full records, including the shared `BatteryProfile` and simulator-only fields.
- `generated/fleet_metadata.json`: seed, simulator version, label definition and provenance.
- `reference_curves.csv`: published fleet-average comparison anchors with source URLs and cohort notes.
- `test_docs/VV-*/diagnostic.pdf`: synthetic diagnostic report.
- `test_docs/VV-*/service_history.pdf`: synthetic service-history report.
- `test_docs/VV-*/<document>.answer.json`: expected fields for that individual PDF plus combined profile and latent simulator truth.
- `test_docs/VV-*/answer.json`: answer for the pair of documents.
- `test_docs/manifest.json`: corpus counts, layouts, dialects, scenario tag counts and per-case scan modes.
- `validate_phase1.py` and `score_extraction.py`: corpus validator and Phase 2 extraction scorer.

## Rebuild

From the repository root:

```bash
python -m pip install -r data/requirements.txt -r ml/requirements.txt
python ml/simulate_fleet.py --n 5000 --seed 20261207
python ml/check_simulator.py
python data/generate_test_docs.py --count 36 --seed 20261208
python data/validate_phase1.py
```

The scripts are deterministic for a fixed seed. `--count` must be at least 30 and divisible by 3 for an even distribution across the three layouts (36 is the default).

## Important provenance warning

All records, reports and labels are synthetic. `true_soh_pct` is the latent label produced by the documented simulator equations; it is not a BMS measurement, OEM diagnostic result or real-world fleet observation. The generated corpus is suitable for software integration, schema validation, extraction testing and initial ML pipeline wiring only. It is not suitable for training a commercially reliable battery valuation model or making real customer offers.
