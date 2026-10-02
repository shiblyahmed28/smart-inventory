Implement Stage-2 Phase 2.8 — Proactive Background Agent.

Use existing Celery/Redis infrastructure.

Add scheduled inventory intelligence jobs such as:
- predicted stockout scan
- critical reorder scan
- large anomaly scan
- pending transfer/requisition review
- daily inventory brief
- weekly management summary

Requirements:
- configurable schedules;
- warehouse/org scope;
- idempotent job behavior;
- retry and failure handling;
- rate/cost control;
- notification integration using existing notification/email foundations;
- audit logs;
- no autonomous high-impact inventory changes.

The background agent may prepare recommendations, not silently execute material inventory transactions.

Do not start Phase 2.9.
