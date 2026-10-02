"""AI core: feature flags, secrets, usage logging, authorization controller,
and orchestrator with provider-failure isolation.

This module is the authorization-and-orchestration boundary. It never performs
direct DB/SQL model writes for inventory; read tools delegate to existing
server-side services that already enforce organization/warehouse scope.
"""
import time
import uuid

from .exceptions import (
    AIDisabled, AIAccessDenied, UnknownToolError, AIToolExecutionError,
)
from ..services import (
    org_for, is_super_admin, has_permission, accessible_warehouses,
    get_authorized_inventory_data, forecast_demand, reorder_recommendations,
    natural_language_search, generate_inventory_summary,
    predict_stockout_risk, forecast_backtest, forecast_dashboard,
    reorder_plan_with_explanations, slow_stock_scoring, requisition_handoff,
    detect_anomalies, cycle_count_priority, anomaly_audit_insight,
    intake_document, receiving_handoff, supplier_performance, warehouse_redistribution,
    decrypt_secret, audit,
)
from ..models import SystemSetting, Warehouse, Item, InventoryBalance, InventoryMovement, AIUsageLog


# --------------------------------------------------------------------------- #
# Feature flags & secrets (reuse SystemSetting; secrets masked at rest)
# --------------------------------------------------------------------------- #
def get_ai_setting(user, key, default=None):
    org = org_for(user)
    if org is None:
        return default
    s = SystemSetting.objects.filter(organization=org, warehouse=None, key=key).first()
    if not s:
        return default
    if s.is_sensitive:
        return default  # never expose secrets through the getter
    v = s.value_json
    if isinstance(v, dict):
        return v.get("value", default)
    return v if v is not None else default


def is_ai_enabled(user):
    val = get_ai_setting(user, "ai.enabled", False)
    if isinstance(val, bool):
        return val
    if isinstance(val, (int, float)):
        return bool(val)
    if isinstance(val, str):
        return val.strip().lower() in ("true", "1", "yes", "on")
    return False


def get_ai_provider_secret(user, key="ai.provider_api_key"):
    """Read and decrypt a provider secret. Never logged or returned to clients."""
    org = org_for(user)
    if org is None:
        return None
    s = SystemSetting.objects.filter(organization=org, warehouse=None, key=key).first()
    if not s or not s.is_sensitive:
        return None
    raw = s.value_json
    if isinstance(raw, dict):
        raw = raw.get("value")
    if not raw:
        return None
    return decrypt_secret(raw)


# --------------------------------------------------------------------------- #
# Hardening: rate limiting, turn-size cap, security headers
# --------------------------------------------------------------------------- #
MAX_TOOL_CALLS_PER_TURN = 1
MAX_ARGS_BYTES = 4096


def get_ai_rate_limit(user):
    """Configurable per-organization request limit (per minute). Defaults to 60."""
    limit = get_ai_setting(user, "ai.rate_limit_per_minute", 60)
    try:
        limit = int(limit)
    except (TypeError, ValueError):
        limit = 60
    return max(1, limit)


def check_ai_rate_limit(user, feature="copilot_chat", window=60):
    """Sliding-window rate limit keyed by org+user+feature. Raises AIRateLimited."""
    from django.core.cache import cache
    from .exceptions import AIRateLimited
    org = org_for(user)
    if org is None:
        return
    limit = get_ai_rate_limit(user)
    key = f"ai:rl:{org.id}:{user.id}:{feature}"
    now = time.monotonic()
    window_key = f"{key}:t"
    recent = cache.get(window_key) or []
    recent = [t for t in recent if now - t < window]
    if len(recent) >= limit:
        raise AIRateLimited("Rate limit exceeded. Please wait and try again.")
    recent.append(now)
    cache.set(window_key, recent, timeout=window)


def ai_security_headers():
    """Security response headers applied to every AI endpoint response."""
    return {
        "X-Content-Type-Options": "nosniff",
        "X-Frame-Options": "DENY",
        "Referrer-Policy": "no-referrer",
        "Content-Security-Policy": "default-src 'self'; frame-ancestors 'none'",
    }


def log_ai_usage(user, warehouse, feature, provider, model, tool_names, status,
                 error_category="", latency_ms=0, request_id=None):
    org = org_for(user)
    AIUsageLog.objects.create(
        organization=org,
        user=user if getattr(user, "is_authenticated", False) else None,
        warehouse=warehouse,
        feature=feature,
        provider=provider,
        model=model,
        tool_names=list(tool_names or []),
        status=status,
        error_category=error_category,
        latency_ms=latency_ms,
        request_id=request_id or str(uuid.uuid4()),
        ip_address=None,
    )


# --------------------------------------------------------------------------- #
# Typed tool handlers — delegate to existing scoped services (no duplication)
# --------------------------------------------------------------------------- #
def _ensure_org(user, warehouse):
    org = org_for(user)
    if warehouse is None or warehouse.organization_id != org.id:
        from .exceptions import AIAccessDenied
        raise AIAccessDenied("Warehouse is not in the user's organization.")
    return org


def tool_get_accessible_warehouses(user, warehouse, args):
    if not is_super_admin(user) and not has_permission(user, "STOCK_VIEW"):
        from .exceptions import AIAccessDenied
        raise AIAccessDenied("Permission denied.")
    org = org_for(user)
    whs = accessible_warehouses(user)
    rows = [{"id": str(w.id), "code": w.code, "name_en": w.name_en} for w in whs if w.organization_id == org.id]
    return {"warehouses": rows}


def tool_get_current_stock(user, warehouse, args):
    org = _ensure_org(user, warehouse)
    if not is_super_admin(user) and not has_permission(user, "STOCK_VIEW", warehouse):
        from .exceptions import AIAccessDenied
        raise AIAccessDenied("Permission denied.")
    data = get_authorized_inventory_data(user, warehouse)
    item_id = args.get("item_id")
    if item_id:
        data["balances"] = [b for b in data["balances"] if b["item_id"] == str(item_id)]
    return data


def tool_get_item_info(user, warehouse, args):
    org = org_for(user)
    item_id = args.get("item_id")
    if not item_id:
        from .exceptions import AIAccessDenied
        raise AIAccessDenied("item_id is required.")
    item = Item.objects.filter(pk=item_id, organization=org).first()
    if not item:
        from .exceptions import AIAccessDenied
        raise AIAccessDenied("Item not found in scope.")
    if not is_super_admin(user) and not has_permission(user, "ITEM_VIEW", warehouse):
        from .exceptions import AIAccessDenied
        raise AIAccessDenied("Permission denied.")
    return {
        "id": str(item.id), "sku": item.sku, "name_en": item.name_en,
        "name_bn": item.name_bn, "tracking_mode": item.item_type.tracking_mode,
    }


def tool_get_forecast(user, warehouse, args):
    from ..models import InventoryUnit  # noqa: F401 (kept for future unit-scoped forecast)
    if not is_super_admin(user) and not has_permission(user, "STOCK_VIEW", warehouse):
        from .exceptions import AIAccessDenied
        raise AIAccessDenied("Permission denied.")
    _ensure_org(user, warehouse)
    item_id = args.get("item_id")
    if not item_id:
        from .exceptions import AIAccessDenied
        raise AIAccessDenied("item_id is required.")
    item = Item.objects.filter(pk=item_id, organization=org_for(user)).first()
    if not item:
        from .exceptions import AIAccessDenied
        raise AIAccessDenied("Item not found in scope.")
    days_ahead = int(args.get("days_ahead", 14))
    result = forecast_demand(user, warehouse, item, days_ahead=days_ahead)
    # Label as forecast (never presented as historical fact).
    result["output_label"] = "FORECAST"
    return result


def tool_get_item_movements(user, warehouse, args):
    """Recent inventory movements for an item in scope (fact/history)."""
    org = _ensure_org(user, warehouse)
    if not is_super_admin(user) and not has_permission(user, "STOCK_VIEW", warehouse):
        raise AIAccessDenied("Permission denied.")
    item_id = args.get("item_id")
    if not item_id:
        raise AIAccessDenied("item_id is required.")
    item = Item.objects.filter(pk=item_id, organization=org).first()
    if not item:
        raise AIAccessDenied("Item not found in scope.")
    limit = min(int(args.get("limit", 20) or 20), 50)
    qs = InventoryMovement.objects.filter(
        transaction__organization=org, warehouse=warehouse, item=item
    ).select_related("location").order_by("-occurred_at")[:limit]
    movement_type = args.get("movement_type")
    if movement_type:
        qs = qs.filter(movement_type=movement_type)
    rows = [
        {
            "id": str(m.id),
            "transaction_number": m.transaction.number,
            "movement_type": m.movement_type,
            "occurred_at": m.occurred_at,
            "quantity": float(m.quantity),
            "unit_cost": float(m.unit_cost),
            "total_value": float(m.total_value),
            "location_code": m.location.code if m.location else None,
        }
        for m in qs
    ]
    return {"item_id": str(item.id), "sku": item.sku, "name_en": item.name_en,
            "movements": rows, "count": len(rows)}


def tool_get_stock_valuation(user, warehouse, args):
    """Total book valuation of on-hand stock for a warehouse (calculation)."""
    org = _ensure_org(user, warehouse)
    if not is_super_admin(user) and not has_permission(user, "STOCK_VIEW", warehouse):
        raise AIAccessDenied("Permission denied.")
    from django.db.models import Sum
    balances = InventoryBalance.objects.filter(
        organization=org, warehouse=warehouse
    ).select_related("item").all()
    by_item = []
    total_value = 0
    total_qty = 0
    for b in balances:
        value = float(b.quantity) * float(b.unit_cost)
        by_item.append({
            "item_id": str(b.item_id), "sku": b.item.sku, "name_en": b.item.name_en,
            "quantity": float(b.quantity), "unit_cost": float(b.unit_cost), "value": value,
        })
        total_value += value
        total_qty += float(b.quantity)
    by_item.sort(key=lambda r: r["value"], reverse=True)
    return {"warehouse_id": str(warehouse.id), "total_quantity": total_qty,
            "total_value": total_value, "lines": by_item[:50]}


def tool_get_reorder_status(user, warehouse, args):
    """Reorder-status summary reusing the existing recommendation service (calculation)."""
    org = _ensure_org(user, warehouse)
    if not is_super_admin(user) and not has_permission(user, "STOCK_VIEW", warehouse):
        raise AIAccessDenied("Permission denied.")
    result = reorder_recommendations(user, warehouse)
    result["output_label"] = "CALCULATION"
    return result


def tool_search_items(user, warehouse, args):
    """Natural-language item search reusing the existing parsed-filter service.

    Search is scoped to the user's accessible warehouses server-side; it never
    accepts raw SQL or builds arbitrary queries.
    """
    if not is_super_admin(user) and not has_permission(user, "STOCK_VIEW"):
        from .exceptions import AIAccessDenied
        raise AIAccessDenied("Permission denied.")
    query = (args.get("query") or "").strip()
    result = natural_language_search(user, query)
    result["output_label"] = "SUMMARY"
    return result


def tool_get_report_plan(user, warehouse, args):
    """Plan a report over the existing report service without executing it.

    Returns a structured handoff (endpoint + parameters) so the UI can invoke
    the verified report endpoint. No SQL is generated here.
    """
    org = _ensure_org(user, warehouse)
    if not is_super_admin(user) and not has_permission(user, "REPORT_VIEW", warehouse):
        from .exceptions import AIAccessDenied
        raise AIAccessDenied("Permission denied.")
    fmt = (args.get("format") or "csv").lower()
    if fmt not in ("csv", "xlsx", "pdf"):
        from .exceptions import AIAccessDenied
        raise AIAccessDenied("Unsupported report format.")
    query_text = args.get("query", "")
    return {
        "endpoint": "/reports/inventory/",
        "method": "POST",
        "params": {"format": fmt, "filters": {}},
        "format": fmt,
        "query": query_text,
        "output_label": "SUMMARY",
    }


def tool_get_inventory_summary(user, warehouse, args):
    """Inventory health summary reusing the existing summary service."""
    org = _ensure_org(user, warehouse)
    if not is_super_admin(user) and not has_permission(user, "STOCK_VIEW", warehouse):
        from .exceptions import AIAccessDenied
        raise AIAccessDenied("Permission denied.")
    result = generate_inventory_summary(user, warehouse)
    if isinstance(result, dict):
        result["output_label"] = "SUMMARY"
    return result or {"output_label": "SUMMARY"}


def tool_predict_stockout(user, warehouse, args):
    """Stockout-risk prediction for an item over the next N days (calculation)."""
    org = _ensure_org(user, warehouse)
    if not is_super_admin(user) and not has_permission(user, "STOCK_VIEW", warehouse):
        from .exceptions import AIAccessDenied
        raise AIAccessDenied("Permission denied.")
    item_id = args.get("item_id")
    if not item_id:
        from .exceptions import AIAccessDenied
        raise AIAccessDenied("item_id is required.")
    item = Item.objects.filter(pk=item_id, organization=org).first()
    if not item:
        from .exceptions import AIAccessDenied
        raise AIAccessDenied("Item not found in scope.")
    days_ahead = int(args.get("days_ahead", 7) or 7)
    result = predict_stockout_risk(user, warehouse, item, days_ahead=days_ahead)
    result["output_label"] = "CALCULATION"
    return result


def tool_backtest_forecast(user, warehouse, args):
    """Time-aware forecast backtest (MAPE/accuracy) for an item (calculation)."""
    org = _ensure_org(user, warehouse)
    if not is_super_admin(user) and not has_permission(user, "STOCK_VIEW", warehouse):
        from .exceptions import AIAccessDenied
        raise AIAccessDenied("Permission denied.")
    item_id = args.get("item_id")
    if not item_id:
        from .exceptions import AIAccessDenied
        raise AIAccessDenied("item_id is required.")
    item = Item.objects.filter(pk=item_id, organization=org).first()
    if not item:
        from .exceptions import AIAccessDenied
        raise AIAccessDenied("Item not found in scope.")
    days = int(args.get("days", 30) or 30)
    result = forecast_backtest(user, warehouse, item, days=days)
    result["output_label"] = "CALCULATION"
    return result


def tool_forecast_dashboard(user, warehouse, args):
    """Per-item forecast + stockout-risk rollup for the warehouse dashboard."""
    org = _ensure_org(user, warehouse)
    if not is_super_admin(user) and not has_permission(user, "STOCK_VIEW", warehouse):
        from .exceptions import AIAccessDenied
        raise AIAccessDenied("Permission denied.")
    days_ahead = int(args.get("days_ahead", 7) or 7)
    result = forecast_dashboard(user, warehouse, days_ahead=days_ahead)
    result["output_label"] = "CALCULATION"
    return result


def tool_get_slow_stock(user, warehouse, args):
    """Slow/dead-stock scoring with recommendations (calculation)."""
    org = _ensure_org(user, warehouse)
    if not is_super_admin(user) and not has_permission(user, "STOCK_VIEW", warehouse):
        from .exceptions import AIAccessDenied
        raise AIAccessDenied("Permission denied.")
    threshold = int(args.get("threshold_days", 180) or 180)
    result = slow_stock_scoring(user, warehouse, threshold_days=threshold)
    result["output_label"] = "CALCULATION"
    return result


def tool_get_reorder_plan(user, warehouse, args):
    """Reorder recommendations with explanations (calculation)."""
    org = _ensure_org(user, warehouse)
    if not is_super_admin(user) and not has_permission(user, "STOCK_VIEW", warehouse):
        from .exceptions import AIAccessDenied
        raise AIAccessDenied("Permission denied.")
    result = reorder_plan_with_explanations(user, warehouse)
    result["output_label"] = "CALCULATION"
    return result


def tool_create_requisition_handoff(user, warehouse, args):
    """Build a restock requisition handoff payload; does not create a requisition."""
    org = _ensure_org(user, warehouse)
    if not is_super_admin(user) and not has_permission(user, "REQUISITION_CREATE", warehouse):
        from .exceptions import AIAccessDenied
        raise AIAccessDenied("Permission denied.")
    quantity = args.get("quantity")
    if quantity is None:
        from .exceptions import AIAccessDenied
        raise AIAccessDenied("quantity is required.")
    result = requisition_handoff(user, warehouse, args.get("item_id"), quantity,
                                 purpose=args.get("purpose", "Restock recommendation"))
    result["output_label"] = "SUMMARY"
    return result


def tool_get_anomalies(user, warehouse, args):
    """Stock-level anomaly scan (overstock/understock) reusing existing detection (calculation)."""
    org = _ensure_org(user, warehouse)
    if not is_super_admin(user) and not has_permission(user, "STOCK_VIEW", warehouse):
        from .exceptions import AIAccessDenied
        raise AIAccessDenied("Permission denied.")
    result = detect_anomalies(user, warehouse)
    result["output_label"] = "CALCULATION"
    return result


def tool_get_cycle_count_priority(user, warehouse, args):
    """Prioritize items for the next physical cycle count (calculation)."""
    org = _ensure_org(user, warehouse)
    if not is_super_admin(user) and not has_permission(user, "STOCK_VIEW", warehouse):
        from .exceptions import AIAccessDenied
        raise AIAccessDenied("Permission denied.")
    limit = int(args.get("limit", 50) or 50)
    result = cycle_count_priority(user, warehouse, limit=limit)
    result["output_label"] = "CALCULATION"
    return result


def tool_get_anomaly_audit_insight(user, warehouse, args):
    """Anomaly/audit-variance intelligence and management insights (summary)."""
    org = _ensure_org(user, warehouse)
    if not is_super_admin(user) and not has_permission(user, "STOCK_VIEW", warehouse):
        from .exceptions import AIAccessDenied
        raise AIAccessDenied("Permission denied.")
    result = anomaly_audit_insight(user, warehouse)
    result["output_label"] = "SUMMARY"
    return result


def tool_get_supplier_performance(user, warehouse, args):
    """Supplier delivery/lead-time/quality analytics (calculation)."""
    org = _ensure_org(user, warehouse)
    if not is_super_admin(user) and not has_permission(user, "STOCK_VIEW", warehouse):
        from .exceptions import AIAccessDenied
        raise AIAccessDenied("Permission denied.")
    result = supplier_performance(user, warehouse)
    result["output_label"] = "CALCULATION"
    return result


def tool_get_redistribution_plan(user, warehouse, args):
    """Multi-warehouse redistribution recommendations (read-only, never executes a transfer)."""
    org = _ensure_org(user, warehouse)
    if not is_super_admin(user) and not has_permission(user, "STOCK_VIEW", warehouse):
        from .exceptions import AIAccessDenied
        raise AIAccessDenied("Permission denied.")
    try:
        result = warehouse_redistribution(user, warehouse)
    except PermissionError:
        from .exceptions import AIAccessDenied
        raise AIAccessDenied("Warehouse not accessible to user.")
    result["output_label"] = "CALCULATION"
    return result


def tool_intake_document(user, warehouse, args):
    """Secure document intake + extraction creating a human-reviewed draft (no inventory write)."""
    org = _ensure_org(user, warehouse)
    if not is_super_admin(user) and not has_permission(user, "STOCK_IN", warehouse):
        from .exceptions import AIAccessDenied
        raise AIAccessDenied("Permission denied.")
    doc_type = args.get("doc_type")
    content = args.get("content") or ""
    valid_types = ("INVOICE", "GRN", "PO", "REQUISITION", "WARRANTY")
    if doc_type not in valid_types:
        from .exceptions import AIAccessDenied
        raise AIAccessDenied("Unsupported document type.")
    if not content:
        from .exceptions import AIAccessDenied
        raise AIAccessDenied("content is required.")
    try:
        result = intake_document(user, warehouse, doc_type, content,
                                 reference=args.get("reference"), vendor_name=args.get("vendor_name"))
    except PermissionError:
        from .exceptions import AIAccessDenied
        raise AIAccessDenied("Permission denied.")
    result["output_label"] = "SUMMARY"
    return result


def tool_review_receiving_draft(user, warehouse, args):
    """Return the confirmed receiving handoff for a reviewed document draft."""
    org = _ensure_org(user, warehouse)
    if not is_super_admin(user) and not has_permission(user, "STOCK_IN", warehouse):
        from .exceptions import AIAccessDenied
        raise AIAccessDenied("Permission denied.")
    document_id = args.get("document_id")
    if not document_id:
        from .exceptions import AIAccessDenied
        raise AIAccessDenied("document_id is required.")
    try:
        result = receiving_handoff(user, warehouse, document_id)
    except PermissionError:
        from .exceptions import AIAccessDenied
        raise AIAccessDenied("Permission denied.")
    result["output_label"] = "SUMMARY"
    return result


def build_registry():
    """Construct the allowed tool set. New capabilities are registered here."""
    from .registry import AITool, AIToolRegistry
    reg = AIToolRegistry()
    reg.register(AITool(
        name="get_accessible_warehouses",
        description="List warehouses the user may operate in.",
        required_permission="STOCK_VIEW",
        scope_behavior="global",
        schema={"type": "object", "properties": {}, "required": []},
        handler=tool_get_accessible_warehouses,
    ))
    reg.register(AITool(
        name="get_current_stock",
        description="Return current on-hand/reserved/available stock, optionally filtered to an item.",
        required_permission="STOCK_VIEW",
        scope_behavior="warehouse",
        schema={"type": "object", "properties": {"item_id": {"type": "string"}, "warehouse_id": {"type": "string"}}, "required": []},
        handler=tool_get_current_stock,
    ))
    reg.register(AITool(
        name="get_item_info",
        description="Return item master details for an item in scope.",
        required_permission="ITEM_VIEW",
        scope_behavior="organization",
        schema={"type": "object", "properties": {"item_id": {"type": "string"}}, "required": ["item_id"]},
        handler=tool_get_item_info,
    ))
    reg.register(AITool(
        name="get_demand_forecast",
        description="Return a statistical demand forecast for an item (advisory, labeled FORECAST).",
        required_permission="STOCK_VIEW",
        scope_behavior="warehouse",
         schema={"type": "object", "properties": {"item_id": {"type": "string"}, "days_ahead": {"type": "integer"}}, "required": ["item_id"]},
        handler=tool_get_forecast,
        source_label="FORECAST",
    ))
    reg.register(AITool(
        name="get_item_movements",
        description="Return recent inventory movements for an item in the warehouse.",
        required_permission="STOCK_VIEW",
        scope_behavior="warehouse",
        schema={"type": "object", "properties": {"item_id": {"type": "string"}, "limit": {"type": "integer"}, "movement_type": {"type": "string"}}, "required": ["item_id"]},
        handler=tool_get_item_movements,
        source_label="FACT",
    ))
    reg.register(AITool(
        name="get_stock_valuation",
        description="Return total book valuation of on-hand stock for the warehouse.",
        required_permission="STOCK_VIEW",
        scope_behavior="warehouse",
        schema={"type": "object", "properties": {}, "required": []},
        handler=tool_get_stock_valuation,
        source_label="CALCULATION",
    ))
    reg.register(AITool(
        name="get_reorder_status",
        description="Return reorder-level recommendations for the warehouse (calculation).",
        required_permission="STOCK_VIEW",
        scope_behavior="warehouse",
        schema={"type": "object", "properties": {}, "required": []},
        handler=tool_get_reorder_status,
        source_label="CALCULATION",
    ))
    reg.register(AITool(
        name="search_items",
        description="Natural-language item/warehouse search over accessible data (parsed filters, no raw SQL).",
        required_permission="STOCK_VIEW",
        scope_behavior="organization",
        schema={"type": "object", "properties": {"query": {"type": "string"}}, "required": ["query"]},
        handler=tool_search_items,
        source_label="SUMMARY",
    ))
    reg.register(AITool(
        name="get_report_plan",
        description="Plan a downloadable inventory report (CSV/XLSX/PDF) over the existing report service.",
        required_permission="REPORT_VIEW",
        scope_behavior="warehouse",
        schema={"type": "object", "properties": {"format": {"type": "string"}, "query": {"type": "string"}}, "required": []},
        handler=tool_get_report_plan,
        source_label="SUMMARY",
    ))
    reg.register(AITool(
        name="get_inventory_summary",
        description="Inventory health summary (stocked items, total value, out/low stock) for a warehouse.",
        required_permission="STOCK_VIEW",
        scope_behavior="warehouse",
        schema={"type": "object", "properties": {}, "required": []},
        handler=tool_get_inventory_summary,
        source_label="SUMMARY",
    ))
    reg.register(AITool(
        name="predict_stockout",
        description="Predict stockout risk for an item over the next N days (CPU-friendly).",
        required_permission="STOCK_VIEW",
        scope_behavior="warehouse",
        schema={"type": "object", "properties": {"item_id": {"type": "string"}, "days_ahead": {"type": "integer"}}, "required": ["item_id"]},
        handler=tool_predict_stockout,
        source_label="CALCULATION",
    ))
    reg.register(AITool(
        name="backtest_forecast",
        description="Time-aware forecast backtest (MAPE/accuracy) for an item.",
        required_permission="STOCK_VIEW",
        scope_behavior="warehouse",
        schema={"type": "object", "properties": {"item_id": {"type": "string"}, "days": {"type": "integer"}}, "required": ["item_id"]},
        handler=tool_backtest_forecast,
        source_label="CALCULATION",
    ))
    reg.register(AITool(
        name="forecast_dashboard",
        description="Per-item forecast + stockout-risk rollup for a warehouse.",
        required_permission="STOCK_VIEW",
        scope_behavior="warehouse",
        schema={"type": "object", "properties": {"days_ahead": {"type": "integer"}}, "required": []},
        handler=tool_forecast_dashboard,
        source_label="CALCULATION",
    ))
    reg.register(AITool(
        name="get_slow_stock",
        description="Slow/dead-stock scoring and recommendations for a warehouse.",
        required_permission="STOCK_VIEW",
        scope_behavior="warehouse",
        schema={"type": "object", "properties": {"threshold_days": {"type": "integer"}}, "required": []},
        handler=tool_get_slow_stock,
        source_label="CALCULATION",
    ))
    reg.register(AITool(
        name="get_reorder_plan",
        description="Reorder recommendations with per-item explanations and suggested replenishment.",
        required_permission="STOCK_VIEW",
        scope_behavior="warehouse",
        schema={"type": "object", "properties": {}, "required": []},
        handler=tool_get_reorder_plan,
        source_label="CALCULATION",
    ))
    reg.register(AITool(
        name="create_requisition_handoff",
        description="Build a restock requisition handoff payload (workflow, not a direct write).",
        required_permission="REQUISITION_CREATE",
        scope_behavior="warehouse",
        schema={"type": "object", "properties": {"item_id": {"type": "string"}, "quantity": {"type": "number"}, "purpose": {"type": "string"}}, "required": ["item_id", "quantity"]},
        handler=tool_create_requisition_handoff,
        source_label="SUMMARY",
    ))
    reg.register(AITool(
        name="get_anomalies",
        description="Scan for stock-level anomalies (overstock/understock) against reorder/maximum policy.",
        required_permission="STOCK_VIEW",
        scope_behavior="warehouse",
        schema={"type": "object", "properties": {}, "required": []},
        handler=tool_get_anomalies,
        source_label="CALCULATION",
    ))
    reg.register(AITool(
        name="get_cycle_count_priority",
        description="Prioritize items for the next physical cycle count by variance, value and overdue counts.",
        required_permission="STOCK_VIEW",
        scope_behavior="warehouse",
        schema={"type": "object", "properties": {"limit": {"type": "integer"}}, "required": []},
        handler=tool_get_cycle_count_priority,
        source_label="CALCULATION",
    ))
    reg.register(AITool(
        name="get_anomaly_audit_insight",
        description="Anomaly/audit-variance intelligence and management insights for a warehouse.",
        required_permission="STOCK_VIEW",
        scope_behavior="warehouse",
        schema={"type": "object", "properties": {}, "required": []},
        handler=tool_get_anomaly_audit_insight,
        source_label="SUMMARY",
    ))
    reg.register(AITool(
        name="intake_document",
        description="Secure document intake (invoice/PO/GRN/requisition/warranty) with CPU-first extraction and a human-confirmed receiving draft.",
        required_permission="STOCK_IN",
        scope_behavior="warehouse",
        schema={"type": "object",
                "properties": {"doc_type": {"type": "string"}, "content": {"type": "string"},
                               "reference": {"type": "string"}, "vendor_name": {"type": "string"}},
                "required": ["doc_type", "content"]},
        handler=tool_intake_document,
        source_label="SUMMARY",
    ))
    reg.register(AITool(
        name="review_receiving_draft",
        description="Return the confirmed receiving handoff (POST /api/stock/ RECEIPT) for a reviewed document draft.",
        required_permission="STOCK_IN",
        scope_behavior="warehouse",
        schema={"type": "object", "properties": {"document_id": {"type": "string"}}, "required": ["document_id"]},
        handler=tool_review_receiving_draft,
        source_label="SUMMARY",
    ))
    reg.register(AITool(
        name="get_supplier_performance",
        description="Supplier delivery, lead-time and quality analytics from existing receipt data.",
        required_permission="STOCK_VIEW",
        scope_behavior="warehouse",
        schema={"type": "object", "properties": {}, "required": []},
        handler=tool_get_supplier_performance,
        source_label="CALCULATION",
    ))
    reg.register(AITool(
        name="get_redistribution_plan",
        description="Multi-warehouse redistribution recommendations (transfers/reorders ranked by value; read-only, never executes).",
        required_permission="STOCK_VIEW",
        scope_behavior="organization",
        schema={"type": "object", "properties": {}, "required": []},
        handler=tool_get_redistribution_plan,
        source_label="CALCULATION",
    ))
    return reg


# --------------------------------------------------------------------------- #
# Authorization controller + orchestrator
# --------------------------------------------------------------------------- #
def resolve_scoped_warehouse(user, warehouse_id):
    """Resolve a warehouse id with org scope. Returns None if not in scope."""
    org = org_for(user)
    if org is None or not warehouse_id:
        return None
    return Warehouse.objects.filter(pk=warehouse_id, organization=org).first()


class AIAccessController:
    """Enforces the authorization sequence before any tool runs."""

    def __init__(self, user):
        self.user = user
        self.org = org_for(user)

    def ensure_enabled(self):
        if not is_ai_enabled(self.user):
            from .exceptions import AIDisabled
            raise AIDisabled("AI features are disabled.")

    def authorize(self, warehouse, permission):
        if self.org is None:
            from .exceptions import AIAccessDenied
            raise AIAccessDenied("User has no organization scope.")
        if warehouse is not None and warehouse.organization_id != self.org.id:
            from .exceptions import AIAccessDenied
            raise AIAccessDenied("Warehouse is not in the user's organization.")
        if not is_super_admin(self.user) and not has_permission(self.user, permission, warehouse):
            from .exceptions import AIAccessDenied
            raise AIAccessDenied("Permission denied.")
        return True


class AIOrchestrator:
    """Coordinates tool execution and provider calls with failure isolation."""

    def __init__(self, user, warehouse=None):
        self.user = user
        self.warehouse = warehouse
        self.controller = AIAccessController(user)
        self.registry = build_registry()

    # -- tool surface (authz-aware tool execution service) --
    def list_tools(self):
        self.controller.ensure_enabled()
        # Tool catalog is administratively managed.
        self.controller.authorize(self.warehouse, "AI_MANAGE")
        return self.registry.describe_all()

    def execute_tool(self, name, args=None):
        self.controller.ensure_enabled()
        tool = self.registry.get(name)
        if tool is None:
            raise UnknownToolError(f"Tool '{name}' is not allowed.")
        # Resolve the warehouse for warehouse/global tools and enforce the tool's
        # own required permission + organization scope (fail-fast before handler).
        warehouse = self.warehouse
        permission = tool.required_permission
        if tool.scope_behavior == "warehouse" and warehouse is None:
            raise AIAccessDenied("warehouse_id is required for this tool.")
        self.controller.authorize(warehouse, permission)
        start = time.monotonic()
        try:
            result = self.registry.execute(name, self.user, self.warehouse, args)
        except (AIDisabled, UnknownToolError, AIAccessDenied):
            # Authz/state errors surface with the correct HTTP semantics.
            log_ai_usage(self.user, self.warehouse, "tool_execution", "none", "",
                         [name], "ERROR", error_category="AuthDeniedOrState",
                         latency_ms=int((time.monotonic() - start) * 1000))
            raise
        except Exception as exc:
            log_ai_usage(self.user, self.warehouse, "tool_execution", "none", "",
                         [name], "ERROR", error_category=exc.__class__.__name__,
                         latency_ms=int((time.monotonic() - start) * 1000))
            from .exceptions import AIToolExecutionError
            raise AIToolExecutionError(str(exc)) from exc
        log_ai_usage(self.user, self.warehouse, "tool_execution", "none", "",
                     [name], "OK",
                     latency_ms=int((time.monotonic() - start) * 1000))
        audit(self.user, "AI_TOOL_CALL", "AIUsageLog", None,
              request=None, after={"tool": name, "scope": {"warehouse": str(self.warehouse.id) if self.warehouse else None}})
        return result

    # -- provider surface with isolation + deterministic fallback --
    def chat(self, messages, tools=None):
        self.controller.ensure_enabled()
        self.controller.authorize(self.warehouse, "AI_EXECUTE")
        from .providers import get_ai_provider
        provider = get_ai_provider()
        start = time.monotonic()
        try:
            response = provider.chat(messages, tools=tools)
            status = "OK"
            error_category = ""
        except Exception as exc:
            cls_name = exc.__class__.__name__
            response = None
            status = "DEGRADED" if "Timeout" in cls_name else "ERROR"
            error_category = cls_name
        latency_ms = int((time.monotonic() - start) * 1000)
        log_ai_usage(self.user, self.warehouse, "copilot_chat", provider.model if response else provider.__class__.__name__,
                     getattr(response, "model", ""), [t["name"] for t in (tools or [])],
                     status, error_category=error_category, latency_ms=latency_ms)
        if response is None:
            # Deterministic fallback: never returns a hallucinated answer.
            from .providers import MockAIProvider
            fallback = MockAIProvider().chat(messages, tools=tools)
            return {"response": fallback.to_dict(), "status": status, "error": error_category,
                    "latency_ms": latency_ms, "is_fallback": True}
        return {"response": response.to_dict(), "status": status, "latency_ms": latency_ms, "is_fallback": False}

    # -- conversational copilot surface (typed-tool driven, CPU-first) --
    def copilot(self, messages, args=None):
        self.controller.ensure_enabled()
        start = time.monotonic()
        args = args or {}
        # Normalize: accept either a message list or a single message string.
        if isinstance(messages, str):
            messages = [{"role": "user", "content": messages}]
        latest = _last_user_message(messages) or ""
        warehouse_id = args.get("warehouse_id") or args.get("warehouse")
        warehouse = None
        if warehouse_id:
            warehouse = resolve_scoped_warehouse(self.user, warehouse_id)
            if warehouse is None:
                raise AIAccessDenied("Warehouse is not in the user's organization.")
        # Warehouse-scoped capability requires STOCK_VIEW on that warehouse.
        if warehouse is not None:
            self.controller.authorize(warehouse, "STOCK_VIEW")

        route = _route_intent(latest, args, warehouse)
        citations = [{"type": "scope", "organization": str(self.controller.org.id) if self.controller.org else None,
                      "warehouse": str(warehouse.id) if warehouse else None}]
        tool_calls = []
        if route is None:
            reply = ("I can answer questions about your accessible warehouses, stock levels, "
                     "item details, movements, valuation, reorder status and demand forecasts. "
                     "Please specify a warehouse (and an item where helpful) and tell me what you need.")
            label = "SUMMARY"
        elif route.get("needs"):
            need = route["needs"]
            if need == "warehouse":
                reply = "Please specify which warehouse you'd like to query."
            else:
                reply = "To look that up I need an item (SKU or item id). Please provide one."
            label = "SUMMARY"
        else:
            tool_name = route["tool"]
            tool_args = route["args"]
            result = self.execute_tool(tool_name, tool_args)
            result_label = getattr(self.registry.get(tool_name), "source_label", "FACT")
            reply, label = _compose_reply(tool_name, result, warehouse)
            tool_calls.append({
                "name": tool_name, "arguments": tool_args,
                "result": {k: v for k, v in result.items() if k not in ("_tool", "_scope")},
                "label": result_label, "scope": {"organization": str(self.controller.org.id) if self.controller.org else None,
                                                  "warehouse": str(warehouse.id) if warehouse else None},
            })
            citations.append({"type": "tool", "name": tool_name,
                              "scope": {"organization": str(self.controller.org.id) if self.controller.org else None,
                                        "warehouse": str(warehouse.id) if warehouse else None}})
        latency_ms = int((time.monotonic() - start) * 1000)
        log_ai_usage(self.user, warehouse, "copilot_chat", "mock", "",
                     [t["name"] for t in tool_calls], "OK", latency_ms=latency_ms,
                     request_id=args.get("request_id"))
        return {
            "reply": reply, "label": label, "tool_calls": tool_calls,
            "scope": {"organization": str(self.controller.org.id) if self.controller.org else None,
                      "warehouse": str(warehouse.id) if warehouse else None},
            "citations": citations, "is_fallback": False, "latency_ms": latency_ms,
        }


def _last_user_message(messages):
    msgs = messages or []
    for m in reversed(msgs):
        if isinstance(m, dict) and m.get("role") == "user":
            return m.get("content", "")
    return ""


def _route_intent(text, args, warehouse):
    """Deterministic, CPU-first intent router. Never calls out to a model.

    Returns {'tool': name, 'args': {...}}, {'needs': 'warehouse'|'item'} when
    more input is required, or None when nothing matched.
    """
    t = (text or "").lower()
    item_id = args.get("item_id")
    has_item = bool(item_id)

    if any(k in t for k in ("which warehouse", "accessible warehouse", "warehouse access",
                            "my warehouses", "can i access", "list warehouses")):
        return {"tool": "get_accessible_warehouses", "args": {}}

    if any(k in t for k in ("search", "find", "look for", "where is", "which item", "items matching")):
        return {"tool": "search_items", "args": {"query": text}}

    if any(k in t for k in ("report", "export", "download", "csv", "xlsx", "pdf", "spreadsheet")):
        if not warehouse:
            return {"needs": "warehouse"}
        fmt = "csv"
        for f in ("xlsx", "pdf", "csv"):
            if f in t:
                fmt = f
                break
        return {"tool": "get_report_plan", "args": {"format": fmt, "query": text}}

    if any(k in t for k in ("slow", "dead stock", "not moving", "idle", "dormant", "inactive item")):
        if not warehouse:
            return {"needs": "warehouse"}
        return {"tool": "get_slow_stock", "args": {}}

    if any(k in t for k in ("low stock", "below minimum", "below the minimum",
                            "reorder point", "minimum stock", "at reorder")):
        if not warehouse:
            return {"needs": "warehouse"}
        return {"tool": "get_reorder_status", "args": {}}

    if any(k in t for k in ("reorder plan", "what should i order", "explain reorder", "order plan", "replenish")):
        if not warehouse:
            return {"needs": "warehouse"}
        return {"tool": "get_reorder_plan", "args": {}}

    if "reorder" in t:
        if not warehouse:
            return {"needs": "warehouse"}
        return {"tool": "get_reorder_status", "args": {}}

    if any(k in t for k in ("movement", "history", "transaction", "issuance",
                            "receipt", "issued", "received", "recent movement")):
        if not has_item:
            return {"needs": "item"}
        if not warehouse:
            return {"needs": "warehouse"}
        return {"tool": "get_item_movements", "args": {"item_id": item_id}}

    if any(k in t for k in ("valuation", "total cost", "stock value", "worth", "value of stock")):
        if not warehouse:
            return {"needs": "warehouse"}
        return {"tool": "get_stock_valuation", "args": {}}

    if any(k in t for k in ("dashboard", "forecast dashboard")):
        if not warehouse:
            return {"needs": "warehouse"}
        return {"tool": "forecast_dashboard", "args": {}}

    if any(k in t for k in ("stockout", "run out", "run out of", "will i run out", "stock-out")):
        if not has_item:
            return {"needs": "item"}
        if not warehouse:
            return {"needs": "warehouse"}
        return {"tool": "predict_stockout", "args": {"item_id": item_id}}

    if any(k in t for k in ("backtest", "forecast accuracy", "mape", "accuracy")):
        if not has_item:
            return {"needs": "item"}
        if not warehouse:
            return {"needs": "warehouse"}
        return {"tool": "backtest_forecast", "args": {"item_id": item_id}}

    if any(k in t for k in ("requisition", "order more", "restock", "create purchase", "make a requisition", "buy more")):
        if not has_item:
            return {"needs": "item"}
        if not warehouse:
            return {"needs": "warehouse"}
        return {"tool": "create_requisition_handoff", "args": {"item_id": item_id, "quantity": args.get("quantity", 1)}}

    if any(k in t for k in ("forecast", "demand forecast", "expected demand", "future demand")):
        if not has_item:
            return {"needs": "item"}
        if not warehouse:
            return {"needs": "warehouse"}
        return {"tool": "get_demand_forecast", "args": {"item_id": item_id}}

    if "item" in t and any(k in t for k in ("detail", "info", "sku", "master", "description")):
        if not has_item:
            return {"needs": "item"}
        return {"tool": "get_item_info", "args": {"item_id": item_id}}

    if any(k in t for k in ("summary", "overview", "health", "snapshot", "wrap up", "status of stock")):
        if not warehouse:
            return {"needs": "warehouse"}
        return {"tool": "get_inventory_summary", "args": {}}

    if any(k in t for k in ("anomal", "unusual", "spike", "overstock", "understock",
                            "discrepanc", "mismatch", "abnorm", "irregularity")):
        if not warehouse:
            return {"needs": "warehouse"}
        return {"tool": "get_anomalies", "args": {}}

    if "count" in t and any(k in t for k in ("cycle", "priority", "should i count", "physical", "what to count")):
        if not warehouse:
            return {"needs": "warehouse"}
        return {"tool": "get_cycle_count_priority", "args": {}}

    if any(k in t for k in ("audit variance", "management insight", "audit insight")):
        if not warehouse:
            return {"needs": "warehouse"}
        return {"tool": "get_anomaly_audit_insight", "args": {}}

    if any(k in t for k in ("redistribut", "transfer between", "move stock between",
                            "multi warehouse", "multi-warehouse", "excess warehouse", "shortage warehouse")):
        if not warehouse:
            return {"needs": "warehouse"}
        return {"tool": "get_redistribution_plan", "args": {}}

    if "audit" in t:
        if not warehouse:
            return {"needs": "warehouse"}
        return {"tool": "get_anomaly_audit_insight", "args": {}}

    if any(k in t for k in ("supplier", "lead time", "lead-time",
                            "on-time", "on time", "supplier analytics", "delivery")):
        if not warehouse:
            return {"needs": "warehouse"}
        return {"tool": "get_supplier_performance", "args": {}}

    if any(k in t for k in ("invoice", "receipt", "grn", "purchase order",
                            "document intake", "ocr", "scan invoice", "match po")):
        if not warehouse:
            return {"needs": "warehouse"}
        content = args.get("content") or ""
        if not content:
            return {"tool": "intake_document", "args": {
                "doc_type": "INVOICE" if "invoice" in t else ("PO" if "purchase order" in t else "GRN"),
                "content": "", "reference": "", "vendor_name": ""}}
        return {"tool": "intake_document",
                "args": {"doc_type": args.get("doc_type") or ("INVOICE" if "invoice" in t else "GRN"),
                         "content": content,
                         "reference": args.get("reference") or "",
                         "vendor_name": args.get("vendor_name") or ""}}

    if any(k in t for k in ("review", "receiving draft", "confirm receipt", "create receipt",
                            "post receipt", "record receipt")):
        if not warehouse:
            return {"needs": "warehouse"}
        if not args.get("document_id"):
            return {"tool": "review_receiving_draft", "args": {"document_id": ""}}
        return {"tool": "review_receiving_draft", "args": {"document_id": args.get("document_id")}}

    if any(k in t for k in ("stock", "available", "on hand", "quantity", "reserved", "quantity on hand")):
        if not warehouse:
            return {"needs": "warehouse"}
        return {"tool": "get_current_stock", "args": {"item_id": item_id} if has_item else {}}

    return None


def _compose_reply(tool_name, result, warehouse):
    """Build a concise, correctly-labeled human reply from a tool result."""
    wh_name = warehouse.name_en if warehouse else "your warehouse"
    if "balances" in result:
        if result["balances"]:
            item = result["balances"][0]
            avail = item.get("available_quantity", 0)
            item_label = item.get("item_sku")
        else:
            avail = 0
            item_label = "the requested item"
        return (f"In {wh_name}, {item_label} has {avail} units available.", "FACT")
    if tool_name == "get_stock_valuation":
        return (f"Total book value of stock in {wh_name} is {result.get('total_value', 0)} "
                f"across {len(result.get('lines', []))} items.", "CALCULATION")
    if tool_name == "get_reorder_status":
        n = len(result.get("recommendations", []))
        return (f"{n} item(s) are at or below their reorder point in {wh_name}.", "CALCULATION")
    if tool_name == "get_item_movements":
        c = result.get("count", 0)
        return (f"Found {c} movement record(s) for {result.get('sku')} in {wh_name}.", "FACT")
    if tool_name == "get_demand_forecast":
        return (f"Forecast for the next period is {result.get('forecast_quantity', 0)} units "
                f"(confidence {result.get('confidence', 0)}).", "FORECAST")
    if tool_name == "get_item_info":
        return (f"Item {result.get('sku')} — {result.get('name_en')}.", "FACT")
    if tool_name == "get_accessible_warehouses":
        return (f"You can access {len(result.get('warehouses', []))} warehouse(s).", "SUMMARY")
    if tool_name == "search_items":
        n = len(result.get("results", []))
        return (f"Found {n} item(s) matching your search. Filters: {result.get('parsed_filters', {})}.", "SUMMARY")
    if tool_name == "get_report_plan":
        return (f"Report ready for {wh_name}. Download: POST /reports/inventory/ with format={result.get('format', 'csv')}.", "SUMMARY")
    if tool_name == "get_inventory_summary":
        metrics = result.get("metrics", {}) or {}
        summary = result.get("summary") or f"{metrics.get('total_items', 0)} items valued at {metrics.get('total_value', 0)}."
        return (f"Inventory health for {wh_name}: {summary}", "SUMMARY")
    if tool_name == "predict_stockout":
        if result.get("insufficient_data"):
            return (f"Not enough consumption history to forecast stockout risk for {result.get('sku')}.", "SUMMARY")
        risk = result.get("risk", "UNKNOWN")
        return (f"Stockout risk for {result.get('sku')} in {wh_name}: {risk}. "
                f"Available {result.get('available')} units; ~{result.get('days_of_cover')} days of cover.", "CALCULATION")
    if tool_name == "backtest_forecast":
        if result.get("insufficient_data"):
            return (f"Insufficient history to backtest {result.get('sku')} over {result.get('days')} days.", "SUMMARY")
        return (f"Forecast accuracy for {result.get('sku')}: {result.get('accuracy')}% "
                f"(MAPE {result.get('mape')}).", "CALCULATION")
    if tool_name == "forecast_dashboard":
        items = result.get("items", [])
        high = sum(1 for i in items if i.get("risk") == "HIGH")
        unknown = sum(1 for i in items if i.get("insufficient_data"))
        return (f"Forecast dashboard for {wh_name}: {len(items)} item(s), "
                f"{high} at high stockout risk, {unknown} with insufficient data.", "CALCULATION")
    if tool_name == "get_slow_stock":
        n = len(result.get("slow_items", []))
        return (f"Slow/dead-stock scan for {wh_name}: {n} item(s) flagged.", "CALCULATION")
    if tool_name == "get_reorder_plan":
        recs = result.get("recommendations", [])
        return (f"Reorder plan for {wh_name}: {len(recs)} recommendation(s) with explanations.", "CALCULATION")
    if tool_name == "create_requisition_handoff":
        return (f"Prepared a restock requisition handoff for {wh_name}: "
                f"POST {result.get('endpoint')} to create it through the normal workflow.", "SUMMARY")
    if tool_name == "get_anomalies":
        anoms = result.get("anomalies", [])
        over = sum(1 for a in anoms if a.get("type") == "OVERSTOCK")
        under = sum(1 for a in anoms if a.get("type") == "UNDERSTOCK")
        return (f"Anomaly scan for {wh_name}: {over} overstock, {under} understock item(s).", "CALCULATION")
    if tool_name == "get_cycle_count_priority":
        items = result.get("prioritized", [])
        return (f"Cycle-count priority for {wh_name}: {len(items)} item(s) ranked highest-first.",
                "CALCULATION")
    if tool_name == "get_anomaly_audit_insight":
        n = len(result.get("insights", []))
        return (f"Anomaly/audit insights for {wh_name}: {n} finding(s).", "SUMMARY")
    if tool_name == "intake_document":
        return (f"Created draft document {result.get('doc_type')}#{result.get('document_id')[:8]} "
                f"in {wh_name}: {len(result.get('line_items', []))} line item(s), confidence {result.get('confidence')}. "
                f"Review then POST {result.get('receiving_handoff', {}).get('endpoint')} to receive.", "SUMMARY")
    if tool_name == "review_receiving_draft":
        return (f"Receiving handoff ready for {wh_name}: POST {result.get('endpoint')} "
                f"(operation {result.get('operation')}) with the reviewed draft.", "SUMMARY")
    if tool_name == "get_supplier_performance":
        n = len(result.get("suppliers", []))
        ins = len(result.get("insights", []))
        return (f"Supplier performance for {wh_name}: {n} supplier(s), {ins} insight(s).",
                "CALCULATION")
    if tool_name == "get_redistribution_plan":
        transfers = result.get("transfers", [])
        shortages = len(result.get("shortages", []))
        return (f"Redistribution plan for {wh_name}: {len(transfers)} transfer(s), {shortages} shortage warehouse(s).",
                "CALCULATION")
    return (f"Tool {tool_name} returned information for {wh_name}.", "SUMMARY")

