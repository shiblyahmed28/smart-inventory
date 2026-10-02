# Smart Inventory — Stage-2 AI Agent Rules

## Purpose
Stage-2 adds an Inventory-specific AI Agent to the existing, already-built Smart Inventory application.

## Absolute rules
1. Read the repository's existing `AGENTS.md` and `DECISIONS.md` before any work.
2. The existing inventory application is authoritative. Do not rebuild it.
3. Reuse existing domain services, APIs, serializers, permissions, transaction workflows, reporting, audit and localization.
4. The LLM must never directly access PostgreSQL.
5. The LLM must never generate or execute arbitrary SQL.
6. The LLM must never modify database tables directly.
7. Every tool call must pass authentication, organization scope, role/permission checks and warehouse/location scope checks as applicable.
8. Read operations may execute immediately when authorized.
9. Write operations must be represented as typed action proposals first.
10. High-impact actions require explicit user confirmation before execution.
11. Confirmed actions must execute through the existing inventory business service/workflow, never a second competing implementation.
12. Posted inventory history and immutable ledgers remain immutable.
13. Use idempotency and transaction atomicity for actions.
14. AI failure must never stop ordinary inventory operations.
15. Do not expose secrets, prompts containing secrets, access tokens, or raw sensitive payloads in logs.
16. Do not introduce Kubernetes, Kafka, GPU infrastructure, or new microservices unless existing project constraints make them necessary.
17. Stage-2 is inventory-specific. Do not extract a reusable enterprise AI platform yet.
18. Stage-3 is reserved for the reusable local/open-source AI agent platform.
19. If an equivalent Stage-1 AI component already exists, extend it instead of creating a duplicate.
20. Every implementation phase must be followed by its matching verification phase before advancing.

## Quality rule
If verification discovers a defect, the agent must:
REPRODUCE → DIAGNOSE → FIX/DEVELOP → RETEST → REGRESS.

A verification phase is not complete when it merely reports defects.
