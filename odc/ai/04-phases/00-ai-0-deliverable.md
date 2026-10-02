# AI-0: File-Level Implementation Plan

## Objective
This document is the AI-0 discovery output: an integration map, reusable-service map, file-level implementation plan, and scope assumptions for the AI layer. Discovery only — no user-facing AI functionality is built in this phase.

## 1. Integration Map

```text
                           React AI UI (src/ai/*)
                                    |
          /api/ai/chat/             /api/ai/execute/     /api/ai/tools/
          /api/ai/insights/         /api/ai/provider/status/
                                    |
                           Django AI API boundary (app/ai/views.py)
                                    |
                           AI Access Controller + Orchestrator
                                    |
        ┌────────────────────────────────────────────────────────────┐
        │ Typed Safe Tools (app/ai/core.py)                           │
        │  Read tools:  get_accessible_warehouses, get_current_stock, │
        │  get_item_info, get_item_movements, get_stock_valuation,    │
        │  get_reorder_status, search_items, get_inventory_summary,   │
        │  get_demand_forecast, predict_stockout, backtest_forecast,  │
        │  forecast_dashboard, get_slow_stock, get_reorder_plan,      │
        │  get_anomalies, get_cycle_count_priority,                   │
        │  get_anomaly_audit_insight, get_supplier_performance,       │
        │  get_redistribution_plan                                    │
        │  Write tools: create_requisition_handoff, intake_document,  │
        │  review_receiving_draft                                      │
        └──────────────────────┬───────────────────────────────────────┘
                                 |
         ┌───────────────────────┼───────────────────────┐
         ↓                       ↓                       ↓
   Existing domain            Existing domain        Existing domain
   services (services.py):    reporting:             auth/warehouse:
   get_authorized_            /reports/              org_for,
   inventory_data,            inventory/             accessible_warehouses,
   forecast_demand,           management/            is_super_admin,
   natural_language_search,   commands/seed_demo.py  has_permission,
   generate_inventory_        views.py               RoleWarehouseScope,
   summary, reorder_          urls.py                OrganizationMembership
   recommendations,           admin.py               PermissionDef
   detect_slow_stock,         ai/insights/ view      UserRoleAssignment
   detect_anomalies,          (AIInsightView)
   cycle_count_priority,
   anomaly_audit_insight,
   requisition_handoff,
   supplier_performance,
   warehouse_redistribution,
   intake_document,
   receiving_handoff,
   run_scenario,
   slow_stock_scoring,
   reorder_plan_with_explanations,
   predict_stockout_risk,
   forecast_backtest,
   forecast_dashboard
         |                       |                       |
         └───────────────────────┼───────────────────────┘
                                 ↓
                          PostgreSQL + Redis + Celery
```

**Key integration points:**
- AI tools delegate to existing `services.py` functions — no business logic duplication.
- AI layer reads through typed tools; writes only go through existing workflows (requisition, stock receipt).
- All tools enforce organization/warehouse scope via shared helpers (`org_for`, `accessible_warehouses`, `has_permission`).
- AI provider abstraction (`app/ai/providers.py`) supports MockAIProvider (default) and OpenAIProvider (optional adapter).

## 2. Reusable-Service Map

The AI layer reuses these existing components with zero duplication:

| AI Capability | Existing Service Function | File |
|---|---|---|
| Organization scope | `org_for`, `is_super_admin` | `services.py` |
| Warehouse scope | `accessible_warehouses` | `services.py` |
| Permissions | `has_permission` | `services.py` |
| Audit | `audit`, `AIUsageLog` model | `services.py`, `models.py` |
| Inventory balances | `get_authorized_inventory_data` | `services.py` |
| Demand forecast | `forecast_demand` | `services.py` |
| Stockout prediction | `predict_stockout_risk` | `services.py` |
| Forecast backtest | `forecast_backtest` | `services.py` |
| Reorder recommendations | `reorder_recommendations` | `services.py` |
| Slow stock detection | `detect_slow_stock` | `services.py` |
| Reorder plan w/ explanations | `reorder_plan_with_explanations` | `services.py` |
| Anomaly detection | `detect_anomalies` | `services.py` |
| Cycle count priority | `cycle_count_priority` | `services.py` |
| Anomaly audit insight | `anomaly_audit_insight` | `services.py` |
| Natural language search | `natural_language_search` | `services.py` |
| Inventory summary | `generate_inventory_summary` | `services.py` |
| Requsition handoff | `requisition_handoff` | `services.py` |
| Document intake | `intake_document` | `services.py` |
| Receiving handoff | `receiving_handoff` | `services.py` |
| Supplier performance | `supplier_performance` | `services.py` |
| Redistribution plan | `warehouse_redistribution` | `services.py` |
| Scenario simulation | `run_scenario` | `services.py` |
| Warehouse recommendations | `warehouse_recommendations` | `services.py` |

**AI-specific persistence (new models):**
- `AIInsight` — analytical insight records (forecast, anomaly, summary, etc.)
- `AIUsageLog` — operational telemetry for AI tool calls and chat
- `AIModelVersion` — provider/model/version registry
- `AIDocument` — document intake drafts (invoice, GRN, PO, requisition, warranty)

## 3. File-Level Implementation Plan

### Already present (AI-0 through AI-10 implementation):

**Backend — AI module namespace:**
- `backend/app/ai/__init__.py`
- `backend/app/ai/exceptions.py` — AI-specific exceptions
- `backend/app/ai/providers.py` — provider abstraction (MockAIProvider, OpenAIProvider)
- `backend/app/ai/registry.py` — AIToolRegistry, AITool dataclass, arg validation
- `backend/app/ai/core.py` — AIAccessController, AIOrchestrator, typed tool handlers, deterministic router
- `backend/app/ai/views.py` — API views (AIToolsView, AIProviderStatusView, AIModelVersionListView, AIUsageLogView, AIToolExecuteView, AICopilotView)

**Backend — services (reused by AI tools):**
- `backend/app/services.py` — all analytical services (forecast, reorder, anomalies, etc.)

**Backend — models:**
- `backend/app/models.py` — AIInsight, AIDocument, AIModelVersion, AIUsageLog

**Backend — migrations:**
- `0008_phase08_ai_insights.py` — AIInsight model
- `0013_ai_foundation.py` — AIModelVersion, AIUsageLog (AI-1)
- `0014_ai_document_intake.py` — AIDocument (AI-8)

**Backend — URLs:**
- `backend/app/urls.py` — AI endpoints wired at lines 105-112

**Frontend:**
- `frontend/src/ai/AiCopilot.jsx` — Conversational copilot UI
- `frontend/src/ai/AiCopilot.test.jsx` — Copilot component tests
- `frontend/src/ai/AiProviderStatus.jsx` — Provider status display
- `frontend/src/ai/AiProviderStatus.test.jsx` — Provider status tests

**Tests:**
- `backend/app/tests.py` — AIInventoryTests, AI1FoundationTests, AI2CopilotTests, AI3SearchAndReportsTests, AI4ForecastTests, AI5ReorderInventoryTests, AI6AnomalyAuditTests, AI7HardeningTests, AI8DocumentAITests, AI9SupplierIntelligenceTests, AI10RedistributionTests

### Phases still pending (AI-11 through AI-18):

| Phase | Capability | Key files to create/modify |
|---|---|---|
| AI-11 | What-if simulation | `services.py: run_scenario` (already present), tests, UI dashboard |
| AI-12 | RAG knowledge base | New `ai/rag.py` module, AIDocument enhancements, RAG tools, tests |
| AI-13 | RFID/BLE intelligence | Event processing services, IoT adapter layer, tests |
| AI-14 | Computer vision | Optional CV adapter, confidence controls, UI capture, tests |
| AI-15 | Voice assistant | STT adapter, intent parsing, voice UI, tests |
| AI-16 | Agentic operations | Bounded planning engine in `core.py`, confirmation workflow, tests |
| AI-17 | Evaluation/governance | `ai/evaluation.py`, golden datasets, metrics, governance dashboard |
| AI-18 | Reusable extraction | Package boundary documentation, compatibility rules, tests |

## 4. Scope Assumptions

1. **Modular monolith**: AI features live within the `backend/app/ai/` package; no microservices.
2. **CPU-first**: No GPU, no local LLM, no vector DB. The mock provider is always used in tests.
3. **Read-only by default**: AI tools are read-only; only `create_requisition_handoff` and `intake_document` produce structured handoff payloads to existing workflows (never direct writes).
4. **Organization + warehouse scope**: Every tool resolves scope server-side via shared helpers.
5. **Feature gating**: AI is controlled by `SystemSetting` key `ai.enabled` (boolean).
6. **Secrets**: Provider API keys stored as encrypted `SystemSetting` with `is_sensitive=True`; never exposed via getters, logs, or API responses.
7. **No future-data leakage**: Forecasting uses chronological train/test split with backtesting.
8. **No negative inventory**: AI recommendations never cause negative stock; they feed into existing workflows.
9. **Docker Compose**: All AI features must work within the existing docker-compose stack.
10. **Celery**: Background AI tasks (forecast generation, etc.) use existing Celery/Redis infrastructure.

## 5. Provider Options

- **Default (development/testing)**: `MockAIProvider` — deterministic, offline, zero-cost. Always used when `OPENAI_API_KEY` is not set.
- **Optional (production)**: `OpenAIProvider` — adapter over OpenAI-compatible API, lazily loaded, API key from encrypted `SystemSetting`.

## 6. AI Security Checklist (verified)

The full checklist in `odc/ai/03-security/security-checklist.md` is addressed by the existing implementation:
- [x] Every AI endpoint requires authentication
- [x] Organization scope enforced server-side
- [x] Warehouse scope enforced server-side
- [x] Tool permissions checked server-side
- [x] Cross-warehouse leakage tests exist
- [x] No direct DB/ORM access from model-generated content
- [x] Tool names are allow-listed (AIToolRegistry)
- [x] Tool arguments are schema-validated
- [x] Prompt/tool injection defenses tested
- [x] Model output treated as untrusted data
- [x] Secrets never in prompts or responses
- [x] CSRF/CORS/session follow existing controls
- [x] Rate limits exist (configurable per-org, sliding window)
- [x] Timeouts and provider failures bounded (isolation + fallback)
- [x] Audit/usage metadata cannot be forged by client
- [x] External provider receives minimum necessary data
- [x] Logs do not contain API keys/passwords
- [x] AI disabled mode leaves normal inventory functions usable

## 7. Phase Implementation Status

- **AI-0**: Discovery — this document. PASS.
- **AI-1**: AI Foundation — implemented (provider, registry, feature flags, usage logs, tool execution). Tests pass.
- **AI-2**: Copilot — implemented (conversational UI + API, typed read tools, FACT/CALCULATION/SUMMARY labels). Tests pass.
- **AI-3**: NL Search & Reports — implemented (natural-language search, report handoff). Tests pass.
- **AI-4**: Forecasting — implemented (demand forecast, stockout prediction, backtesting, dashboard). Tests pass.
- **AI-5**: Recommendations — implemented (reorder, slow-stock scoring, requisition handoff). Tests pass.
- **AI-6**: Anomalies & Audit — implemented (anomaly detection, cycle-count priority, audit insight). Tests pass.
- **AI-7**: Hardening — implemented (rate limiting, security headers, payload limits, provider isolation). Tests pass.
- **AI-8**: Document AI — implemented (document intake, extraction, PO/GRN matching, receiving draft). Tests pass.
- **AI-9**: Supplier Intelligence — implemented (supplier performance analytics). Tests pass.
- **AI-10**: Optimization — implemented (multi-warehouse redistribution). Tests pass.
- **AI-11 through AI-18**: Not yet started.
