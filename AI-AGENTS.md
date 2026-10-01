# Smart Inventory AI Layer — Codex Operating Instructions

This file is an additive instruction layer for the EXISTING, already-built Smart Inventory platform.
The existing root `AGENTS.md` remains authoritative and MUST also be followed.

## Mission
Add a secure, CPU-first, provider-agnostic AI and intelligence layer to the verified inventory platform.
The AI layer must improve decision support and controlled operations without becoming the system of record.

## Core boundary
- Existing inventory, transaction, authorization, warehouse-scope, workflow, reporting and audit services remain authoritative.
- AI reads through explicit typed application tools/services only.
- AI MUST NOT have direct PostgreSQL access, arbitrary SQL execution, shell access, unrestricted filesystem access, or unrestricted ORM access.
- AI-generated actions MUST use the existing application workflows and permission checks.
- AI MUST NOT bypass approval, reservation, stock, audit, or posting rules.
- AI-provider failure MUST NOT break ordinary inventory operations.
- Preserve Docker Compose and the modular-monolith architecture. Do not introduce Kubernetes, Kafka, GPU requirements, or AI microservices unless a later accepted design explicitly requires them.

## Existing project assumption
The core Inventory Management System is already implemented and is being verified by the user.
Do not rebuild the core system. Inspect and reuse it.
Make only the minimum integration changes needed to add AI.

## Authorization sequence
Every AI request/action must be processed in this order:
1. Authentication/session validity.
2. Organization scope.
3. Warehouse/location scope.
4. Permission check for the requested capability.
5. Tool/action validation.
6. Data minimization.
7. Provider/model execution if needed.

## AI output taxonomy
Use these labels where applicable:
`FACT`, `CALCULATION`, `FORECAST`, `RECOMMENDATION`, `ALERT`, `SUMMARY`, `SIMULATION`.
Never present a forecast, simulation, recommendation or generated narrative as a historical fact.

## Provider rules
Implement a provider abstraction. Development/testing MUST support a deterministic mock/offline provider.
External providers are adapters, not domain dependencies. Credentials must never be committed to source control.
Use configurable model, timeout, token, rate and feature settings.

## ML rules
CPU-first. Prefer statistical baselines, moving/rolling averages, exponential smoothing, seasonal baselines,
scikit-learn where appropriate, and lightweight anomaly/optimization algorithms. Avoid GPU-only dependencies.
Forecasts require time-aware validation and no future-data leakage.

## External data and privacy
Only send the minimum authorized information to external providers. Prefer aggregated/filterable records.
Never send secrets. Minimize personal data and operationally sensitive data. Do not log full prompts/responses by default.
AI/RAG retrieval must enforce document and warehouse permissions before content enters the model context.

## Agentic action safety
Any action that changes inventory, requisitions, transfers, approvals, supplier records, or other business state must:
- identify the target action and scope;
- show a human-readable preview;
- pass normal authorization and validation;
- require explicit human confirmation unless an explicitly approved low-risk automation policy exists;
- create normal application audit records.

## IoT/CV/voice rules
Hardware integrations are adapters. Device failures cannot corrupt inventory.
Treat raw events as untrusted input. Deduplicate and validate events.
Computer vision outputs are probabilistic observations and require confidence thresholds and human confirmation for material actions.
Voice commands are interpreted intents, never privileged commands.

## Change discipline
Inspect before editing. Reuse existing services/components/i18n/audit/Celery/Redis/Docker patterns.
Do not duplicate business logic. Add migrations for schema changes. Add backend, API, UI, integration and regression tests.
Do not fix unrelated legacy problems unless they block the current phase.

## Phase gate
Only one phase may be implemented at a time. After implementation, execute the matching verification prompt.
Verification is active: reproduce, diagnose, FIX/DEVELOP, retest and regress until all acceptance criteria pass.
Do not advance when the current phase has failing acceptance criteria.
