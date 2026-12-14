"""Stage-2 typed tool contract and registry.

Each tool is described by an :class:`AgentTool` dataclass that captures the
full Stage-2 tool contract fields (see ``odc/ai-stage2/02-tools/tool-contract.md``):

  - name, description, input_schema, output_schema
  - permission        – RBAC permission code required
  - scope             – ``"org"``, ``"warehouse"``, ``"location"``
  - operation_type    – ``"READ"``, ``"PROPOSE"``, ``"EXECUTE"``
  - confirmation_required
  - idempotency_policy
  - audit_event
  - timeout_seconds

Phase 2.1 is READ-ONLY, so every READ tool registered has ``operation_type="READ"``.
Phase 2.2 adds PROPOSAL tools with ``operation_type="PROPOSE"`` that prepare
structured action payloads without executing inventory changes. EXECUTE tools
are never registered in the current phase.

The registry maps tool names to lightweight handler callables. Handlers are
thin wrappers around existing ``app.services`` functions and never reach the
database directly, keeping the inventory engine decoupled from any single
provider SDK.
"""
from __future__ import annotations

import dataclasses
import time
import uuid
from decimal import Decimal
from typing import Any, Callable, Dict, List, Optional, Tuple

from app.services import (
    accessible_warehouses, is_super_admin, has_permission,
    forecast_demand, reorder_recommendations, natural_language_search,
    generate_inventory_summary,
    forecast_dashboard, slow_stock_scoring, detect_anomalies,
    warehouse_redistribution,
    requisition_handoff,
    predict_stockout_risk, forecast_backtest,
    reorder_plan_with_explanations,
    cycle_count_priority, anomaly_audit_insight,
)
from app.models import (
    Warehouse, Location, Item, InventoryBalance, InventoryMovement,
    InventoryUnit, Requisition, RequisitionLine, StockTransfer, AuditLog,
)
from .context import AgentContext


# --------------------------------------------------------------------------- #
#  Tool contract
# --------------------------------------------------------------------------- #

READ = "READ"
PROPOSE = "PROPOSE"
EXECUTE = "EXECUTE"

SCOPE_ORG = "org"
SCOPE_WAREHOUSE = "warehouse"
SCOPE_LOCATION = "location"


@dataclasses.dataclass
class AgentTool:
    name: str
    description: str
    input_schema: Dict[str, Any]
    output_schema: Dict[str, Any]
    permission: str
    scope: str
    operation_type: str = READ
    confirmation_required: bool = True
    idempotency_policy: str = "none"
    audit_event: str = ""
    timeout_seconds: float = 10.0

    def to_llm_schema(self) -> Dict[str, Any]:
        """Return the tool definition in OpenAI / function-calling format."""
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": self.input_schema,
            },
        }

    def to_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "description": self.description,
            "input_schema": self.input_schema,
            "output_schema": self.output_schema,
            "permission": self.permission,
            "scope": self.scope,
            "operation_type": self.operation_type,
            "confirmation_required": self.confirmation_required,
            "idempotency_policy": self.idempotency_policy,
            "audit_event": self.audit_event,
            "timeout_seconds": self.timeout_seconds,
        }


# --------------------------------------------------------------------------- #
#  Registry
# --------------------------------------------------------------------------- #

class AgentToolRegistry:
    """In-memory, ordered registry of :class:`AgentTool` instances with handlers."""

    def __init__(self):
        self._tools: Dict[str, AgentTool] = {}
        self._handlers: Dict[str, Callable] = {}

    def register(self, tool: AgentTool, handler: Callable) -> None:
        if not tool.name:
            raise ValueError("Tool name is required.")
        if tool.operation_type not in (READ, PROPOSE, EXECUTE):
            raise ValueError(f"Unknown operation_type: {tool.operation_type}")
        if tool.scope not in (SCOPE_ORG, SCOPE_WAREHOUSE, SCOPE_LOCATION):
            raise ValueError(f"Unknown scope: {tool.scope}")
        self._tools[tool.name] = tool
        self._handlers[tool.name] = handler

    def get(self, name: str) -> Optional[AgentTool]:
        return self._tools.get(name)

    def has(self, name: str) -> bool:
        return name in self._tools

    def all(self) -> List[AgentTool]:
        return list(self._tools.values())

    def allowed(self, ctx: AgentContext, warehouse_id: Optional[int] = None) -> List[AgentTool]:
        """Return tools the user is authorized to use in *ctx* with *warehouse_id*."""
        result: List[AgentTool] = []
        for tool in self._tools.values():
            if not ctx.has_perm(tool.permission):
                continue
            if tool.scope == SCOPE_WAREHOUSE and warehouse_id is not None:
                if not ctx.warehouse_allowed(warehouse_id):
                    continue
            if tool.scope == SCOPE_LOCATION and warehouse_id is not None:
                if not ctx.warehouse_allowed(warehouse_id):
                    continue
            result.append(tool)
        return result

    def llm_schemas(self, ctx: AgentContext, warehouse_id: Optional[int] = None) -> List[Dict[str, Any]]:
        return [t.to_llm_schema() for t in self.allowed(ctx, warehouse_id)]

    def execute(self, name: str, args: Dict[str, Any], ctx: AgentContext) -> Dict[str, Any]:
        """Validate, authorize, and execute a tool, returning the result dict."""
        tool = self.get(name)
        if tool is None:
            return {"tool": name, "error": f"Unknown tool: {name}", "ok": False}
        handler = self._handlers[name]
        start = time.monotonic()
        try:
            result = handler(args, ctx)
            elapsed_ms = int((time.monotonic() - start) * 1000)
            return {"tool": name, "ok": True, "result": result, "elapsed_ms": elapsed_ms}
        except PermissionError:
            return {"tool": name, "error": "Permission denied.", "ok": False}
        except ValueError as exc:
            return {"tool": name, "error": f"Invalid argument: {exc}", "ok": False}
        except Exception as exc:
            return {"tool": name, "error": f"Tool execution error: {exc}", "ok": False}


# --------------------------------------------------------------------------- #
#  Read-tool implementations (Phase 2.1 READ-ONLY)
# --------------------------------------------------------------------------- #

def _resolve_warehouse(ctx: AgentContext, args: Dict[str, Any]):
    wid = args.get("warehouse_id") or ctx.current_warehouse_id
    if wid is None:
        raise ValueError("warehouse_id is required for warehouse-scoped tools.")
    if not ctx.warehouse_allowed(wid):
        raise PermissionError("Warehouse out of scope.")
    wh = Warehouse.objects.filter(id=wid, organization_id=ctx.organization_id).first()
    if wh is None:
        raise ValueError("Warehouse not found.")
    return wh


def _resolve_location(ctx: AgentContext, args: Dict[str, Any]):
    lid = args.get("location_id") or ctx.current_location_id
    if lid is not None:
        if not ctx.location_allowed(lid):
            raise PermissionError("Location out of scope.")
        loc = Location.objects.filter(id=lid, warehouse__organization_id=ctx.organization_id).first()
        if loc is None:
            raise ValueError("Location not found.")
        return loc
    return None


def _resolve_item(ctx: AgentContext, args: Dict[str, Any]):
    iid = args.get("item_id")
    if not iid:
        raise ValueError("item_id is required.")
    item = Item.objects.filter(id=iid, organization_id=ctx.organization_id).first()
    if item is None:
        raise ValueError("Item not found.")
    return item


def _serialize_item(item: Item) -> Dict[str, Any]:
    return {
        "id": str(item.id),
        "sku": item.sku,
        "name_en": item.name_en,
        "name_bn": item.name_bn,
        "item_type": item.item_type.name_en if item.item_type else None,
        "tracking_mode": item.item_type.tracking_mode if item.item_type else None,
        "uom": item.item_type.base_uom.code if item.item_type and item.item_type.base_uom else None,
        "brand": item.brand.name_en if item.brand else None,
        "category": item.category.name_en if item.category else None,
        "manufacturer": item.manufacturer.name_en if item.manufacturer else None,
        "default_supplier": item.default_supplier.name_en if item.default_supplier else None,
    }


def _serialize_balance(b: InventoryBalance) -> Dict[str, Any]:
    return {
        "warehouse_id": str(b.warehouse_id),
        "item_id": str(b.item_id),
        "on_hand": str(b.quantity),
        "reserved": str(b.reserved_quantity),
        "available": str(b.available_quantity),
        "unit_cost": str(b.unit_cost) if b.unit_cost else "0",
    }


def _serialize_movement(m: InventoryMovement) -> Dict[str, Any]:
    return {
        "id": str(m.id),
        "date": m.transaction.posted_at.isoformat() if m.transaction else None,
        "type": m.transaction.transaction_type if m.transaction else None,
        "item_id": str(m.item_id),
        "warehouse_id": str(m.transaction.warehouse_id) if m.transaction else None,
        "quantity": str(m.quantity),
        "location_id": str(m.location_id) if m.location_id else None,
        "lot_number": m.lot.lot_number if m.lot else None,
        "note": m.transaction.note_en if m.transaction else None,
    }


def _serialize_warehouse(wh: Warehouse) -> Dict[str, Any]:
    return {
        "id": str(wh.id),
        "code": wh.code,
        "name_en": wh.name_en,
        "name_bn": wh.name_bn,
        "status": wh.status,
    }


def _serialize_location(loc: Location) -> Dict[str, Any]:
    return {
        "id": str(loc.id),
        "warehouse_id": str(loc.warehouse_id),
        "code": loc.code,
        "name_en": loc.name_en,
        "name_bn": loc.name_bn,
        "location_type": loc.location_type,
        "status": loc.status,
    }

    # -- Tool handlers ----------------------------------------------------------

def _fmt_decimal(val) -> str:
    """Format a Decimal/numeric value without trailing zeros."""
    if val is None:
        return "0"
    d = Decimal(str(val))
    if d == d.to_integral_value():
        return str(d.to_integral_value())
    return str(d.normalize())


def t_search_items(args: Dict[str, Any], ctx: AgentContext) -> Dict[str, Any]:
    query = (args.get("query") or "").strip()
    limit = min(int(args.get("limit", 50)), 200)
    if query:
        search_result = natural_language_search(ctx.user, query=query)
        results = search_result.get('results', [])
        return {"query": query, "count": len(results), "items": results[:limit],
                "parsed_filters": search_result.get('parsed_filters', {})}
    qs = Item.objects.filter(organization_id=ctx.organization_id)
    items = list(qs[:limit])
    return {"query": "", "count": len(items), "items": [_serialize_item(i) for i in items]}


def t_get_item(args: Dict[str, Any], ctx: AgentContext) -> Dict[str, Any]:
    item = _resolve_item(ctx, args)
    bal = InventoryBalance.objects.filter(item=item).first()
    return {
        "item": _serialize_item(item),
        "uom_conversions": [
            {"from_uom": str(c.from_uom_id), "to_uom": str(c.to_uom_id), "factor": str(c.factor)}
            for c in item.uom_conversions.all()
        ] if hasattr(item, "uom_conversions") else [],
        "total_on_hand": str(bal.quantity) if bal else "0",
    }


def t_get_warehouses(args: Dict[str, Any], ctx: AgentContext) -> Dict[str, Any]:
    if ctx.is_super_admin:
        whs = Warehouse.objects.filter(organization_id=ctx.organization_id)
    else:
        whs = accessible_warehouses(ctx.user)
    return {"warehouses": [_serialize_warehouse(w) for w in whs]}


def t_get_locations(args: Dict[str, Any], ctx: AgentContext) -> Dict[str, Any]:
    filters = {"warehouse__organization_id": ctx.organization_id}
    wh = _resolve_warehouse(ctx, args) if args.get("warehouse_id") or ctx.current_warehouse_id else None
    if wh:
        filters["warehouse"] = wh
    locs = Location.objects.filter(**filters)[:100]
    return {"locations": [_serialize_location(l) for l in locs]}


def t_get_current_stock(args: Dict[str, Any], ctx: AgentContext) -> Dict[str, Any]:
    item = _resolve_item(ctx, args)
    wh = _resolve_warehouse(ctx, args)
    bal = InventoryBalance.objects.filter(item=item, warehouse=wh, organization_id=ctx.organization_id, inventory_status='AVAILABLE').first()
    damaged = InventoryBalance.objects.filter(item=item, warehouse=wh, organization_id=ctx.organization_id, inventory_status='DAMAGED').first()
    return {
        "item_id": str(item.id),
        "item_sku": item.sku,
        "warehouse_id": str(wh.id),
        "on_hand": str(bal.quantity) if bal else "0",
        "reserved": str(bal.reserved_quantity) if bal else "0",
        "available": str(bal.available_quantity) if bal else "0",
        "damaged": _fmt_decimal(damaged.quantity) if damaged else "0",
    }


def t_get_available_stock(args: Dict[str, Any], ctx: AgentContext) -> Dict[str, Any]:
    item = _resolve_item(ctx, args)
    wh = _resolve_warehouse(ctx, args)
    bal = InventoryBalance.objects.filter(item=item, warehouse=wh, organization_id=ctx.organization_id, inventory_status='AVAILABLE').first()
    damaged = InventoryBalance.objects.filter(item=item, warehouse=wh, organization_id=ctx.organization_id, inventory_status='DAMAGED').first()
    return {
        "item_id": str(item.id),
        "available": str(bal.available_quantity) if bal else "0",
        "on_hand": str(bal.quantity) if bal else "0",
        "reserved": str(bal.reserved_quantity) if bal else "0",
        "damaged": _fmt_decimal(damaged.quantity) if damaged else "0",
        "warehouse_id": str(wh.id),
    }


def t_get_stock_by_warehouse(args: Dict[str, Any], ctx: AgentContext) -> Dict[str, Any]:
    item = _resolve_item(ctx, args)
    bals = InventoryBalance.objects.filter(item=item, organization_id=ctx.organization_id)
    return {
        "item_id": str(item.id),
        "by_warehouse": [_serialize_balance(b) for b in bals],
    }


def t_get_stock_by_location(args: Dict[str, Any], ctx: AgentContext) -> Dict[str, Any]:
    item = _resolve_item(ctx, args)
    wh = _resolve_warehouse(ctx, args)
    loc = _resolve_location(ctx, args)
    filters = {"item": item, "organization_id": ctx.organization_id, "warehouse": wh}
    if loc:
        filters["location"] = loc
    units = InventoryUnit.objects.filter(**filters)[:200]
    return {
        "item_id": str(item.id),
        "by_location": [{"location_id": str(u.location_id) if u.location_id else None, "status": u.status} for u in units],
    }


def t_get_item_movements(args: Dict[str, Any], ctx: AgentContext) -> Dict[str, Any]:
    item = _resolve_item(ctx, args)
    wh = _resolve_warehouse(ctx, args)
    limit = min(int(args.get("limit", 50)), 500)
    qs = InventoryMovement.objects.filter(item=item, transaction__organization_id=ctx.organization_id)
    if wh:
        qs = qs.filter(transaction__warehouse=wh)
    movements = list(qs.order_by("-occurred_at")[:limit])
    return {"item_id": str(item.id), "movements": [_serialize_movement(m) for m in movements]}


def t_search_requisitions(args: Dict[str, Any], ctx: AgentContext) -> Dict[str, Any]:
    qs = Requisition.objects.filter(organization_id=ctx.organization_id)
    status = args.get("status")
    if status:
        qs = qs.filter(status=status)
    limit = min(int(args.get("limit", 50)), 200)
    rows = list(qs[:limit])
    return {
        "count": len(rows),
        "requisitions": [
            {"id": str(r.id), "number": r.number, "status": r.status,
             "warehouse_id": str(r.warehouse_id),
             "created_at": r.created_at.isoformat()}
            for r in rows
        ],
    }


def t_search_transfers(args: Dict[str, Any], ctx: AgentContext) -> Dict[str, Any]:
    qs = StockTransfer.objects.filter(organization_id=ctx.organization_id)
    status = args.get("status")
    if status:
        qs = qs.filter(status=status)
    limit = min(int(args.get("limit", 50)), 200)
    rows = list(qs[:limit])
    return {
        "count": len(rows),
        "transfers": [
            {"id": str(t.id), "number": t.number, "status": t.status,
             "source_warehouse_id": str(t.source_warehouse_id),
             "destination_warehouse_id": str(t.destination_warehouse_id),
             "created_at": t.created_at.isoformat()}
            for t in rows
        ],
    }


def t_search_audits(args: Dict[str, Any], ctx: AgentContext) -> Dict[str, Any]:
    from app.models import AuditLog
    qs = AuditLog.objects.filter(organization_id=ctx.organization_id)
    limit = min(int(args.get("limit", 50)), 200)
    rows = list(qs.order_by("-created_at")[:limit])
    return {
        "count": len(rows),
        "audits": [
            {"id": str(a.id), "action": a.action, "entity_type": a.entity_type,
             "entity_id": a.entity_id, "actor_id": a.actor_id,
             "created_at": a.occurred_at.isoformat()}
            for a in rows
        ],
    }


def t_get_forecast(args: Dict[str, Any], ctx: AgentContext) -> Dict[str, Any]:
    item = _resolve_item(ctx, args)
    wh = _resolve_warehouse(ctx, args)
    days = int(args.get("days", 30))
    result = forecast_demand(ctx.user, wh, item, days_ahead=days)
    return {"item_id": str(item.id), "warehouse_id": str(wh.id), "days": days, "forecast": result}


def t_get_reorder_recommendations(args: Dict[str, Any], ctx: AgentContext) -> Dict[str, Any]:
    wh = _resolve_warehouse(ctx, args)
    result = reorder_recommendations(ctx.user, wh)
    return {"warehouse_id": str(wh.id), "recommendations": result}


def t_get_anomalies(args: Dict[str, Any], ctx: AgentContext) -> Dict[str, Any]:
    wh = _resolve_warehouse(ctx, args)
    result = detect_anomalies(ctx.user, wh)
    return {"warehouse_id": str(wh.id), "anomalies": result}


def t_get_reports(args: Dict[str, Any], ctx: AgentContext) -> Dict[str, Any]:
    report_type = args.get("type", "summary")
    wh = _resolve_warehouse(ctx, args)
    if report_type == "forecast_dashboard":
        days_ahead = int(args.get("days_ahead", 7))
        result = forecast_dashboard(ctx.user, wh, days_ahead=days_ahead)
    elif report_type == "slow_stock":
        result = slow_stock_scoring(ctx.user, wh)
    elif report_type == "redistribution":
        result = warehouse_redistribution(ctx.user)
    else:
        result = generate_inventory_summary(ctx.user, wh)
    return {"report_type": report_type, "warehouse_id": str(wh.id), "report": result}


def t_get_stockout_predictions(args: Dict[str, Any], ctx: AgentContext) -> Dict[str, Any]:
    """Predict stockout risk for a specific item over a number of days.

    Wraps `predict_stockout_risk` — returns days-of-cover and a risk level
    (HIGH/MEDIUM/LOW/UNKNOWN) based on historical consumption. Never invents
    values; confidence is computed from data sufficiency.
    """
    item = _resolve_item(ctx, args)
    wh = _resolve_warehouse(ctx, args)
    days = int(args.get("days_ahead", 7))
    result = predict_stockout_risk(ctx.user, wh, item, days_ahead=days)
    return {"item_id": str(item.id), "sku": item.sku, "warehouse_id": str(wh.id),
            "days_ahead": days, "prediction": result}


def t_get_cycle_count_priority(args: Dict[str, Any], ctx: AgentContext) -> Dict[str, Any]:
    """Rank items to physically count next, based on anomalies and book value.

    Wraps `cycle_count_priority` — read-only ranking that reuses CycleCount
    records, InventoryBalance, and ItemWarehousePolicy.
    """
    wh = _resolve_warehouse(ctx, args)
    limit = min(int(args.get("limit", 50)), 200)
    result = cycle_count_priority(ctx.user, wh, limit=limit)
    return {"warehouse_id": str(wh.id), "priority": result}


def t_get_audit_insights(args: Dict[str, Any], ctx: AgentContext) -> Dict[str, Any]:
    """Provide neutral management insights combining anomaly detection and audit data.

    Wraps `anomaly_audit_insight` — read-only; never accuses items of wrongdoing,
    only reports statistical discrepancies for review.
    """
    wh = _resolve_warehouse(ctx, args)
    result = anomaly_audit_insight(ctx.user, wh)
    return {"warehouse_id": str(wh.id), "insights": result}


# --------------------------------------------------------------------------- #
#  Default registry — built once, thread-safe enough for the monolith
# --------------------------------------------------------------------------- #


# --------------------------------------------------------------------------- #
#  Proposal tool implementations (Phase 2.2 — PROPOSAL, no execution)
# --------------------------------------------------------------------------- #

def _validate_positive_quantity(value, field_name="quantity"):
    """Parse and validate a quantity value; returns Decimal or raises ValueError."""
    if value is None:
        raise ValueError(f"{field_name} is required.")
    try:
        qty = Decimal(str(value))
    except Exception:
        raise ValueError(f"{field_name} must be a valid number.")
    if qty <= 0:
        raise ValueError(f"{field_name} must be positive.")
    return qty


def _check_stock_permission(ctx, warehouse, perm):
    """Raise PermissionError if ctx.user lacks *perm* for *warehouse*."""
    if not ctx.has_perm(perm):
        raise PermissionError(f"Permission '{perm}' required for this operation.")
    from app.services import is_super_admin, has_permission
    if not is_super_admin(ctx.user) and not has_permission(ctx.user, perm, warehouse):
        raise PermissionError(f"Permission '{perm}' denied for this warehouse.")


def _check_org_scope(ctx, warehouse):
    if warehouse.organization_id != ctx.organization_id:
        raise PermissionError("Warehouse organization mismatch.")


# --------------------------------------------------------------------------- #
#  Proposal tool implementations (Phase 2.2 — PROPOSAL, no execution)
# --------------------------------------------------------------------------- #

def _validate_positive_quantity(value, field_name="quantity"):
    """Parse and validate a quantity value; returns Decimal or raises ValueError."""
    if value is None:
        raise ValueError(f"{field_name} is required.")
    try:
        qty = Decimal(str(value))
    except Exception:
        raise ValueError(f"{field_name} must be a valid number.")
    if qty <= 0:
        raise ValueError(f"{field_name} must be positive.")
    return qty


def _check_stock_permission(ctx, warehouse, perm):
    """Raise PermissionError if ctx.user lacks *perm* for *warehouse*."""
    if not ctx.has_perm(perm):
        raise PermissionError(f"Permission '{perm}' required for this operation.")
    if not ctx.is_super_admin and not has_permission(ctx.user, perm, warehouse):
        raise PermissionError(f"Permission '{perm}' denied for this warehouse.")


def _check_org_scope(ctx, warehouse):
    if warehouse.organization_id != ctx.organization_id:
        raise PermissionError("Warehouse organization mismatch.")


def t_prepare_requisition(args, ctx):
    """Prepare a requisition creation proposal.

    Validates item/warehouse/quantity, checks available stock, and returns a
    structured payload for POST /api/requisitions/ without creating anything.
    """
    wh = _resolve_warehouse(ctx, args)
    _check_org_scope(ctx, wh)
    _check_stock_permission(ctx, wh, "REQUISITION_CREATE")

    item = _resolve_item(ctx, args)
    qty = _validate_positive_quantity(args.get("quantity"), "quantity")
    purpose = (args.get("purpose") or "Restock recommendation").strip()[:500]
    required_date = args.get("required_date")

    warnings = []
    balance = InventoryBalance.objects.filter(
        item=item, warehouse=wh, organization_id=ctx.organization_id
    ).first()
    available = float(balance.available_quantity) if balance else 0.0

    if available < float(qty):
        warnings.append(
            f"Requested quantity ({float(qty)}) exceeds available stock ({available})."
        )

    handoff = requisition_handoff(ctx.user, wh, item.id, float(qty), purpose=purpose)
    handoff["endpoint"] = "/api" + handoff.get("endpoint", "/requisitions/")
    handoff["tool_name"] = "prepare_requisition"
    handoff["warnings"] = warnings
    handoff["expected_effect"] = {
        "action": "CREATE_REQUISITION",
        "item_sku": item.sku,
        "requested_quantity": float(qty),
        "available_stock": available,
        "warehouse_id": str(wh.id),
    }
    handoff["confirmation_required"] = True
    return handoff


def t_prepare_reservation(args, ctx):
    """Prepare a reservation proposal for a requisition line.

    Reads the requisition line, calculates how much could be reserved, and
    returns a structured proposal without creating reservations.
    """
    wh = _resolve_warehouse(ctx, args)
    _check_org_scope(ctx, wh)
    _check_stock_permission(ctx, wh, "REQUISITION_APPROVE")

    line_id = args.get("line_id")
    if not line_id:
        raise ValueError("line_id is required.")
    line = RequisitionLine.objects.filter(
        id=line_id, requisition__warehouse=wh, requisition__organization_id=ctx.organization_id
    ).select_related("item").first()
    if line is None:
        raise ValueError("Requisition line not found in scope.")

    remaining = line.requested_quantity - line.approved_quantity
    balances = InventoryBalance.objects.filter(
        organization=ctx.organization_id, warehouse=wh, item=line.item,
        inventory_status="AVAILABLE", available_quantity__gt=0
    ).order_by("id")
    total_available = sum((float(b.available_quantity) for b in balances), 0.0)
    reservable = min(float(remaining), total_available) if remaining > 0 else 0.0

    warnings = []
    if remaining <= 0:
        warnings.append("Requisition line is fully approved; nothing to reserve.")
    if reservable < float(remaining) and remaining > 0:
        warnings.append(
            f"Only {reservable} of {float(remaining)} can be reserved from available stock."
        )

    return {
        "proposal_id": str(uuid.uuid4()),
        "tool_name": "prepare_reservation",
        "endpoint": f"/api/requisitions/{line.requisition_id}/actions/approve/",
        "method": "POST",
        "confirmation_required": True,
        "permission": "REQUISITION_APPROVE",
        "body": {},
        "expected_effect": {
            "action": "RESERVE",
            "requisition_id": str(line.requisition_id),
            "line_id": str(line_id),
            "item_sku": line.item.sku,
            "requested_quantity": float(line.requested_quantity),
            "remaining_to_reserve": float(remaining) if remaining > 0 else 0.0,
            "reservable_quantity": reservable,
            "available_stock": total_available,
        },
        "warnings": warnings,
        "explanation": (
            f"Approving requisition {line.requisition.number} would reserve up to "
            f"{reservable} of {float(remaining) if remaining > 0 else 0.0} requested units "
            f"for {line.item.sku}."
        ),
    }


def _prepare_stock_payload(operation, ctx, args, warehouse, item, location=None):
    """Build a common stock transaction proposal payload."""
    qty = _validate_positive_quantity(args.get("quantity"), "quantity")
    balance = InventoryBalance.objects.filter(
        item=item, warehouse=warehouse, location=location,
        organization_id=ctx.organization_id
    ).first()
    available = float(balance.available_quantity) if balance else 0.0
    on_hand = float(balance.quantity) if balance else 0.0
    warnings = []
    blocked = False
    if operation == "ISSUE" and available < float(qty):
        warnings.append(f"Insufficient available stock ({available}) for issue of {float(qty)}.")
        blocked = True

    return {
        "quantity": float(qty),
        "available_stock": available,
        "on_hand": on_hand,
        "warnings": warnings,
        "blocked": blocked,
    }


def t_prepare_stock_issue(args, ctx):
    """Prepare a stock issue proposal (POST /api/stock/ with operation=ISSUE)."""
    wh = _resolve_warehouse(ctx, args)
    _check_org_scope(ctx, wh)
    _check_stock_permission(ctx, wh, "STOCK_OUT")
    item = _resolve_item(ctx, args)
    loc = _resolve_location(ctx, args)
    if loc and loc.warehouse_id != wh.id:
        raise ValueError("Location does not belong to the selected warehouse.")

    check = _prepare_stock_payload("ISSUE", ctx, args, wh, item, loc)
    handoff = {
        "proposal_id": str(uuid.uuid4()),
        "tool_name": "prepare_stock_issue",
        "endpoint": "/api/stock/",
        "method": "POST",
        "confirmation_required": True,
        "permission": "STOCK_OUT",
        "body": {
            "operation": "ISSUE",
            "warehouse_id": str(wh.id),
            "item_id": str(item.id),
            "quantity": check["quantity"],
            "location_id": str(loc.id) if loc else None,
            "note": (args.get("note") or "").strip()[:500],
            "idempotency_key": (args.get("idempotency_key") or "").strip()[:120],
        },
        "expected_effect": {
            "action": "ISSUE",
            "item_sku": item.sku,
            "warehouse_id": str(wh.id),
            "quantity": check["quantity"],
            "available_before": check["available_stock"],
            "location_id": str(loc.id) if loc else None,
        },
        "warnings": check["warnings"],
        "blocked": check["blocked"],
        "explanation": (
            f"Issue {check['quantity']} units of {item.sku} from warehouse {wh.code}. "
            f"Available stock: {check['available_stock']}."
        ),
    }
    return handoff


def t_prepare_stock_return(args, ctx):
    """Prepare a stock return proposal (POST /api/stock/ with operation=RETURN)."""
    wh = _resolve_warehouse(ctx, args)
    _check_org_scope(ctx, wh)
    _check_stock_permission(ctx, wh, "STOCK_IN")
    item = _resolve_item(ctx, args)
    loc = _resolve_location(ctx, args)
    if loc and loc.warehouse_id != wh.id:
        raise ValueError("Location does not belong to the selected warehouse.")

    qty = _validate_positive_quantity(args.get("quantity"), "quantity")
    unit_cost = Decimal(str(args.get("unit_cost", "0") or "0"))

    return {
        "proposal_id": str(uuid.uuid4()),
        "tool_name": "prepare_stock_return",
        "endpoint": "/api/stock/",
        "method": "POST",
        "confirmation_required": True,
        "permission": "STOCK_IN",
        "body": {
            "operation": "RETURN",
            "warehouse_id": str(wh.id),
            "item_id": str(item.id),
            "quantity": float(qty),
            "location_id": str(loc.id) if loc else None,
            "unit_cost": str(unit_cost),
            "note": (args.get("note") or "").strip()[:500],
            "idempotency_key": (args.get("idempotency_key") or "").strip()[:120],
        },
        "expected_effect": {
            "action": "RETURN",
            "item_sku": item.sku,
            "warehouse_id": str(wh.id),
            "quantity": float(qty),
            "location_id": str(loc.id) if loc else None,
        },
        "warnings": [],
        "explanation": (
            f"Return {float(qty)} units of {item.sku} to warehouse {wh.code}."
        ),
    }


def t_prepare_transfer(args, ctx):
    """Prepare a stock transfer proposal (POST /api/transfers/)."""
    src_id = args.get("source_warehouse_id")
    dst_id = args.get("destination_warehouse_id")
    if not src_id or not dst_id:
        raise ValueError("source_warehouse_id and destination_warehouse_id are required.")
    src = Warehouse.objects.filter(pk=src_id, organization_id=ctx.organization_id).first()
    dst = Warehouse.objects.filter(pk=dst_id, organization_id=ctx.organization_id).first()
    if not src:
        raise PermissionError("Source warehouse not found in scope.")
    if not dst:
        raise PermissionError("Destination warehouse not found in scope.")
    if src.id == dst.id:
        raise ValueError("Source and destination warehouses must differ.")
    _check_stock_permission(ctx, src, "TRANSFER_CREATE")

    lines = args.get("lines") or []
    if not isinstance(lines, list) or len(lines) < 1:
        raise ValueError("At least one transfer line is required.")

    prepared_lines = []
    warnings = []
    for entry in lines:
        item = _resolve_item(ctx, {"item_id": entry.get("item_id")})
        qty = _validate_positive_quantity(entry.get("quantity"), "quantity")
        balance = InventoryBalance.objects.filter(
            item=item, warehouse=src, organization_id=ctx.organization_id
        ).first()
        available = float(balance.available_quantity) if balance else 0.0
        if available < float(qty):
            warnings.append(
                f"Item {item.sku}: requested {float(qty)} exceeds available {available}."
            )
        prepared_lines.append({
            "item_id": str(item.id),
            "quantity": float(qty),
        })

    return {
        "proposal_id": str(uuid.uuid4()),
        "tool_name": "prepare_transfer",
        "endpoint": "/api/transfers/",
        "method": "POST",
        "confirmation_required": True,
        "permission": "TRANSFER_CREATE",
        "body": {
            "source_warehouse_id": str(src.id),
            "destination_warehouse_id": str(dst.id),
            "note": (args.get("note") or "").strip()[:500],
            "lines": prepared_lines,
        },
        "expected_effect": {
            "action": "TRANSFER",
            "source_warehouse": src.code,
            "destination_warehouse": dst.code,
            "line_count": len(prepared_lines),
        },
        "warnings": warnings,
        "explanation": (
            f"Transfer {len(prepared_lines)} item(s) from {src.code} to {dst.code}. "
            f"Review stock levels before confirming."
        ),
    }


def t_prepare_transfer_receipt(args, ctx):
    """Prepare a transfer receipt proposal (POST /api/transfers/<pk>/receive/)."""
    transfer_id = args.get("transfer_id")
    if not transfer_id:
        raise ValueError("transfer_id is required.")
    tr = StockTransfer.objects.filter(
        pk=transfer_id, destination_warehouse__organization_id=ctx.organization_id
    ).first()
    if tr is None:
        raise ValueError("Transfer not found in scope.")
    _check_stock_permission(ctx, tr.destination_warehouse, "TRANSFER_RECEIVE")

    shipped_not_received = Decimal('0')
    for line in tr.lines.all():
        shipped_not_received += line.shipped_quantity - line.received_quantity

    return {
        "proposal_id": str(uuid.uuid4()),
        "tool_name": "prepare_transfer_receipt",
        "endpoint": f"/api/transfers/{tr.id}/actions/receive/",
        "method": "POST",
        "confirmation_required": True,
        "permission": "TRANSFER_RECEIVE",
        "body": {},
        "expected_effect": {
            "action": "TRANSFER_RECEIVE",
            "transfer_number": tr.number,
            "status": tr.status,
            "total_quantity_to_receive": str(shipped_not_received),
            "destination_warehouse_id": str(tr.destination_warehouse_id),
        },
        "warnings": [],
        "explanation": (
            f"Receive transfer {tr.number}: {shipped_not_received} unit(s) to be received "
            f"into {tr.destination_warehouse.code}."
        ),
    }


def t_prepare_stock_adjustment(args, ctx):
    """Prepare a stock adjustment proposal (POST /api/stock/ with operation=ADJUSTMENT)."""
    wh = _resolve_warehouse(ctx, args)
    _check_org_scope(ctx, wh)
    _check_stock_permission(ctx, wh, "STOCK_OUT")
    item = _resolve_item(ctx, args)
    loc = _resolve_location(ctx, args)
    if loc and loc.warehouse_id != wh.id:
        raise ValueError("Location does not belong to the selected warehouse.")

    qty = Decimal(str(args.get("quantity") or "0"))
    if qty == 0:
        raise ValueError("quantity must be non-zero for adjustment.")
    adjustment_type = args.get("adjustment_type", "MANUAL")

    balance = InventoryBalance.objects.filter(
        item=item, warehouse=wh, location=loc,
        organization_id=ctx.organization_id
    ).first()
    current_qty = float(balance.quantity) if balance else 0.0

    warnings = []
    if current_qty + float(qty) < 0:
        warnings.append(
            f"Adjustment of {float(qty)} would result in negative stock "
            f"(current: {current_qty})."
        )

    return {
        "proposal_id": str(uuid.uuid4()),
        "tool_name": "prepare_stock_adjustment",
        "endpoint": "/api/stock/",
        "method": "POST",
        "confirmation_required": True,
        "permission": "STOCK_OUT",
        "body": {
            "operation": "ADJUSTMENT",
            "warehouse_id": str(wh.id),
            "item_id": str(item.id),
            "quantity": str(abs(float(qty))),
            "location_id": str(loc.id) if loc else None,
            "note": f"Adjustment ({adjustment_type}): {qty}; current_qty={current_qty}. "
                    + (args.get("reason") or "").strip()[:400],
            "idempotency_key": (args.get("idempotency_key") or "").strip()[:120],
        },
        "expected_effect": {
            "action": "ADJUSTMENT",
            "item_sku": item.sku,
            "warehouse_id": str(wh.id),
            "adjustment_quantity": str(float(qty)),
            "current_quantity": current_qty,
            "projected_quantity": current_qty + float(qty),
            "adjustment_type": adjustment_type,
        },
        "warnings": warnings,
        "explanation": (
            f"Adjust {item.sku} in {wh.code} by {float(qty)} units "
            f"(current: {current_qty}, projected: {current_qty + float(qty)})."
        ),
    }


def t_prepare_damage(args, ctx: AgentContext) -> Dict[str, Any]:
    """Prepare a stock damage proposal (POST /api/stock/ with operation=DAMAGE)."""
    wh = _resolve_warehouse(ctx, args)
    _check_org_scope(ctx, wh)
    _check_stock_permission(ctx, wh, "STOCK_OUT")
    item = _resolve_item(ctx, args)
    loc = _resolve_location(ctx, args)
    if loc and loc.warehouse_id != wh.id:
        raise ValueError("Location does not belong to the selected warehouse.")

    qty = Decimal(str(args.get("quantity") or "0"))
    if qty == 0:
        raise ValueError("quantity must be non-zero for damage.")

    bal = InventoryBalance.objects.filter(
        item=item, warehouse=wh, location=loc,
        organization_id=ctx.organization_id, inventory_status='AVAILABLE'
    ).first()
    available_qty = float(bal.available_quantity) if bal else 0.0

    warnings = []
    if qty > available_qty:
        warnings.append(
            f"Damaging {float(qty)} units would exceed available stock "
            f"(current available: {available_qty})."
        )

    damaged_bal = InventoryBalance.objects.filter(
        item=item, warehouse=wh, location=loc,
        organization_id=ctx.organization_id, inventory_status='DAMAGED'
    ).first()
    current_damaged = float(damaged_bal.quantity) if damaged_bal else 0.0

    return {
        "proposal_id": str(uuid.uuid4()),
        "tool_name": "prepare_damage",
        "endpoint": "/api/stock/",
        "method": "POST",
        "confirmation_required": True,
        "permission": "STOCK_OUT",
        "body": {
            "operation": "DAMAGE",
            "warehouse_id": str(wh.id),
            "item_id": str(item.id),
            "quantity": str(qty) if qty == qty.to_integral_value() else str(float(qty)),
            "location_id": str(loc.id) if loc else None,
            "note": "Damage report: " + (args.get("reason") or "").strip()[:400],
            "idempotency_key": (args.get("idempotency_key") or "").strip()[:120],
        },
        "expected_effect": {
            "action": "DAMAGE",
            "item_sku": item.sku,
            "warehouse_id": str(wh.id),
            "damage_quantity": str(float(qty)),
            "current_available": available_qty,
            "projected_available": available_qty - float(qty),
            "current_damaged": current_damaged,
            "projected_damaged": current_damaged + float(qty),
        },
        "warnings": warnings,
        "explanation": (
            f"Report {float(qty)} units of {item.sku} as damaged in {wh.code} "
            f"(current available: {available_qty}, projected: {available_qty - float(qty)})."
        ),
    }


def t_prepare_audit(args, ctx):
    """Prepare an audit creation proposal (POST /api/audits/)."""
    wh = _resolve_warehouse(ctx, args)
    _check_org_scope(ctx, wh)
    _check_stock_permission(ctx, wh, "AUDIT_CREATE")
    loc = _resolve_location(ctx, args)
    if loc and loc.warehouse_id != wh.id:
        raise ValueError("Location does not belong to the selected warehouse.")

    auditor_ids = args.get("auditor_ids") or []
    if not isinstance(auditor_ids, list) or len(auditor_ids) < 1:
        raise ValueError("auditor_ids must be a non-empty list.")

    return {
        "proposal_id": str(uuid.uuid4()),
        "tool_name": "prepare_audit",
        "endpoint": "/api/audits/",
        "method": "POST",
        "confirmation_required": True,
        "permission": "AUDIT_CREATE",
        "body": {
            "warehouse_id": str(wh.id),
            "location_id": str(loc.id) if loc else None,
            "auditor_ids": [int(x) for x in auditor_ids],
        },
        "expected_effect": {
            "action": "CREATE_AUDIT",
            "warehouse_id": str(wh.id),
            "location_id": str(loc.id) if loc else None,
            "auditor_count": len(auditor_ids),
        },
        "warnings": [],
        "explanation": (
            f"Create a stock audit for warehouse {wh.code}"
            + (f" at location {loc.code}" if loc else "")
            + f" with {len(auditor_ids)} auditor(s)."
        ),
    }


def t_prepare_audit_adjustment(args, ctx):
    """Prepare an audit variance adjustment proposal.

    When an audit is approved with variance, positive variance receives stock
    and negative variance issues stock. This proposal prepares the adjustment
    payload without creating a transaction.
    """
    wh = _resolve_warehouse(ctx, args)
    _check_org_scope(ctx, wh)
    _check_stock_permission(ctx, wh, "AUDIT_APPROVE")
    item = _resolve_item(ctx, args)
    loc = _resolve_location(ctx, args)
    if loc and loc.warehouse_id != wh.id:
        raise ValueError("Location does not belong to the selected warehouse.")

    variance = Decimal(str(args.get("variance") or "0"))
    if variance == 0:
        raise ValueError("variance must be non-zero.")
    audit_note = (args.get("audit_note") or "").strip()[:500]

    balance = InventoryBalance.objects.filter(
        item=item, warehouse=wh, location=loc,
        organization_id=ctx.organization_id
    ).first()
    current_qty = float(balance.quantity) if balance else 0.0

    operation = "RECEIPT" if variance > 0 else "ISSUE"
    qty = abs(float(variance))

    warnings = []
    if operation == "ISSUE" and current_qty < qty:
        warnings.append(
            f"Issue of {qty} exceeds current stock ({current_qty})."
        )

    return {
        "proposal_id": str(uuid.uuid4()),
        "tool_name": "prepare_audit_adjustment",
        "endpoint": "/api/stock/",
        "method": "POST",
        "confirmation_required": True,
        "permission": "AUDIT_APPROVE",
        "body": {
            "operation": "ADJUSTMENT",
            "warehouse_id": str(wh.id),
            "item_id": str(item.id),
            "quantity": str(qty),
            "location_id": str(loc.id) if loc else None,
            "note": f"Audit adjustment ({operation}): variance {variance}. {audit_note}",
            "idempotency_key": (args.get("idempotency_key") or "").strip()[:120],
        },
        "expected_effect": {
            "action": "AUDIT_ADJUSTMENT",
            "item_sku": item.sku,
            "warehouse_id": str(wh.id),
            "operation": operation,
            "quantity": qty,
            "current_quantity": current_qty,
            "projected_quantity": current_qty + float(variance),
        },
        "warnings": warnings,
        "explanation": (
            f"Audit adjustment for {item.sku} in {wh.code}: "
            f"{operation} {qty} units (variance {variance}, current {current_qty})."
        ),
    }


def build_default_registry() -> AgentToolRegistry:
    """Build the canonical Phase 2.2 tool registry (READ + PROPOSE)."""
    reg = AgentToolRegistry()

    # search_items
    reg.register(AgentTool(
        name="search_items",
        description="Search for inventory items by SKU, name, or free-text query.",
        input_schema={
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Search term for item name, SKU, or description."},
                "limit": {"type": "integer", "description": "Maximum results to return.", "default": 50},
            },
            "required": [],
        },
        output_schema={
            "type": "object",
            "properties": {
                "count": {"type": "integer"},
                "items": {"type": "array"},
            },
        },
        permission="STOCK_VIEW",
        scope=SCOPE_ORG,
        operation_type=READ,
        confirmation_required=False,
        idempotency_policy="none",
        audit_event="AGENT_TOOL_SEARCH_ITEMS",
        timeout_seconds=10,
    ), t_search_items)

    # get_item
    reg.register(AgentTool(
        name="get_item",
        description="Retrieve details for a specific item including its unit of measure and total on-hand stock.",
        input_schema={
            "type": "object",
            "properties": {
                "item_id": {"type": "string", "description": "Database ID of the item."},
            },
            "required": ["item_id"],
        },
        output_schema={"type": "object", "properties": {"item": {"type": "object"}, "total_on_hand": {"type": "string"}}},
        permission="STOCK_VIEW",
        scope=SCOPE_ORG,
        operation_type=READ,
        confirmation_required=False,
        idempotency_policy="none",
        audit_event="AGENT_TOOL_GET_ITEM",
        timeout_seconds=10,
    ), t_get_item)

    # get_warehouses
    reg.register(AgentTool(
        name="get_warehouses",
        description="List warehouses the authenticated user is authorized to view.",
        input_schema={"type": "object", "properties": {}, "required": []},
        output_schema={"type": "object", "properties": {"warehouses": {"type": "array"}}},
        permission="STOCK_VIEW",
        scope=SCOPE_ORG,
        operation_type=READ,
        confirmation_required=False,
        idempotency_policy="none",
        audit_event="AGENT_TOOL_GET_WAREHOUSES",
        timeout_seconds=10,
    ), t_get_warehouses)

    # get_locations
    reg.register(AgentTool(
        name="get_locations",
        description="List storage locations within a warehouse the user is authorized to view.",
        input_schema={
            "type": "object",
            "properties": {
                "warehouse_id": {"type": "string", "description": "Warehouse to list locations for."},
            },
            "required": [],
        },
        output_schema={"type": "object", "properties": {"locations": {"type": "array"}}},
        permission="STOCK_VIEW",
        scope=SCOPE_WAREHOUSE,
        operation_type=READ,
        confirmation_required=False,
        idempotency_policy="none",
        audit_event="AGENT_TOOL_GET_LOCATIONS",
        timeout_seconds=10,
    ), t_get_locations)

    # get_current_stock
    reg.register(AgentTool(
        name="get_current_stock",
        description="Get current on-hand, reserved, and available stock for an item in a specific warehouse.",
        input_schema={
            "type": "object",
            "properties": {
                "item_id": {"type": "string"},
                "warehouse_id": {"type": "string"},
            },
            "required": ["item_id", "warehouse_id"],
        },
        output_schema={
            "type": "object",
            "properties": {
                "on_hand": {"type": "string"},
                "reserved": {"type": "string"},
                "available": {"type": "string"},
            },
        },
        permission="STOCK_VIEW",
        scope=SCOPE_WAREHOUSE,
        operation_type=READ,
        confirmation_required=False,
        idempotency_policy="none",
        audit_event="AGENT_TOOL_GET_CURRENT_STOCK",
        timeout_seconds=10,
    ), t_get_current_stock)

    # get_available_stock
    reg.register(AgentTool(
        name="get_available_stock",
        description="Get available (unreserved) stock for an item in a warehouse.",
        input_schema={
            "type": "object",
            "properties": {
                "item_id": {"type": "string"},
                "warehouse_id": {"type": "string"},
            },
            "required": ["item_id", "warehouse_id"],
        },
        output_schema={
            "type": "object",
            "properties": {"available": {"type": "string"}, "on_hand": {"type": "string"}, "reserved": {"type": "string"}},
        },
        permission="STOCK_VIEW",
        scope=SCOPE_WAREHOUSE,
        operation_type=READ,
        confirmation_required=False,
        idempotency_policy="none",
        audit_event="AGENT_TOOL_GET_AVAILABLE_STOCK",
        timeout_seconds=10,
    ), t_get_available_stock)

    # get_stock_by_warehouse
    reg.register(AgentTool(
        name="get_stock_by_warehouse",
        description="Get stock levels for an item across all warehouses the user can access.",
        input_schema={
            "type": "object",
            "properties": {"item_id": {"type": "string"}},
            "required": ["item_id"],
        },
        output_schema={"type": "object", "properties": {"by_warehouse": {"type": "array"}}},
        permission="STOCK_VIEW",
        scope=SCOPE_ORG,
        operation_type=READ,
        confirmation_required=False,
        idempotency_policy="none",
        audit_event="AGENT_TOOL_GET_STOCK_BY_WAREHOUSE",
        timeout_seconds=10,
    ), t_get_stock_by_warehouse)

    # get_stock_by_location
    reg.register(AgentTool(
        name="get_stock_by_location",
        description="Get stock units for an item, optionally filtered by location within a warehouse.",
        input_schema={
            "type": "object",
            "properties": {
                "item_id": {"type": "string"},
                "warehouse_id": {"type": "string"},
                "location_id": {"type": "string"},
            },
            "required": ["item_id"],
        },
        output_schema={"type": "object", "properties": {"by_location": {"type": "array"}}},
        permission="STOCK_VIEW",
        scope=SCOPE_LOCATION,
        operation_type=READ,
        confirmation_required=False,
        idempotency_policy="none",
        audit_event="AGENT_TOOL_GET_STOCK_BY_LOCATION",
        timeout_seconds=10,
    ), t_get_stock_by_location)

    # get_item_movements
    reg.register(AgentTool(
        name="get_item_movements",
        description="Get recent inventory movements (transactions) for an item, optionally within a warehouse.",
        input_schema={
            "type": "object",
            "properties": {
                "item_id": {"type": "string"},
                "warehouse_id": {"type": "string"},
                "limit": {"type": "integer", "default": 50},
            },
            "required": ["item_id"],
        },
        output_schema={"type": "object", "properties": {"movements": {"type": "array"}}},
        permission="STOCK_VIEW",
        scope=SCOPE_WAREHOUSE,
        operation_type=READ,
        confirmation_required=False,
        idempotency_policy="none",
        audit_event="AGENT_TOOL_GET_ITEM_MOVEMENTS",
        timeout_seconds=10,
    ), t_get_item_movements)

    # search_requisitions
    reg.register(AgentTool(
        name="search_requisitions",
        description="Search purchase/internal requisitions by status.",
        input_schema={
            "type": "object",
            "properties": {
                "status": {"type": "string", "description": "Filter by requisition status."},
                "limit": {"type": "integer", "default": 50},
            },
            "required": [],
        },
        output_schema={"type": "object", "properties": {"requisitions": {"type": "array"}, "count": {"type": "integer"}}},
        permission="REQ_VIEW",
        scope=SCOPE_ORG,
        operation_type=READ,
        confirmation_required=False,
        idempotency_policy="none",
        audit_event="AGENT_TOOL_SEARCH_REQUISITIONS",
        timeout_seconds=10,
    ), t_search_requisitions)

    # search_transfers
    reg.register(AgentTool(
        name="search_transfers",
        description="Search inter-warehouse stock transfers by status.",
        input_schema={
            "type": "object",
            "properties": {
                "status": {"type": "string", "description": "Filter by transfer status."},
                "limit": {"type": "integer", "default": 50},
            },
            "required": [],
        },
        output_schema={"type": "object", "properties": {"transfers": {"type": "array"}, "count": {"type": "integer"}}},
        permission="TRANSFER_VIEW",
        scope=SCOPE_ORG,
        operation_type=READ,
        confirmation_required=False,
        idempotency_policy="none",
        audit_event="AGENT_TOOL_SEARCH_TRANSFERS",
        timeout_seconds=10,
    ), t_search_transfers)

    # search_audits
    reg.register(AgentTool(
        name="search_audits",
        description="Search audit log entries (organization-scoped).",
        input_schema={
            "type": "object",
            "properties": {
                "limit": {"type": "integer", "default": 50},
            },
            "required": [],
        },
        output_schema={"type": "object", "properties": {"audits": {"type": "array"}, "count": {"type": "integer"}}},
        permission="AUDIT_VIEW",
        scope=SCOPE_ORG,
        operation_type=READ,
        confirmation_required=False,
        idempotency_policy="none",
        audit_event="AGENT_TOOL_SEARCH_AUDITS",
        timeout_seconds=10,
    ), t_search_audits)

    # get_forecast
    reg.register(AgentTool(
        name="get_forecast",
        description="Generate a demand forecast for an item in a warehouse over a number of days.",
        input_schema={
            "type": "object",
            "properties": {
                "item_id": {"type": "string"},
                "warehouse_id": {"type": "string"},
                "days": {"type": "integer", "default": 30},
            },
            "required": ["item_id", "warehouse_id"],
        },
        output_schema={"type": "object", "properties": {"forecast": {"type": "object"}}},
        permission="FORECAST_VIEW",
        scope=SCOPE_WAREHOUSE,
        operation_type=READ,
        confirmation_required=False,
        idempotency_policy="none",
        audit_event="AGENT_TOOL_GET_FORECAST",
        timeout_seconds=30,
    ), t_get_forecast)

    # get_reorder_recommendations
    reg.register(AgentTool(
        name="get_reorder_recommendations",
        description="Get reorder recommendations for a warehouse.",
        input_schema={
            "type": "object",
            "properties": {"warehouse_id": {"type": "string"}},
            "required": ["warehouse_id"],
        },
        output_schema={"type": "object", "properties": {"recommendations": {"type": "object"}}},
        permission="STOCK_VIEW",
        scope=SCOPE_WAREHOUSE,
        operation_type=READ,
        confirmation_required=False,
        idempotency_policy="none",
        audit_event="AGENT_TOOL_GET_REORDER_RECOMMENDATIONS",
        timeout_seconds=30,
    ), t_get_reorder_recommendations)

    # get_anomalies
    reg.register(AgentTool(
        name="get_anomalies",
        description="Detect inventory anomalies for a warehouse.",
        input_schema={
            "type": "object",
            "properties": {"warehouse_id": {"type": "string"}},
            "required": ["warehouse_id"],
        },
        output_schema={"type": "object", "properties": {"anomalies": {"type": "object"}}},
        permission="STOCK_VIEW",
        scope=SCOPE_WAREHOUSE,
        operation_type=READ,
        confirmation_required=False,
        idempotency_policy="none",
        audit_event="AGENT_TOOL_GET_ANOMALIES",
        timeout_seconds=30,
    ), t_get_anomalies)

    # get_reports
    reg.register(AgentTool(
        name="get_reports",
        description="Generate inventory reports (summary, forecast_dashboard, slow_stock, redistribution).",
        input_schema={
            "type": "object",
            "properties": {
                "warehouse_id": {"type": "string"},
                "type": {"type": "string", "enum": ["summary", "forecast_dashboard", "slow_stock", "redistribution"], "default": "summary"},
                "days_ahead": {"type": "integer", "default": 7},
            },
            "required": ["warehouse_id"],
        },
        output_schema={"type": "object", "properties": {"report": {"type": "object"}}},
        permission="STOCK_VIEW",
        scope=SCOPE_WAREHOUSE,
        operation_type=READ,
        confirmation_required=False,
        idempotency_policy="none",
        audit_event="AGENT_TOOL_GET_REPORTS",
        timeout_seconds=30,
     ), t_get_reports)

    # get_stockout_predictions  (Phase 2.7)
    reg.register(AgentTool(
        name="get_stockout_predictions",
        description="Predict stockout risk (HIGH/MEDIUM/LOW/UNKNOWN) for an item over the next N days, based on historical consumption and current availability. Returns confidence derived from data sufficiency — never fabricated.",
        input_schema={
            "type": "object",
            "properties": {
                "item_id": {"type": "string", "description": "ID of the item to predict stockout for."},
                "warehouse_id": {"type": "string", "description": "Warehouse to check stock for."},
                "days_ahead": {"type": "integer", "default": 7, "description": "Prediction horizon in days."},
            },
            "required": ["item_id", "warehouse_id"],
        },
        output_schema={
            "type": "object",
            "properties": {
                "prediction": {"type": "object"},
            },
        },
        permission="STOCK_VIEW",
        scope=SCOPE_WAREHOUSE,
        operation_type=READ,
        confirmation_required=False,
        idempotency_policy="none",
        audit_event="AGENT_TOOL_STOCKOUT_PREDICTION",
        timeout_seconds=15,
    ), t_get_stockout_predictions)

    # get_cycle_count_priority  (Phase 2.7)
    reg.register(AgentTool(
        name="get_cycle_count_priority",
        description="Rank items to physically count next, based on anomaly scores, count variance, and book value. Read-only — no cycle counts are created.",
        input_schema={
            "type": "object",
            "properties": {
                "warehouse_id": {"type": "string", "description": "Warehouse to rank items for."},
                "limit": {"type": "integer", "default": 50, "description": "Maximum items to return."},
            },
            "required": ["warehouse_id"],
        },
        output_schema={"type": "object", "properties": {"priority": {"type": "array"}}},
        permission="AUDIT_VIEW",
        scope=SCOPE_WAREHOUSE,
        operation_type=READ,
        confirmation_required=False,
        idempotency_policy="none",
        audit_event="AGENT_TOOL_CYCLE_COUNT_PRIORITY",
        timeout_seconds=30,
    ), t_get_cycle_count_priority)

    # get_audit_insights  (Phase 2.7)
    reg.register(AgentTool(
        name="get_audit_insights",
        description="Provide neutral management insights combining anomaly detection and audit data. Reports statistical discrepancies for review — never accuses of wrongdoing.",
        input_schema={
            "type": "object",
            "properties": {
                "warehouse_id": {"type": "string", "description": "Warehouse to analyze."},
            },
            "required": ["warehouse_id"],
        },
        output_schema={"type": "object", "properties": {"insights": {"type": "object"}}},
        permission="AUDIT_VIEW",
        scope=SCOPE_WAREHOUSE,
        operation_type=READ,
        confirmation_required=False,
        idempotency_policy="none",
        audit_event="AGENT_TOOL_AUDIT_INSIGHTS",
        timeout_seconds=30,
    ), t_get_audit_insights)

    # === PROPOSAL TOOLS (Phase 2.2) ===

    # prepare_requisition
    reg.register(AgentTool(
        name="prepare_requisition",
        description="Prepare a requisition creation proposal for restocking an item. Returns a structured payload for review; does not create a requisition.",
        input_schema={
            "type": "object",
            "properties": {
                "item_id": {"type": "string"},
                "warehouse_id": {"type": "string"},
                "quantity": {"type": "number"},
                "purpose": {"type": "string"},
                "required_date": {"type": "string", "format": "date"},
            },
            "required": ["item_id", "warehouse_id", "quantity"],
        },
        output_schema={
            "type": "object",
            "properties": {
                "endpoint": {"type": "string"},
                "body": {"type": "object"},
                "expected_effect": {"type": "object"},
                "warnings": {"type": "array"},
            },
        },
        permission="REQUISITION_CREATE",
        scope=SCOPE_WAREHOUSE,
        operation_type=PROPOSE,
        confirmation_required=True,
        idempotency_policy="request_id",
        audit_event="AGENT_TOOL_PREPARE_REQUISITION",
        timeout_seconds=10,
    ), t_prepare_requisition)

    # prepare_reservation
    reg.register(AgentTool(
        name="prepare_reservation",
        description="Prepare a reservation proposal for a requisition line. Calculates reservable quantity without creating reservations.",
        input_schema={
            "type": "object",
            "properties": {
                "line_id": {"type": "string"},
                "warehouse_id": {"type": "string"},
            },
            "required": ["line_id", "warehouse_id"],
        },
        output_schema={
            "type": "object",
            "properties": {
                "endpoint": {"type": "string"},
                "expected_effect": {"type": "object"},
                "warnings": {"type": "array"},
            },
        },
        permission="REQUISITION_APPROVE",
        scope=SCOPE_WAREHOUSE,
        operation_type=PROPOSE,
        confirmation_required=True,
        idempotency_policy="request_id",
        audit_event="AGENT_TOOL_PREPARE_RESERVATION",
        timeout_seconds=10,
    ), t_prepare_reservation)

    # prepare_stock_issue
    reg.register(AgentTool(
        name="prepare_stock_issue",
        description="Prepare a stock issue proposal for POST /api/stock/ with operation=ISSUE. Validates available stock; does not execute the transaction.",
        input_schema={
            "type": "object",
            "properties": {
                "item_id": {"type": "string"},
                "warehouse_id": {"type": "string"},
                "quantity": {"type": "number"},
                "location_id": {"type": "string"},
                "note": {"type": "string"},
                "idempotency_key": {"type": "string"},
            },
            "required": ["item_id", "warehouse_id", "quantity"],
        },
        output_schema={
            "type": "object",
            "properties": {
                "endpoint": {"type": "string"},
                "body": {"type": "object"},
                "expected_effect": {"type": "object"},
                "warnings": {"type": "array"},
                "blocked": {"type": "boolean"},
            },
        },
        permission="STOCK_OUT",
        scope=SCOPE_WAREHOUSE,
        operation_type=PROPOSE,
        confirmation_required=True,
        idempotency_policy="request_id",
        audit_event="AGENT_TOOL_PREPARE_STOCK_ISSUE",
        timeout_seconds=10,
    ), t_prepare_stock_issue)

    # prepare_stock_return
    reg.register(AgentTool(
        name="prepare_stock_return",
        description="Prepare a stock return proposal for POST /api/stock/ with operation=RETURN. Does not execute the transaction.",
        input_schema={
            "type": "object",
            "properties": {
                "item_id": {"type": "string"},
                "warehouse_id": {"type": "string"},
                "quantity": {"type": "number"},
                "location_id": {"type": "string"},
                "unit_cost": {"type": "number"},
                "note": {"type": "string"},
                "idempotency_key": {"type": "string"},
            },
            "required": ["item_id", "warehouse_id", "quantity"],
        },
        output_schema={
            "type": "object",
            "properties": {
                "endpoint": {"type": "string"},
                "body": {"type": "object"},
                "expected_effect": {"type": "object"},
                "warnings": {"type": "array"},
            },
        },
        permission="STOCK_IN",
        scope=SCOPE_WAREHOUSE,
        operation_type=PROPOSE,
        confirmation_required=True,
        idempotency_policy="request_id",
        audit_event="AGENT_TOOL_PREPARE_STOCK_RETURN",
        timeout_seconds=10,
    ), t_prepare_stock_return)

    # prepare_transfer
    reg.register(AgentTool(
        name="prepare_transfer",
        description="Prepare a stock transfer proposal for POST /api/transfers/. Validates available stock at source; does not create the transfer.",
        input_schema={
            "type": "object",
            "properties": {
                "source_warehouse_id": {"type": "string"},
                "destination_warehouse_id": {"type": "string"},
                "lines": {"type": "array", "items": {"type": "object"}},
                "note": {"type": "string"},
            },
            "required": ["source_warehouse_id", "destination_warehouse_id", "lines"],
        },
        output_schema={
            "type": "object",
            "properties": {
                "endpoint": {"type": "string"},
                "body": {"type": "object"},
                "expected_effect": {"type": "object"},
                "warnings": {"type": "array"},
            },
        },
        permission="TRANSFER_CREATE",
        scope=SCOPE_WAREHOUSE,
        operation_type=PROPOSE,
        confirmation_required=True,
        idempotency_policy="request_id",
        audit_event="AGENT_TOOL_PREPARE_TRANSFER",
        timeout_seconds=10,
    ), t_prepare_transfer)

    # prepare_transfer_receipt
    reg.register(AgentTool(
        name="prepare_transfer_receipt",
        description="Prepare a transfer receipt proposal for POST /api/transfers/<id>/actions/receive/. Validates destination warehouse scope; does not execute the receipt.",
        input_schema={
            "type": "object",
            "properties": {
                "transfer_id": {"type": "string"},
            },
            "required": ["transfer_id"],
        },
        output_schema={
            "type": "object",
            "properties": {
                "endpoint": {"type": "string"},
                "expected_effect": {"type": "object"},
                "warnings": {"type": "array"},
            },
        },
        permission="TRANSFER_RECEIVE",
        scope=SCOPE_WAREHOUSE,
        operation_type=PROPOSE,
        confirmation_required=True,
        idempotency_policy="request_id",
        audit_event="AGENT_TOOL_PREPARE_TRANSFER_RECEIPT",
        timeout_seconds=10,
    ), t_prepare_transfer_receipt)

    # prepare_stock_adjustment
    reg.register(AgentTool(
        name="prepare_stock_adjustment",
        description="Prepare a stock adjustment proposal for POST /api/stock/ with operation=ADJUSTMENT. Checks for negative stock; does not execute the transaction.",
        input_schema={
            "type": "object",
            "properties": {
                "item_id": {"type": "string"},
                "warehouse_id": {"type": "string"},
                "quantity": {"type": "number"},
                "location_id": {"type": "string"},
                "adjustment_type": {"type": "string"},
                "reason": {"type": "string"},
                "idempotency_key": {"type": "string"},
            },
            "required": ["item_id", "warehouse_id", "quantity"],
        },
        output_schema={
            "type": "object",
            "properties": {
                "endpoint": {"type": "string"},
                "body": {"type": "object"},
                "expected_effect": {"type": "object"},
                "warnings": {"type": "array"},
            },
        },
        permission="STOCK_OUT",
        scope=SCOPE_WAREHOUSE,
        operation_type=PROPOSE,
        confirmation_required=True,
        idempotency_policy="request_id",
        audit_event="AGENT_TOOL_PREPARE_STOCK_ADJUSTMENT",
        timeout_seconds=10,
    ), t_prepare_stock_adjustment)

    # prepare_damage
    reg.register(AgentTool(
        name="prepare_damage",
        description="Prepare a stock damage proposal for POST /api/stock/ with operation=DAMAGE. Checks for insufficient stock; does not execute the transaction.",
        input_schema={
            "type": "object",
            "properties": {
                "item_id": {"type": "string"},
                "warehouse_id": {"type": "string"},
                "quantity": {"type": "number"},
                "location_id": {"type": "string"},
                "reason": {"type": "string"},
                "idempotency_key": {"type": "string"},
            },
            "required": ["item_id", "warehouse_id", "quantity"],
        },
        output_schema={
            "type": "object",
            "properties": {
                "endpoint": {"type": "string"},
                "body": {"type": "object"},
                "expected_effect": {"type": "object"},
                "warnings": {"type": "array"},
            },
        },
        permission="STOCK_OUT",
        scope=SCOPE_WAREHOUSE,
        operation_type=PROPOSE,
        confirmation_required=True,
        idempotency_policy="request_id",
        audit_event="AGENT_TOOL_PREPARE_DAMAGE",
        timeout_seconds=10,
    ), t_prepare_damage)

    # prepare_audit
    reg.register(AgentTool(
        name="prepare_audit",
        description="Prepare a stock audit creation proposal for POST /api/audits/. Does not create the audit.",
        input_schema={
            "type": "object",
            "properties": {
                "warehouse_id": {"type": "string"},
                "location_id": {"type": "string"},
                "auditor_ids": {"type": "array", "items": {"type": "integer"}},
            },
            "required": ["warehouse_id", "auditor_ids"],
        },
        output_schema={
            "type": "object",
            "properties": {
                "endpoint": {"type": "string"},
                "body": {"type": "object"},
                "expected_effect": {"type": "object"},
            },
        },
        permission="AUDIT_CREATE",
        scope=SCOPE_WAREHOUSE,
        operation_type=PROPOSE,
        confirmation_required=True,
        idempotency_policy="request_id",
        audit_event="AGENT_TOOL_PREPARE_AUDIT",
        timeout_seconds=10,
    ), t_prepare_audit)

    # prepare_audit_adjustment
    reg.register(AgentTool(
        name="prepare_audit_adjustment",
        description="Prepare an audit variance adjustment proposal. Does not create a transaction; shows projected quantities and warnings for negative stock.",
        input_schema={
            "type": "object",
            "properties": {
                "item_id": {"type": "string"},
                "warehouse_id": {"type": "string"},
                "location_id": {"type": "string"},
                "variance": {"type": "number"},
                "audit_note": {"type": "string"},
                "idempotency_key": {"type": "string"},
            },
            "required": ["item_id", "warehouse_id", "variance"],
        },
        output_schema={
            "type": "object",
            "properties": {
                "endpoint": {"type": "string"},
                "body": {"type": "object"},
                "expected_effect": {"type": "object"},
                "warnings": {"type": "array"},
            },
        },
        permission="AUDIT_APPROVE",
        scope=SCOPE_WAREHOUSE,
        operation_type=PROPOSE,
        confirmation_required=True,
        idempotency_policy="request_id",
        audit_event="AGENT_TOOL_PREPARE_AUDIT_ADJUSTMENT",
        timeout_seconds=10,
    ), t_prepare_audit_adjustment)

    return reg


# Single shared instance
_DEFAULT_REGISTRY: Optional[AgentToolRegistry] = None


def get_registry() -> AgentToolRegistry:
    global _DEFAULT_REGISTRY
    if _DEFAULT_REGISTRY is None:
        _DEFAULT_REGISTRY = build_default_registry()
    return _DEFAULT_REGISTRY
