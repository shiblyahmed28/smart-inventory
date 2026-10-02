Implement Stage-2 Phase 2.1 — Inventory Agent Foundation.

Read first:
- existing root AGENTS.md
- existing root DECISIONS.md
- AI-STAGE-2-AGENTS.md
- AI-STAGE-2-EXECUTION-GUIDE.md
- odc/ai-stage2/01-architecture/*

Inspect the actual repository before coding.

Requirements:
1. Add agent orchestration foundation inside the existing Django/DRF structure.
2. Reuse Stage-1 AI provider abstraction.
3. Add user/org/warehouse/location context builder.
4. Add typed tool registry interfaces.
5. Add tool authorization/policy hook.
6. Add agent request/response API.
7. Add conversation/session state foundation.
8. Add AI audit metadata.
9. Add minimal internal development UI.
10. Add tests for registry, schema validation, authorization denial, provider failure and audit.
11. Keep all inventory tools READ-ONLY in this phase.
12. Do not add autonomous writes.
13. Do not add local model runtime.
14. Do not create Stage-3 infrastructure.
15. Run existing inventory regression tests.

Do not start Phase 2.2.
Report changed files and tests only after implementation.
