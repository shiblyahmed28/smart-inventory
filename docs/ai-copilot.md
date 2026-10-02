# AI Copilot (AI-2)

A read-only conversational assistant for answering authorized factual inventory
questions through explicitly typed tools. It runs CPU-first / offline by default
and never makes arbitrary database, SQL, or shell calls.

## For administrators

### Enable/disable per organization
AI is gated by the feature flag `ai.enabled` (organization scope), stored in
Master Settings:

| Key | Scope | Type | Default |
|-----|-------|------|---------|
| `ai.enabled` | Organization | Boolean | `false` |

- When off, all `/api/ai/*` endpoints (including `/api/ai/chat/`) return `503`.
- Toggle it under **Master Settings → AI**. No restart required.

### Provider & secrets
- Default provider: the deterministic **mock** provider (offline, no network,
  no API key). This is what powers the Copilot today.
- Optional OpenAI adapter: configure `OPENAI_API_KEY` as an environment variable.
  The key is read from the protected `ai.provider_api_key` system setting and is
  never logged or returned in API responses. When the external provider is
  unavailable, the Copilot falls back to the mock provider deterministically.

### Permissions
The Copilot enforces the same warehouse scoping as the rest of the platform.
Grant warehouse-scoped users the permissions they need:

| Permission | Allows |
|------------|--------|
| `STOCK_VIEW` | Ask about stock, valuation, movements, reorder status (warehouse-scoped). |
| `ITEM_VIEW` | Ask about item master details. |
| `STOCK_VIEW` (global) + warehouse scope | List their accessible warehouses. |

Assign these via **Roles → Permissions** with **Warehouse access** to restrict a
role to specific warehouses. Only users with the role's warehouse scope can
query that warehouse — asking about another warehouse returns `403`.

### Routes & endpoints
| Method | Path | Auth | Scope |
|--------|------|------|-------|
| `POST` | `/api/ai/chat/` | Authenticated | Org + warehouse + `STOCK_VIEW` |
| `GET`  | `/api/ai/provider/status/` | Authenticated | — |
| `GET`  | `/api/ai/tools/` | `AI_MANAGE` | — |
| `GET`  | `/api/ai/usage/` | `AI_MANAGE` | Org |
| `GET`  | `/api/ai/models/` | `AI_MANAGE` | — |
| `POST` | `/api/ai/execute/` | Authenticated | Org + warehouse + per-tool permission |

### Audit & observability
- Every Copilot turn writes an `AI_COPILOT_REQUEST` audit record and an
  `ai_usage` log entry (`feature=copilot_chat`).
- The underlying typed tools also log `AI_TOOL_CALL` / `tool_execution` entries,
  so every read is attributable to a user, organization, and warehouse.

## For users (store staff / managers)

Open **AI** in the sidebar to open the Copilot. Pick a warehouse, then ask a
question. Example questions:

- `What is the stock of item AI2-001?`
- `What is the total stock value?`
- `Am I below the reorder point?`
- `Show me recent movements for item AI2-001.`
- `Which warehouses can I access?`
- `Show me anomalies in this warehouse.`
- `What should I count next?`
- `Give me an audit variance insight.`

### Security hardening
- **Rate limiting:** per-organization limit via the `ai.rate_limit_per_minute` system setting (default 60/min, sliding window keyed by org+user). Over-limit calls return `429` with `Retry-After: 60`.
- **Security headers:** every AI response carries `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`, and a restrictive `Content-Security-Policy` (`frame-ancestors 'none'`).
- **Payload limits:** oversized `args` payloads are rejected (`400`).
- **Tool allow-list:** only registry tools may be invoked; unknown tools return `400` and prompt-injection attempts never write inventory.
- **Data minimization:** usage logs store only tool names, labels and latency — never user prompts or inventory quantities.

### Answer labels (always shown)
Every answer is tagged so you can tell fact from prediction:

| Label | Meaning |
|-------|---------|
| **FACT** | A direct reading from the inventory ledger (stock, movements, item master). |
| **CALCULATION** | A computed summary (valuation, reorder status) built from existing data. |
| **FORECAST** | Advisory demand projection — never presented as historical fact. |
| **SUMMARY** | A clarifying question or list of available tools/questions. |

.### AI-2 / AI-3 / AI-4 / AI-5 / AI-6 / AI-8 / AI-9 capabilities
| Capability | Tool (API) | Label | Notes |
|---|---|---|---|
| Accessible warehouses | `get_accessible_warehouses` | SUMMARY | Global; scoped to the user's warehouses. |
| Stock levels | `get_current_stock` | FACT | Warehouse-scoped. |
| Item master | `get_item_info` | FACT | Requires `ITEM_VIEW`. |
| Movements / history | `get_item_movements` | FACT | Bounded to 50 recent records. |
| Valuation | `get_stock_valuation` | CALCULATION | Sum `qty × unit_cost`. |
| Reorder status | `get_reorder_status` | CALCULATION | Reuses `reorder_recommendations`. |
| Reorder plan + explanations | `get_reorder_plan` | CALCULATION | Per-item explanation + suggested quantity. |
| Slow / dead stock | `get_slow_stock` | CALCULATION | Scored; review/write-down recommendation. |
| Search (parsed filters) | `search_items` | SUMMARY | No raw SQL; filters parsed server-side. |
| Inventory summary | `get_inventory_summary` | SUMMARY | Statistically-derived (no LLM dependency). |
| Demand forecast | `get_demand_forecast` | FORECAST | 30-day ISSUE consumption average. |
| Stockout prediction | `predict_stockout` | CALCULATION | Days-of-cover + HIGH/MEDIUM/LOW/UNKNOWN; `insufficient_data` when no history. |
| Forecast backtest | `backtest_forecast` | CALCULATION | MAPE/accuracy over a train/test split. |
| Forecast dashboard | `forecast_dashboard` | CALCULATION | Per-item rollup; insufficient-data states shown. |
| Anomaly scan (overstock/understock) | `get_anomalies` | CALCULATION | Reuses `detect_anomalies` against item minimum/maximum policy. |
| Cycle-count priority | `get_cycle_count_priority` | CALCULATION | Ranks items to count next by variance, book value, and overdue scheduled counts. |
| Anomaly / audit insight | `get_anomaly_audit_insight` | SUMMARY | Neutral management insights from anomalies + count discrepancies. |
| Document intake (invoice/PO/GRN/requisition/warranty) | `intake_document` | SUMMARY | CPU-first extraction + confidence; human-confirmed receiving draft (POST /api/stock/). |
| Receiving draft handoff | `review_receiving_draft` | SUMMARY | Confirmed receiving handoff for a reviewed document draft. |
| Supplier performance analytics | `get_supplier_performance` | CALCULATION | On-time delivery, lead-time distribution, quality signals from receipts. |
| Multi-warehouse redistribution plan | `get_redistribution_plan` | CALCULATION | Transfer/reorder recommendations ranked by value; read-only, never auto-executes. |
| Report handoff | `get_report_plan` | SUMMARY | Returns a payload for `POST /reports/inventory/` (CSV/XLSX/PDF); the report endpoint enforces controls. |
| Restock requisition | `create_requisition_handoff` | SUMMARY | Returns a payload to create a requisition via `POST /requisitions/` (`REQUISITION_CREATE` enforced there); the AI never creates requisitions directly. |

All tools are read-only (no DB/SQL/ORM writes from the AI layer) except that analytical tools may persist an `AIInsight` audit record. `predict_stockout`, `backtest_forecast`, and `forecast_dashboard` are CPU-first and work without an external provider or API key.

### Notes
- The Copilot is **read-only**. It cannot create, move, or adjust stock.
- If you ask about an item without providing an item id, or a warehouse you
  haven't selected, the Copilot replies with a clarifying SUMMARY.
- Asking about a warehouse outside your assignment returns an authorization
  error (the system cannot confirm your access).
