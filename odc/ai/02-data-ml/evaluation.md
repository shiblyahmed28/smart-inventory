# AI Evaluation Design

Evaluate AI features with reproducible cases.

## Required test families
- factual correctness against seeded inventory data;
- authorization/warehouse-scope leakage;
- unsupported-question handling;
- tool-selection correctness;
- prompt-injection resistance;
- forecast backtesting and error metrics;
- anomaly false-positive review;
- recommendation explainability;
- latency/timeouts/provider failures;
- regression of ordinary inventory operations.

Evaluation cases should be version-controlled and runnable from the test suite.
