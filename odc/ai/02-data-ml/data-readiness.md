# Data Readiness

Before predictive ML is enabled for an item/scope, assess:
- sufficient historical snapshots/movements;
- consistent units of measure;
- active/deactivated item handling;
- warehouse scope consistency;
- missing dates/periods;
- stock adjustments that materially distort demand;
- lead-time availability for stockout/reorder calculations.

Never fabricate missing history.
If history is insufficient, return an explicit `INSUFFICIENT_DATA` state and keep the operational feature usable.

Data preparation must be reproducible and time-aware.
