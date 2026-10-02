Implement Stage-2 Phase 2.2 — Complete Tool Registry.

Read Phase 2.2 documentation and inspect the actual existing services.

Add typed inventory tools that call existing backend services where available:
READ:
search_items, get_item, get_warehouses, get_locations, get_current_stock,
get_available_stock, get_stock_by_warehouse, get_stock_by_location,
get_item_movements, search_requisitions, search_transfers, search_audits,
get_forecast, get_reorder_recommendations, get_anomalies, get_reports.

PROPOSAL:
prepare_requisition, prepare_reservation, prepare_stock_issue,
prepare_stock_return, prepare_transfer, prepare_transfer_receipt,
prepare_stock_adjustment, prepare_audit, prepare_audit_adjustment.

Rules:
- proposal tools must NOT execute writes;
- validate all inputs;
- enforce permission/org/warehouse/location scope;
- return structured outputs;
- reuse existing domain services;
- do not invent missing domain behavior;
- write tool contracts must explicitly indicate confirmation requirement;
- add tests for each tool family.

Do not start Phase 2.3.
