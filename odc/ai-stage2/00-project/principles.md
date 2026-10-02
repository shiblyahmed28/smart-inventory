# Stage-2 Principles

1. Existing inventory services remain the system of record.
2. Tools are the only bridge from the model to application data/actions.
3. Authorization is deterministic backend logic, never an LLM decision.
4. Calculations use deterministic code or dedicated ML services.
5. The LLM explains and orchestrates; it does not become the accounting system.
6. Read-only first, controlled writes second.
7. Human confirmation is required for material inventory changes.
8. Every action is auditable.
9. The same request must be safely retryable or idempotent.
10. AI outages degrade to ordinary inventory operation, not application outage.
