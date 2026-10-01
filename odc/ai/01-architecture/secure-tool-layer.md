# Secure Tool Layer

The following typed capabilities are examples of the initial allow-list:

- `get_accessible_warehouses`
- `search_items`
- `get_current_stock`
- `get_stock_by_warehouse`
- `get_stock_by_location`
- `get_stock_valuation`
- `get_item_movements`
- `get_reorder_items`
- `get_top_issued_items`
- `get_demand_history`
- `get_monthly_snapshot`
- `get_audit_variance`
- `get_transfer_status`
- `get_requisition_status`

Each tool must have:
- typed input schema;
- explicit required permission;
- explicit scope behavior;
- bounded result size;
- server-side filtering;
- deterministic errors;
- audit metadata.

The LLM must not be allowed to invent tool names or arbitrary parameters. Unknown tool calls are rejected.
