Implement Stage-2 Phase 2.5 — Confirmation and Workflow Execution.

Add explicit human confirmation for high-impact actions.

Requirements:
- secure proposal state;
- confirmation token/id with expiration;
- re-check authorization at execution time;
- re-check current stock and relevant business rules at execution time;
- invoke the existing inventory domain service/workflow;
- use atomic transactions;
- enforce idempotency where applicable;
- write audit event;
- return execution receipt/result;
- handle concurrent changes safely;
- reject stale proposals.

Never write directly to inventory tables from the agent layer.

Actions include only those already supported by the core system.
Do not invent missing workflows.
Do not start Phase 2.6.
