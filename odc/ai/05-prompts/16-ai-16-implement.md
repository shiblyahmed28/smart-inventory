Read root `AGENTS.md`, `DECISIONS.md`, `AI-AGENTS.md`, the current phase document, and relevant architecture/security/data documents first.

This is an existing Smart Inventory system whose core functionality is already implemented and being verified. Do not rebuild it. Inspect the current code and reuse existing services/components before adding anything.

Implement ONLY the current phase. Build all necessary backend, API, frontend, persistence/configuration, automated tests, documentation and Docker Compose integration. Enforce authentication, organization and warehouse scope, permissions, auditability and safe failure behavior. Do not add arbitrary SQL, shell access, unrestricted ORM access, or provider-specific domain coupling.

After implementation, run focused tests plus relevant regression tests. Report what was implemented, files changed, migrations/configuration, tests run, remaining limitations, and whether the phase is ready for verification. Do not start a later phase.

## Current-phase implementation focus
Build bounded agentic planning. Let an agent combine read tools, calculations and preparation tools into an explicit plan. Enforce step/tool/time/token limits, permission checks, conflict detection, preview and explicit confirmation before material actions. Execute only existing workflows.
