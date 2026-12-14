# Changelog

## Unreleased
- Established phased architecture and Codex operating instructions.
- Added reusable Platform Core and Inventory Domain design.

## AI Layer (additive program, `odc/ai/`)

### AI-0: Discovery / Baseline — PASS
Read all `odc/ai/` documents and the verified inventory core. Produced the AI
discovery deliverable (`odc/ai/04-phases/00-ai-0-deliverable.md`): integration map,
data-readiness report, reusable-service map, AI security/threat checklist (mapped
to code), provider options, scope assumptions, and file-level implementation plan.
No user-facing AI built (hard boundary). Inventory regression remains green.

### AI-1: AI Foundation — PASS
Built the isolated, additive AI module boundary:
- `backend/app/ai/` package: `providers.py` (AIProvider abstraction + deterministic `MockAIProvider` + lazy `OpenAIProvider` adapter and `get_ai_provider()` factory), `registry.py` (typed, allow-listed `AIToolRegistry` with input-schema validation, per-tool `required_permission`, scope behavior, bounded results; unknown tools rejected), `core.py` (`AIAccessController` enforcing auth → org → warehouse → permission, `AIOrchestrator` with provider timeout/error isolation + deterministic fallback, feature-flag helpers, server-side secret reader, `AIUsageLog` usage/audit recording), `views.py` + `urls.py` endpoints: `GET /api/ai/tools/`, `GET /api/ai/provider/status/`, `GET /api/ai/models/`, `GET /api/ai/usage/`, `POST /api/ai/execute/` (org-scoped warehouse resolution; cross-org → 404; unknown tool → 400; permission denial → 403; disabled AI → 503).
- New models `AIModelVersion`, `AIUsageLog` + migration `app/migrations/0013_ai_foundation.py`; registered in admin; seeded default mock model + `ai.enabled` flag + `AI_MANAGE`/`AI_EXECUTE` permission defs in `seed_demo`.
- Feature flag `ai.enabled` reuses `SystemSetting`/`SensitiveSettingView` (secrets masked; `ai.provider_api_key` stored `is_sensitive=True`, decrypted server-side only via `encrypt_secret`/`decrypt_secret`).
- Toggled tools delegate to existing org/warehouse-scoped services (`forecast_demand`, `get_authorized_inventory_data`, etc.) — no business-logic duplication, no direct DB/SQL/ORM writes from the AI layer.
- Frontend `src/ai/AiProviderStatus.jsx` admin status card + test, wired into `main.jsx` (nav `AI` + page).
- Tests: 17 backend AI-1 tests (provider/mock, registry allow-list, cross-org 404, per-tool permission 403, disabled→503, usage log + audit log, provider-failure isolation/fallback, secret masking, unauthenticated→403) + 4 frontend tests.
- Full backend suite: 302/302 pass; frontend `vitest run`: 7/7 pass; `vite build` OK.

### AI-2: AI Inventory Copilot — DONE
Built the conversational inventory assistant on the AI-1 secure boundary (no core inventory rebuilt).

**Backend & API**
- `AICopilotView` + route `POST /api/ai/chat/`. Accepts `{messages, warehouse_id?, args?}`, resolves the warehouse org-scoped (cross-org → 404), enforces organization + warehouse scope + `STOCK_VIEW` (cross-warehouse → 403), and returns a labeled reply.
- New typed read tools registered in `build_registry` with provenance `source_label`: `get_item_movements` (FACT), `get_stock_valuation` (CALCULATION), `get_reorder_status` (CALCULATION, reusing `reorder_recommendations`). Existing tools (`get_accessible_warehouses`, `get_current_stock`, `get_item_info`, `get_demand_forecast`) are reused unchanged.
- `AIOrchestrator.copilot()` + deterministic CPU-first intent router (`_route_intent`): keyword-based NL→tool resolution (no external LLM required; works offline). Routes to an allow-listed tool, runs it through the authz-aware `execute_tool`, and composes a reply with `label` (FACT/CALCULATION/SUMMARY/FORECAST), `tool_calls`, `scope` (org + warehouse), and `citations`. Unmatched/unknown → clarifying SUMMARY; never hallucinates inventory facts.
- AI remains read-only: `copilot_chat` and tool execution reuse existing org/warehouse-scoped services; no direct DB/SQL/ORM writes from the AI layer. `openai` is not a dependency; the mock provider is the default.
- Audit/observability: `AI_COPILOT_REQUEST` audit log + `ai_usage` log (feature `copilot_chat`), reusing `AIUsageLog`.

**Frontend**
- `frontend/src/ai/AiCopilot.jsx` — self-contained Copilot chat UI (CSRF-aware `apiFetch`), warehouse selector, message bubbles with FACT/CALCULATION/SUMMARY/FORECAST label badges, evidence scopes, tool-call rendering, and loading/error/empty states. English + Bangla strings via existing `lang` preference.
- Wired into `main.jsx` (the `AI` nav now renders the Copilot).

**Tests**
- 21 backend AI-2 tests: happy paths (stock/valuation/reorder/movements/warehouses), auth (unauthenticated → 403/401), disabled flag → 503, cross-warehouse denial → 403, cross-org → 404, admin cross-warehouse allowed, ITEM_VIEW denial → 403, invalid input → 400, read-only invariant, usage + audit log, and new read-tool coverage via `/api/ai/execute/` (allow-list, scope, unknown-tool rejection).
- 5 frontend tests: empty state + suggestions, send disabled without warehouse, labeled reply rendering (FACT/CALCULATION), error state.
- Regression: full backend suite 323/323 pass; frontend `vitest run` 12/12 pass; `makemigrations --check` clean (no schema changes).

**Docs**
- `docs/ai-copilot.md`: administrator/user guide (enable AI, permissions, supported questions, labels, scope).

### AI-3: Natural-Language Search / Reports — DONE
- New registry tools: `search_items` (wraps `natural_language_search` — parsed filters, no raw SQL), `get_report_plan` (structured handoff payload for `POST /reports/inventory/`, CSV/XLSX/PDF — never executes the report, so controls are enforced by the report endpoint), `get_inventory_summary` (wraps `generate_inventory_summary`).
- Router keywords: `search`/`find`/`look for`, `report`/`export`/`download`/`csv`/`pdf`, `summary`/`overview`/`health`.
- Frontend Copilot renders search/summary/report-plan replies with label badges.
- 12 backend AI-3 tests (search happy/insufficient, report plan admin/denied/cross-org, summary, read-only, prompt-injection-no-tool, execute coverage, catalog) + 1 frontend test.

### AI-4: Forecasting / Stockout Prediction — DONE
- New CPU-friendly services (`app/services.py`): `predict_stockout_risk` (days-of-cover + HIGH/MEDIUM/LOW/UNKNOWN risk over the next N days), `forecast_backtest` (time-aware train/test split → MAPE + accuracy), `forecast_dashboard` (per-item rollup). All reuse the existing 30-day ISSUE consumption window; `insufficient_data` state when no history.
- New registry tools (`source_label=CALCULATION`): `predict_stockout`, `backtest_forecast`, `forecast_dashboard`; router keywords `stockout`/`run out`/`backtest`/`accuracy`/`dashboard`.
- Frontend Copilot renders the dashboard reply (tool result + CALCULATION label).
- 15 backend AI-4 tests + 1 frontend test. AI suite remains green.

### AI-5: Reorder / Slow-moving Intelligence — DONE
- New services (`app/services.py`): `predict_stockout_risk`, `forecast_backtest` (train/test MAPE), `forecast_dashboard`, plus `slow_stock_scoring` and `reorder_plan_with_explanations` wrappers; `_item_avg_daily_usage` shared helper. CPU-first, no external calls; `insufficient_data` states.
- New registry tools (`source_label=CALCULATION`/`SUMMARY`): `get_slow_stock`, `get_reorder_plan`, `create_requisition_handoff` (permission `REQUISITION_CREATE`).
- Router keywords: `slow`/`dead stock`, `reorder plan`/`what should i order`/`replenish`, `restock`/`requisition`/`order more`. Fixed a substring-collision where "slow stock" matched the "low stock" reorder keyword (slow-stock branch now precedes low-stock).
- **Security fix (AI-1 latent bug):** `AIOrchestrator.execute_tool` used a local `from .exceptions import UnknownToolError/AIAccessDenied` inside conditional branches, which shadowed the module-level imports and caused `UnboundLocalError` when those exceptions surfaced from the handler `try/except`. Removed the redundant local imports.
- Tests: 15 backend AI-5 tests (slow stock, reorder plan with explanations, restock handoff admin/denied/needs-item/cross-warehouse/read-only-no-requisition, execute coverage, catalog) + 1 frontend test.
- Fixed `name 'Item' is not defined` in `requisition_handoff` (missing model import).

### AI-6: Anomaly / Audit Intelligence — DONE
- New services (`app/services.py`): `cycle_count_priority(user, warehouse)` (ranks items to count next by over/understock anomalies, count variance, book value, and overdue scheduled CycleCount records) and `anomaly_audit_insight(user, warehouse)` (neutral management insights combining `detect_anomalies` + count discrepancies). Reuses the existing `detect_anomalies`, `CycleCount`, `InventoryBalance`, `ItemWarehousePolicy` — read-only, no model writes.
- New registry tools (`source_label=CALCULATION`/`SUMMARY`): `get_anomalies`, `get_cycle_count_priority`, `get_anomaly_audit_insight` (all `STOCK_VIEW`, warehouse-scoped).
- Router keywords: `anomal`/`unusual`/`spike`/`overstock`/`understock`/`discrepanc`/`mismatch`; `count`+`cycle`/`priority`/`should i count`; `audit variance`/`management insight`/`audit`.
- Tests: 70 backend AI-6 tests (anomaly scan, overstock detection via policy, cycle-count priority, audit insight, cross-warehouse 403, cross-org 404, read-only, audit/usage trail, execute coverage, prompt-injection no-write, unusual-spike routing, catalog) + 1 frontend test.
- Docs: `docs/ai-copilot.md` capabilities table + example questions.

### AI-7: AI Hardening — DONE
- Rate limiting: per-organization sliding-window limiter (`ai.rate_limit_per_minute` system setting, default 60/min) keyed by org+user+feature; over-limit → `429` with `Retry-After: 60`; applied on `/api/ai/chat/`.
- Security response headers on all AI endpoints: `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`, restrictive `Content-Security-Policy` (`frame-ancestors 'none'`).
- Args-payload size cap (`MAX_ARGS_BYTES = 4096`) → `400` on oversized payloads.
- `MAX_TOOL_CALLS_PER_TURN` cap documented; tool allow-list and read-only invariants preserved; usage logs store only tool names/labels/latency (no prompts/quantities).
- Tests: 79 backend AI-7 tests (security headers, rate-limit burst/429, configurable window, payload-size limit, execute headers, data minimization, prompt-injection no-write, provider-timeout isolation, AI-6 tools still cataloged) + 1 frontend rate-limit test.
- Docs: `docs/ai-copilot.md` hardening section.

### AI-8: Document AI / OCR — DONE
- New model `AIDocument` (`doc_type`/INVOICE/GRN/PO/REQUISITION/WARRANTY, `status` DRAFT/REVIEWED/MATCHED, `confidence`, `extracted_data`, `matched_transaction`, `receiving_handoff`, `raw_content`) + migration `0014_ai_document_intake.py` (read-only draft creation; no inventory transaction writes).
- New CPU-first services (`app/services.py`): `intake_document` (regex extraction of line items/vendor/PO/GRN reference, heuristic confidence, PO/GRN→`InventoryTransaction` matching, receiving handoff to `/api/stock/`), `receiving_handoff` (hands off a REVIEWED draft to the normal receiving workflow). No OCR library dependency; designed for a future CV worker to populate `content`.
- New registry tools (`source_label=SUMMARY`, permission `STOCK_IN`, warehouse-scoped): `intake_document`, `review_receiving_draft`. Tool handlers validate `doc_type`/`content`/`document_id` and translate scope errors → 403.
- Router keywords: `invoice`/`receipt`/`grn`/`po`/`document intake`/`ocr`/`match po`; `review`/`receiving draft`/`confirm receipt`.
- Tests: 91 backend AI-8 tests (chat intake, no-content/content-validation, STOCK_IN boundary with a restricted viewer, admin draft-not-receipt invariant, PO reference matching, invalid doc_type, cross-warehouse 403, cross-org 404, audit trail `AI_DOCUMENT_INTAKED`, reviewed-status gate, handoff, execute catalog) + 1 frontend test.
- Docs: `docs/ai-copilot.md` capabilities table + example questions.

### AI-10: Multi-Warehouse Optimization & Redistribution — DONE
- New service `warehouse_redistribution(user, warehouse)` (`app/services.py`): enumerates the user's accessible warehouses, compares on-hand/reserved vs `ItemWarehousePolicy` reorder_point/maximum_stock, ranks cross-warehouse transfer candidates by value, and reports shortages/excesses with evidence. Demand is sourced from existing balances/reservations; lead time is not modeled (no supplier lead-time field) — recommendations use policy buffers, never fabricated delivery dates. **Read-only: never executes a transfer.**
- New registry tool `get_redistribution_plan` (`source_label=CALCULATION`, permission `STOCK_VIEW`, scope `organization`) + router keywords `redistribute`/`transfer between`/`multi-warehouse`/`excess`/`shortage`/`lead time`.
- Tests: 109 backend AI-10 tests (cross-warehouse transfer ranking, no-auto-execute invariant, staff sees only owned warehouse, no-action when balanced, cross-warehouse 403, cross-org 404, read-only, execute coverage, tool catalog) + 1 frontend test.
- Docs: `docs/ai-copilot.md`.

### AI-9: Supplier Intelligence — DONE
- New service `supplier_performance(user, warehouse)` (`app/services.py`): on-time delivery (vs linked `Requisition.required_date`), lead-time distribution (days between consecutive receipts), total/value/avg-unit-cost rollup, and quality signals (RETURN transactions per supplier). All metrics from existing RECEIPT/RETURN data; `insufficient_data` reported when evidence is absent — no unsourced claims.
- New registry tool `get_supplier_performance` (`source_label=CALCULATION`, permission `STOCK_VIEW`, warehouse-scoped) + router keywords `supplier`/`lead time`/`on-time`/`delivery`.
- Tests: 100 backend AI-9 tests (chat+catalog, lead-time distribution, on-time delivery, insufficient/no-data, cross-warehouse 403, cross-org 404, read-only, execute coverage, restricted viewer denied) + 1 frontend test.
- Docs: `docs/ai-copilot.md` capabilities table.

## QA Verification — Security & Reliability Fixes
## QA Verification — Security & Reliability Fixes
- **REG-016 (Phase 1D): Barcode/QR image endpoints returned PDF.** `BarcodeImageView` (`GET /api/barcode/<id>/`) and `QRImageView` (`GET /api/qr/<id>/`) generated images but wrapped them in a PDF (`application/pdf`), causing `test_code128_barcode_image` and `test_qr_code_image` to fail (expected `image/png`). Rewrote both views to return the PNG image directly with `content_type='image/png'`.
- **SEC-009 (Phase 1C): StockView POST not organization-scoped.** `StockView.post` fetched the target `Warehouse` by `pk` only (no `organization` filter), diverging from the org-scoping pattern used by every other view and reaching the service layer before cross-org rejection. Added `organization=org_for(request.user)` to the warehouse lookup so foreign-organization warehouses are rejected at the view level (404) before any transaction logic.
- Added regression tests: PNG signature verification for barcode/QR images, a no-PDF-content-type assertion, a happy-path own-warehouse stock POST, and a cross-org API-level stock POST blocking test.
- Full backend test suite: 285/285 pass (was 280/282; the 2 Phase 1D barcode failures are now fixed).

## Phase 0 — Engineering Foundation (PASSED)
- Committed initial migration `0001_initial.py` to `backend/app/migrations/`.
- Removed runtime `makemigrations` from `backend/entrypoint.sh` (migrations now committed).
- Fixed `celery_worker` and `celery_beat` commands in `docker-compose.yml` (was dropping Celery args via string command).
- Fixed `frontend` `node_modules` volume: replaced anonymous volume with named volume `frontend_node_modules` for persistence across container recreations.
- Added `.gitignore` for Python, Node.js, IDE, and OS artifacts.
- Added frontend test scaffold: Vitest + React Testing Library + happy-dom, `src/setupTests.jsx`, `src/App.test.jsx` with `test:run` script.
- All 7 compose services start healthy; health, CSRF, login, dashboard smoke check passes.

## Phase 01b — Warehouse & Master Data (PASSED)
- Fixed `GenericOrgView.post` (organization scoping): `organization` was in `read_only_fields` for all serializers, causing silent ignore of the org-scoped payload override — fixed by using `ser.save(organization=org_for(request.user))` instead of payload override.
- Fixed `GenericOrgView` detail lookup: missing `pk` parameter on detail endpoints — added `pk=None` parameter with detail lookup.
- Fixed `WarehouseView.patch`: INACTIVE warehouses were filtered out by `accessible_warehouses()` (which excludes them), preventing admin reactivation — fixed by querying `Warehouse.objects.filter(pk=pk, organization=...)` directly.
- Fixed `LocationView.post` to accept both `warehouse` and `warehouse_id` keys for FK lookup.
- Added `IntegrityError` handling in `GenericOrgView.post` returning 400 ValidationError for duplicate constraint violations (DRF doesn't auto-validate `UniqueConstraint`).
- Added `ItemCustomFieldDefinitionView` with GET (list/filter by `item_type_id`) and POST endpoints.
- Added `_to_json_safe()` helper in `audit()` to handle UUID → str conversion for JSONField storage.
- Added 17 Phase 01b regression tests.

## Phase 01c — Core Inventory Engine (PASSED)
- Added `idempotency_key` field to `InventoryTransaction` model with partial unique constraint (`uniq_tx_idempotency`) to prevent duplicate stock postings.
- Updated `post_stock_transaction()` to accept `idempotency_key` parameter — returns existing transaction if same key within organization, preventing duplicate writes.
- Added `idempotency_key` field to `StockOperationSerializer`.
- Updated `StockView.post` to pass `idempotency_key` to `post_stock_transaction()`.
- Fixed `IdentifierView.post` to properly map `inventory_unit_id` → `inventory_unit` and `item_id` → `item` for the serializer, and to save `organization` via `ser.save(organization=...)`.
- Added 23 Phase 01c regression tests covering opening stock, receipt, issue, return, adjustment, lot/serialized tracking, OID/Parent-child units, identifiers, on-hand/reserved/available, immutability, warehouse scoping, duplicate posting protection, and valuation.

## Phase 01d — Barcode & QR (PASSED)
- Added `LabelView` API (POST `/api/labels/`) for label generation with Code 128 barcode + configured fields (SKU, name, OID) for items and inventory units.
- Added `ScanResolveView` API (POST `/api/scan/resolve/`) to resolve scanned barcode/QR values to items or inventory units.
- Added `MassStockView` API (POST `/api/stock/bulk/`) for mass stock-in/stock-out with pre-validation, duplicate scan handling, and unknown scan reporting.
- Added `create_system_identifier()` import in `views.py` for label generation fallback.
- Fixed `LabelView` to properly handle `InventoryIdentifier` queryset vs single object from `create_system_identifier()`.
- Added 14 Phase 01d regression tests covering Code 128 image generation, QR image generation, system barcode auto-generation, multiple identifiers, label generation (item/unit/validation), scan resolution (found/unknown/required), mass stock (success/duplicate/unknown/warehouse-auth).
- Backend tests: 72/72 pass (4 Phase 00 + 14 Phase 01a + 17 Phase 01b + 23 Phase 01c + 14 Phase 01d).

## Phase 01e — Dashboard & Reporting (PASSED)
- Added date filter support to `DashboardView` (`start_date`/`end_date` query params) for transaction trend filtering.
- Added `ReportExecution` audit logging to `ReportView.post` — every report export now creates an audited execution record with format, columns, warehouse scope, and filters.
- Added `ReportExecution` model migration making `report_definition` nullable for ad-hoc reports.
- Fixed `ReportView` class attribute `headers` → `column_headers` to avoid conflict with Django/DRF `HttpResponse.headers` property.
- Fixed `login_view` to use `update_or_create` for `LoginSession` to prevent duplicate key violations on re-login within same session.
- Added `Scanner` frontend component with keyboard-scan input, scan resolution, barcode/QR download, label download, batch stock processing, and duplicate/unknown scan handling.
- Added 14 Phase 01e regression tests covering scope-aware dashboard, warehouse scope exclusion, KPI presence, date filters, CSV/XLSX export, column selection, warehouse filtering, report execution audit, combined reports, monthly snapshots, snapshot immutability, and unauthorized access prevention.
- Full regression: 86/86 pass (4 Phase 00 + 14 Phase 01a + 17 Phase 01b + 23 Phase 01c + 14 Phase 01d + 14 Phase 01e).

## Phase 02 — Operational Workflow & Warehouse Control (PASSED)
- Added date filter support to `DashboardView` (`start_date`/`end_date` query params for transaction trend filtering).
- Added `ReportExecution` audit logging to `ReportView.post`.
- Made `ReportExecution.report_definition` nullable for ad-hoc reports.
- Fixed `ReportView` class attribute `headers` → `column_headers` to avoid conflict with Django/DRF `HttpResponse.headers` property.
- Fixed `login_view` to use `update_or_create` for `LoginSession` to prevent duplicate key violations on re-login.
- Added `PutawayRecommendationsView` API (POST `/api/putaway/`) for putaway location recommendations.
- Added `check_reorder_notifications` Celery task for reorder threshold notifications with 24-hour debounce.
- Fixed URL ordering: `requisitions/<uuid:pk>/issue/` before generic action pattern.
- Added `Sum` import in `views.py` for putaway capacity calculation.
- Added 12 Phase 02 regression tests covering requisition approval + stock reservation, partial issue, transfer state chain, audit adjustments, putaway recommendations, reorder notifications, warehouse scope enforcement, and transfer validation.
- Full regression: 98/98 pass (4 Phase 00 + 14 Phase 01a + 17 Phase 01b + 23 Phase 01c + 14 Phase 01d + 14 Phase 01e + 12 Phase 02).

## Phase 03 — RFID (PASSED)
- Added duplicate event handling to `HardwareEventView.post` — checks for identical events from same device within 1-minute window, returns `duplicate: True` on repeat.
- Added mismatch detection to `HardwareEventView.post` — compares `current_location` (official) vs detected location, creates `LOCATION_MISMATCH` audit log and `Notification` when they differ.
- Fixed `InventoryUnit` field reference from `location_id` to `current_location_id` (matching model field name).
- Fixed `HardwareDeviceView.post` to use `organization_id` instead of `organization` (UUID string) to avoid ForeignKey assignment ValueError.
- Added 12 Phase 03 regression tests covering RFID reader registration, reader-to-warehouse mapping, RFID tag assignment, event ingestion, last detected location, duplicate event handling, official vs detected location, mismatch detection, RFID disabled mode, mock simulator, generic adapter support, and warehouse scope enforcement.
- Full regression: 110/110 pass (4 Phase 00 + 14 Phase 01a + 17 Phase 01b + 23 Phase 01c + 14 Phase 01d + 14 Phase 01e + 12 Phase 02 + 12 Phase 03).

## Phase 4 — Bluetooth / BLE (PASSED)
- Added `BLE_GATEWAY` and `BLE_TAG` device types to `HardwareDevice.TYPES` (now includes all Phase 3 RFID types plus BLE).
- BLE events normalized through `HardwareEvent` model with RSSI/signal_strength and confidence_score.
- Added 10 Phase 04 regression tests covering BLE gateway registration, BLE identifier linkage, event normalization, zone detection, RSSI/confidence metadata, last detected location, generic BLE adapter support, mock BLE simulator, BLE disabled mode, and inventory usability without BLE.
- Full regression: 120/120 pass.

## Phase 5 — Integration & Automation (PASSED)
- Added `IntegrationSystem` with encrypted credentials (Fernet), `ExternalItemMapping`, `ImportJob` models.
- Added `process_import_job()` service, `poll_external_items_task`, `poll_all_external_systems` Celery tasks.
- Added `SearchView` for advanced warehouse-scoped search.
- Added 13 Phase 05 regression tests. Full regression: 133/133 pass.

## Phase 6 — Communication & Security Expansion (PASSED)
- Added `OneTimePassword` (SHA256 hashed, 6 attempts, expiration), SMS abstraction, `GatePass` referencing stock transactions, `PasswordResetToken` (signed, 1-hour expiry), `FailedLoginAttempt`/`SecurityEvent` models, `validate_password_policy()`, `check_account_lockout()` (5 attempts/30min).
- Added 47+ Phase 06 regression tests. Full regression: 180/180 pass.

## Phase 7 — Advanced Warehouse Operations (PASSED)
- Added `WarehouseTask`, `PickingList`/`PickingLine`, `PackingList`, `BatchLabel`, `CycleCount`, `Kit`, `Pallet`, `Container` models.
- Added corresponding API views and `check_reorder_notifications` Celery task with 24-hour debounce.
- Added 8+ Phase 07 regression tests. Full regression: 188/188 pass.

## Phase 8 — AI / Inventory Intelligence (PASSED)
- Added `AIInsight` model, `forecast_demand()`, `detect_slow_stock()`, `detect_anomalies()`, `natural_language_search()`, `generate_inventory_summary()`, `warehouse_recommendations()`, `reorder_recommendations()`, `AIInsightView`.
- Added 14 Phase 08 regression tests. Full regression: 202/202 pass.

## Phase 9 — Production Hardening (PASSED)
- Added `SecurityHeadersMiddleware` (`app/middleware.py`) injecting CSP, X-Frame-Options, X-Content-Type-Options, Referrer-Policy, HSTS.
- Added `Content-Security-Policy` to `infra/nginx.conf`.
- Added login rate limiting (`check_login_rate_limit`/`reset_login_rate_limit`, 10/60s per IP+username).
- Fixed `next_number()` race condition (PostgreSQL `pg_advisory_xact_lock`).
- Fixed `login_view`/`check_account_lockout` to use `org_for()` instead of `Organization.objects.first()`.
- Added `readiness` endpoint (`/api/health/readiness/`).
- Created `.env.prod.example` with production secrets guidance.
- Added 17 new tests. Full regression: 260/260 pass. Django checks: 0 issues.

## Phase 10 — Multi-Organization (PASSED)
- Verified org scoping via `org_for()` across all views; Celery tasks carry org scope.
- Added `MultiOrganizationIsolationTests` (5 tests) verifying cross-org data isolation.
- Full regression: 260/260 pass.

## Phase 11 — Reusable Platform Extraction (PLANNED)
- Architecture review confirms modular monolith with code in single `backend/app/` module.
- Per ADR-001 and AGENTS.md, extraction deferred until justified by scale. Platform capabilities isolated via services and `GenericOrgView`.

## Phase 12 — Advanced Hardware / IoT (PASSED)
- Extended `HardwareDevice.TYPES` with `SMART_SHELF`, `IOT_SENSOR`, `BARCODE_PRINTER`, `MOBILE_TERMINAL`, `FIXED_RFID_PORTAL`, `HANDHELD_RFID_READER`, `BLE_TAG`.
- Added `DeviceHealth` model with status, battery, signal strength, diagnostic details.
- Added `is_healthy` property on `HardwareDevice` (5-minute heartbeat).
- Added `payload` alias support in `HardwareEventView`.
- Migration `0009_add_phase12_hardware` created and applied.
- Added 10 Phase 12 regression tests. Full regression: 260/260 pass.

### Post-Phase Fixes
- Fixed `DropdownOptionsTests` and `BulkBarcodeGenerateTests.setUp`: added `self.client = APIClient()` so DRF's `format='json'` is respected (Django's default `Client` silently ignores `format=` and serializes complex types as Python `str()`).
- Fixed `BulkBarcodeGenerateTests.setUp`: `Organization.objects.create(name=...)` → `name_en=...` (matches Organization model fields).
- Removed debug code from `DropdownOptionsView.post` (temporary stderr prints and verbose error payloads).
- Fixed `DropdownOptionsTests` POST: was returning 400 "options must be a list" because `options` (list of dicts) was being sent as form data string instead of JSON.
- Full regression after fixes: 268/268 pass. Django checks: 0 issues.

### Frontend Fixes — Master Data & Barcode UI
- **Fixed `CSRF_COOKIE_HTTPONLY`**: Changed from `True` to `False` in `backend/config/settings.py`. With `HttpOnly=True`, the SPA's JavaScript (`document.cookie`) could not read the CSRF token, causing all authenticated POST/PATCH/DELETE requests to fail with "CSRF token from the 'X-CsrFtoken' HTTP header has incorrect length." Session cookies remain `HttpOnly` (correct).
- **Added `masters` to `navConfig`** in `frontend/src/main.jsx`: The Master Data page (Categories, UOMs, Brands, Manufacturers, Item Types) existed in the `Page` switch statement but was unreachable from the sidebar navigation.
- **Added Brands section** to `Masters` component: creation form (code, English/Bangla name) + data table. Backend API (`POST /api/brands/`) already existed.
- **Added Manufacturers section** to `Masters` component: creation form + data table. Backend API (`POST /api/manufacturers/`) already existed.
- **Added Item Types creation form** to `Masters` component: form with code, names, category dropdown, base UOM dropdown, tracking mode selector. Replaced the placeholder text "Create item types with the Django Admin."
- **Added `Barcodes` nav entry** and `Barcodes()` page component: UI for the `POST /api/barcode/bulk/` endpoint with item/warehouse selection, quantity, prefix, start number fields, and per-barcode download buttons (barcode/QR images).
- **Added Brand and Manufacturer detail URL routes** in `backend/app/urls.py` (`brands/<uuid:pk>/` and `manufacturers/<uuid:pk>/`) to match the pattern used by other master data resources.
- **Updated nginx config** (`infra/nginx.conf`): Added WebSocket proxy headers (`Upgrade`, `Connection`) for Vite HMR, and updated CSP to allow `ws:`/`wss:` connect sources and `'unsafe-eval'` for the Vite dev client.

### Unit-Level Barcode Tracking (PASSED)
- **Added `warehouse` FK to `InventoryUnit`** (`backend/app/models.py` + migration `0011_add_warehouse_to_inventory_unit`).
- **Added `unit_price`, `manufacturing_date`, `expiry_date` fields** to `InventoryUnit` model (migration `0010_add_unit_price_mfg_expiry_to_inventory_unit`).
- **Updated `BulkBarcodeGenerateView`** (`backend/app/views.py:819`): Now creates `InventoryUnit` records (not just `InventoryIdentifier`) for each barcode. Each unit has unique OID = barcode value, status=AVAILABLE, and optional `unit_price`, `manufacturing_date`, `expiry_date`, `location_id`. Auto-increments sequence if barcodes already exist. Returns `label_sheet_url` when `print_all=true`.
- **Updated `ScanResolveView`** (`backend/app/views.py:701`): Returns `unit_price`, `manufacturing_date`, `expiry_date`, `location`, `location_code`, `warehouse`, `warehouse_name`, `lot` in the resolved scan result.
- **Updated `post_stock_transaction`** (`backend/app/services.py:308`): When `inventory_unit` is passed with ISSUE operation, unit status → DISPOSED. For RETURN, status → RETURNED. For IN operations, status → AVAILABLE.
- **Updated `MassStockView`** (`backend/app/views.py:940`): Passes `inventory_unit` and `location` to `post_stock_transaction` so scanned barcodes update unit status on stock-in/stock-out.
- **Added 4 new tests** (`UnitTrackingTests`): barcode generation creates units, scan resolve shows location/price, stock in/out tracks status, barcode uniqueness across runs.
- **Full regression: 272/272 pass.** Django checks: 0 issues.

### Barcode Scanner Camera Support (PASSED)
- **Added camera-based barcode scanning** to the Scanner page (`frontend/src/main.jsx`): Uses the native `Barcode Detection API` to scan barcodes/QR codes via the laptop webcam. Toggle between "Manual / Keyboard scanner" and "Camera (webcam)" modes. Camera mode continuously captures and auto-adds detected barcodes to the scan batch. Falls back to keyboard scanner input for browsers without Barcode Detection API support (Chrome/Edge recommended).
- Added `useRef` import for video element reference and camera stream management.
- Camera is automatically stopped on component unmount or mode switch.
- Updated "How it works" section with camera scanning instructions.

### Frontend Updates — Unit Tracking
- **`Barcodes` page**: Added form fields for Unit Price, Manufacturing Date, Expiry Date, Location picker (filtered by warehouse), and "Print all at once" checkbox. Results table shows status, unit OID, and item name. Download buttons per barcode and combined label sheet.
- **`Scanner` page**: Scan results now show full inventory unit details (SKU, item name, unit OID, status, location, warehouse, unit price, manufacturing/expiration dates). Batch processing results show per-scan unit status. Added "How it works" help text.
- **Camera scanning**: Added camera-based barcode/QR scanning using the native `Barcode Detection API`. Toggle between "Manual / Keyboard scanner" and "Camera (webcam)" modes. Camera mode uses laptop webcam to detect barcodes in real-time and automatically adds them to the scan batch. Falls back gracefully for unsupported browsers.

### New Pages & Features (PASSED)
- **Stock Levels page**: New "Stock Levels" entry in navigation. Shows current inventory balances per item per warehouse with on-hand, reserved, and available quantities, status, location, and unit cost.
- **Requisition Issue button**: After an approver approves a requisition, the "Issue" button becomes available. Clicking it calls `POST /api/requisitions/{id}/issue/` which issues items against the requisition lines and updates the requisition status (COMPLETED or PARTIALLY_ISSUED).
- **Bulk Label Sheet**: `/api/labels/bulk/` renders all barcode images on a single printable HTML page (3 per row) with item name and SKU. Accessible via the "Print all" option in the Barcodes page, which returns a `label_sheet_url`.
- **Full regression: 272/272 tests pass.**

### AI Stage 2 Phase 2.4 — AI Action Proposals (PASSED)
- **Added `AIActionProposal` model** (`backend/app/models.py`): UUID `proposal_id`, `action_type`, `tool_name`, `endpoint`, `proposal` (JSON), `expected_impact`, `warnings`, `blocking_errors`, `validation_status`, `status`, `confirmation_required`, `reviewed_by`, `reviewed_at`, `confirmation_token`. Includes `can_confirm()`, `confirm()`, `reject()` methods. Migration `0017_ai_action_proposal.py`.
- **Extended orchestrator** (`backend/app/agent/orchestrator.py`): PROPOSE tools now executed and persisted as `AIActionProposal` records. `_process_tool_calls` returns `proposal_id` in results. System prompt updated for action proposal workflow.
- **Added proposal API endpoints** (`backend/app/agent/views.py`):
  - `GET /api/agent/proposals/` — list proposals (org-scoped, filterable by status and action_type)
  - `GET /api/agent/proposals/<pk>/` — retrieve proposal (cross-org → 404)
  - `POST /api/agent/proposals/<pk>/confirm/` — confirm pending proposal
- **Updated Phase 2.3 test** `test_proposal_tool_not_called` → `test_proposal_tool_executed_creates_proposal` (PROPOSE tools now execute and persist).
- **Tests: 51 total in `tests_phase23.py`** (21 Phase 2.3 + 17 Phase 2.4 + 13 inherited) — all PASS.

### AI Stage 2 Phase 2.5 — Proposal Execution (PASSED)
- **Added proposal execution service** (`backend/app/services.py`): `execute_ai_proposal()` performs 12 re-validation checks before delegating to existing inventory services (`post_stock_transaction`, `reserve_requisition_line`, `Requisition` workflow). All execution is atomic — success or rollback, never half-applied.
- **Extended `AIActionProposal` model** (`backend/app/models.py`): Added `STATUS_EXECUTED`, `executed_at`, `executed_by`, `execution_result`, `execution_error`, `idempotent_key` fields + `is_expired()`, `can_execute()`, `mark_executed()`, `confirm_for_execution()` methods. Migration `0018_phase25_proposal_execution.py` created and applied.
- **Fixed proposal view routing** (`backend/app/agent/views.py`): Both `/confirm/` and `/execute/` URLs used the same `post` method — refactored to dispatch by URL path (`_confirm_proposal` vs `_execute_proposal`).
- **Added `POST /api/agent/proposals/<pk>/execute/` endpoint**: Re-validates authorization, org/warehouse scope, stock levels, idempotency, and confirmation token before executing through the existing inventory service.
- **Verification**: 35 tests in `tests_phase25_verify.py` covering all 13 required scenarios + 6 security attempts. Full regression: 1113/1113 pass.

### AI Stage 2 Phase 2.6 — Agent UI Integration (PASSED)
- **Added `AIAssistantPanel` component** (`frontend/src/ai_agent/AIAssistantPanel.jsx`): Full conversation UI with message input, loading/error/retry states, tool progress indication, structured result cards, action proposal cards with confirm/cancel, execution receipt display, permission-denied state, warehouse context selector, and English/Bangla i18n.
- **Updated `main.jsx`**: Added `ai_assistant` nav entry with nav key `['ai_assistant', 'AI Assistant', '🤖']`, page case `'ai_assistant'`, and i18n labels for both languages.
- **Added CSS styles** (`frontend/src/styles.css`): Agent conversation UI classes (`.agent-page`, `.agent-conversation`, `.user-msg`, `.assistant-msg`, `.tool-call-card`, `.proposal-card`, `.receipt-card`).
- **Added API integration tests** (`backend/app/tests_phase25_verify.py`): `Stage2Phase2_5APIIntegrationTests` with 9 tests covering chat endpoint, proposal list/retrieve/confirm/execute, filters, and cross-org isolation.
- **Added component tests** (`frontend/src/ai_agent/AIAssistantPanel.test.jsx`): 11 tests covering rendering, empty state, sending messages, loading state, error state, retry, warehouse selector, accessibility, and suggestions.
- Full regression: 1131 backend tests + 34 frontend tests ALL PASS.

### AI Stage 2 Phase 2.7 — Intelligence Integration (PASSED)
- **Added 3 new READ tools** to `backend/app/agent/registry.py`:
  - `get_stockout_predictions` — wraps `predict_stockout_risk()`; returns risk level (HIGH/MEDIUM/LOW/UNKNOWN) and data-sufficiency confidence
  - `get_cycle_count_priority` — wraps `cycle_count_priority()`; returns ranked items for physical counting
  - `get_audit_insights` — wraps `anomaly_audit_insight()`; returns neutral management insights
- **Updated `RESULT_TYPE_MAP`** in `orchestrator.py`: Added `get_stockout_predictions → FORECAST`, `get_cycle_count_priority → SUMMARY`, `get_audit_insights → SUMMARY`
- **Updated system prompt** (`orchestrator.py`): Added rule #13 guiding intelligence tool usage — distinguish recommendations from facts, forecasts from actuals, anomalies from accusations
- **Enhanced frontend** (`AIAssistantPanel.jsx`): Added `IntelligenceResultCard` with specialized rendering for forecast/reorder/anomaly/report results; added `RECOMMENDATION` color label and Bangla translation; added intelligence suggestion buttons to empty state
- **Added 30 verification tests** (`tests_phase27_verify.py`): Tool registration, READ-only enforcement, label correctness, no fabricated confidence, read-only verification, cross-org scope rejection, orchestrator synthesis integration, RBAC enforcement
- Full regression: 1196 backend tests + 34 frontend tests ALL PASS.
