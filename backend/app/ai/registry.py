"""Typed, allow-listed tool registry for the AI layer.

Every AI capability is exposed as an explicitly registered tool. The registry is
the single source of truth for which tools exist; the controller enforces
authorization before any handler runs. Unknown tool calls are rejected so the
provider/model cannot invent tools.
"""
from dataclasses import dataclass
from typing import Any, Callable, Dict, List, Optional

from .exceptions import UnknownToolError


@dataclass(frozen=True)
class AITool:
    name: str
    description: str
    required_permission: str
    scope_behavior: str  # "warehouse" | "organization" | "global"
    schema: Dict[str, Any]
    handler: Callable
    source_label: str = "FACT"  # FACT | CALCULATION | SUMMARY — provenance label for evidence

    def describe(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "description": self.description,
            "required_permission": self.required_permission,
            "scope_behavior": self.scope_behavior,
            "schema": self.schema,
            "source_label": self.source_label,
        }


def _validate_args(schema: Dict[str, Any], args: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """Lightweight JSON-schema-style validation (no extra dependencies)."""
    args = args or {}
    if not isinstance(args, dict):
        raise UnknownToolError("Tool arguments must be a JSON object.")
    properties = schema.get("properties", {}) or {}
    required = schema.get("required", []) or []
    for key in required:
        if key not in args:
            raise UnknownToolError(f"Missing required argument '{key}' for tool.")
    for key, value in args.items():
        if key in properties:
            prop = properties[key]
            ptype = prop.get("type")
            type_map = {"string": str, "integer": int, "number": (int, float), "boolean": bool, "object": dict, "array": list}
            expected = type_map.get(ptype)
            if expected is not None and not isinstance(value, expected):
                raise UnknownToolError(f"Argument '{key}' must be of type {ptype}.")
            if ptype == "string" and "enum" in prop and value not in prop["enum"]:
                raise UnknownToolError(f"Argument '{key}' must be one of {prop['enum']}.")
    return args


class AIToolRegistry:
    def __init__(self) -> None:
        self._tools: Dict[str, AITool] = {}

    def register(self, tool: AITool) -> None:
        self._tools[tool.name] = tool

    def get(self, name: str) -> Optional[AITool]:
        return self._tools.get(name)

    def names(self) -> List[str]:
        return list(self._tools.keys())

    def describe_all(self) -> List[Dict[str, Any]]:
        return [t.describe() for t in self._tools.values()]

    def execute(self, tool_name: str, user, warehouse, args=None) -> Dict[str, Any]:
        tool = self.get(tool_name)
        if tool is None:
            raise UnknownToolError(f"Tool '{tool_name}' is not allowed.")
        validated = _validate_args(tool.schema, args)
        result = tool.handler(user, warehouse, validated)
        if not isinstance(result, dict):
            raise UnknownToolError("Tool handler must return a JSON-serializable dict.")
        # Bounded result size: cap large lists to avoid unbounded payloads / cost abuse.
        for key, value in list(result.items()):
            if isinstance(value, list) and len(value) > 200:
                result[key] = value[:200]
        result["_tool"] = tool_name
        result["_scope"] = {"organization": _org_id(user), "warehouse": _w(warehouse)}
        return result


def _org_id(user):
    try:
        from app.services import org_for
        org = org_for(user)
        return str(org.id) if org else None
    except Exception:
        return None


def _w(warehouse):
    return str(warehouse.id) if warehouse else None
