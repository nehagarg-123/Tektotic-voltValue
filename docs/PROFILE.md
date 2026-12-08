# BatteryProfile (shared contract)

| Field | Type | Meaning |
|---|---|---|
| model | nexon, zs, kona, tiago, comet, atto3, other | Vehicle model |
| battery_chemistry | LFP, NMC, NCA, OTHER | Chemistry, only when stated in source records |
| battery_capacity_kwh | float | Nominal/original pack capacity in kWh, only when stated |
| registration_year / registration_month | int | Used to compute age |
| odometer_km | int | Highest reading found in the documents |
| dc_fast_charge_pct | 0-100 | Share of sessions on DC fast chargers |
| charging_sessions_total | int | Total charging sessions, if reported |
| climate | hot, moderate, cool | Operating climate |
| measured_soh_pct | 30-100 | Only when a test result is stated |
| faults[] | {code, description, category} | category: thermal, imbalance, isolation, other |
| base_value_inr | int | Market value before the battery adjustment |
| battery_events[] | string | Service lines about battery, BMS or coolant |

`null` always means "not stated". Never guess a value in extraction; the estimator widens the range for missing fields.
