"""Authorization and policy hooks for the Stage-2 agent.

These hooks enforce the inventory authorization invariants at the domain layer:
  - Organization scope
  - Warehouse scope
  - Location scope
  - Operation-type safety (Phase 2.1 = READ-ONLY)

The policy checker is intentionally stateless and delegates to the existing
``app.services`` authorization helpers, so it is unit-testable without Django
DB setup.
"""
from typing import Any, Dict, List, Optional, Tuple

from .context import AgentContext
from .registry import (
    AgentTool, AgentToolRegistry,
    READ, PROPOSE, EXECUTE,
    SCOPE_ORG, SCOPE_WAREHOUSE, SCOPE_LOCATION,
)


class PolicyViolation(Exception):
    """Raised when a tool call violates authorization or safety policy."""


class PolicyChecker:
    """Validate tool calls against the agent context and Phase-2 policy.

    Phase 2 policy:
      - ``READ`` tools may be executed immediately when authorized.
      - ``PROPOSE`` tools may create structured action proposals.
      - ``EXECUTE`` tools are rejected (no automatic writes).
      - Warehouse-scoped tools require the warehouse to be in the user's
        authorized warehouse set.
      - Location-scoped tools require the location to be in the user's
        authorized location set.
      - Org-scoped tools carry no additional warehouse constraint, but the
        handler still scopes queries to ``ctx.organization_id``.
    """

    ALLOWED_OPERATION_TYPES = frozenset({READ, PROPOSE})

    def __init__(self, registry: AgentToolRegistry):
        self._registry = registry

    # -- introspection ------------------------------------------------------

    def available_tools(self, ctx: AgentContext) -> List[AgentTool]:
        return self._registry.allowed(ctx, ctx.current_warehouse_id)

    def available_tool_names(self, ctx: AgentContext) -> List[str]:
        return [t.name for t in self.available_tools(ctx)]

    # -- validation ---------------------------------------------------------

    def validate(self, ctx: AgentContext, tool_name: str, args: Dict[str, Any]) -> AgentTool:
        """Return the tool if it is allowed; raise :class:`PolicyViolation` otherwise."""
        tool = self._registry.get(tool_name)
        if tool is None:
            raise PolicyViolation(f"Unknown tool: {tool_name}")

        if tool.operation_type not in self.ALLOWED_OPERATION_TYPES:
            raise PolicyViolation(
                f"Operation type '{tool.operation_type}' for tool '{tool_name}' "
                f"is not allowed in the current phase (READ/PROPOSE only; EXECUTE is prohibited)."
            )

        if not ctx.has_perm(tool.permission):
            raise PolicyViolation(
                f"Permission '{tool.permission}' required for tool '{tool_name}'."
            )

        warehouse_id = args.get("warehouse_id") or ctx.current_warehouse_id
        if tool.scope == SCOPE_WAREHOUSE and warehouse_id is not None:
            if not ctx.warehouse_allowed(warehouse_id):
                raise PolicyViolation(f"Warehouse {warehouse_id} is not in scope for this user.")

        location_id = args.get("location_id") or ctx.current_location_id
        if tool.scope == SCOPE_LOCATION:
            if location_id is not None and not ctx.location_allowed(location_id):
                raise PolicyViolation(f"Location {location_id} is not in scope for this user.")
            if warehouse_id is not None and not ctx.warehouse_allowed(warehouse_id):
                raise PolicyViolation(f"Warehouse {warehouse_id} is not in scope for tool '{tool_name}'.")

        return tool

    # -- batch validation ---------------------------------------------------

    def validate_batch(self, ctx: AgentContext, calls: List[Tuple[str, Dict[str, Any]]]) -> List[Tuple[AgentTool, Dict[str, Any]]]:
        """Validate a batch of (tool_name, args) calls.

        Returns the list of validated (tool, args) tuples. Raises on the first
        invalid call so the caller can surface a single error.
        """
        validated: List[Tuple[AgentTool, Dict[str, Any]]] = []
        for name, args in calls:
            tool = self.validate(ctx, name, args or {})
            validated.append((tool, args))
        return validated
