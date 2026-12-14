"""Stage-2 Inventory Agent Orchestrator (Phase 2.4 — Action Planning & Preview).

Implements the agent lifecycle for multi-step questions and action proposals:
  context → retrieve allowed tools → send request + tool schemas to LLM
  → validate tool calls against policy → execute read tools
  → execute propose tools (creates persisted proposals, never writes inventory)
  → feed results back to LLM → repeat until text response or max turns
  → audit → return structured result.

The LLM explains and synthesizes backend results; it never invents inventory
values.  All tool results are labelled with their provenance type so the LLM
can present them correctly:

  FACT           — direct read from the ledger/services
  CALCULATION    — deterministic derivation from facts
  FORECAST       — predictive estimate (always cites confidence)
  RECOMMENDATION — suggested reorder/action from intelligence tools
  ALERT          — anomaly or under/over-stock warning
  SUMMARY        — aggregate report data
"""
from __future__ import annotations

import json
import logging
import time
import uuid
from typing import Any, Dict, List, Optional, Tuple

from app.ai.providers import get_ai_provider, AIResponse
from app.ai.core import is_ai_enabled, check_ai_rate_limit
from app.ai.exceptions import (
    AIDisabled, AIAccessDenied, AIProviderError, AIProviderTimeout,
    AIRateLimited, AIToolExecutionError,
)
from app.services import org_for, accessible_warehouses, audit
from app.models import Warehouse, AIUsageLog, AIAgentSession, AIModelVersion, AIActionProposal
from .context import AgentContext, build_context
from .registry import AgentToolRegistry, get_registry, AgentTool, READ, PROPOSE
from .policy import PolicyChecker, PolicyViolation

logger = logging.getLogger(__name__)


class AgentError(Exception):
    """Base exception for agent errors."""


# Tool name → result-provenance label.
RESULT_TYPE_MAP: Dict[str, str] = {
    # READ tools → FACT or intelligence labels
    "search_items": "FACT",
    "get_item": "FACT",
    "get_warehouses": "FACT",
    "get_locations": "FACT",
    "get_current_stock": "FACT",
    "get_available_stock": "FACT",
    "get_stock_by_warehouse": "FACT",
    "get_stock_by_location": "FACT",
    "get_item_movements": "FACT",
    "search_requisitions": "FACT",
    "search_transfers": "FACT",
    "search_audits": "FACT",
    "get_forecast": "FORECAST",
    "get_stockout_predictions": "FORECAST",
    "get_reorder_recommendations": "RECOMMENDATION",
    "get_anomalies": "ALERT",
    "get_cycle_count_priority": "SUMMARY",
    "get_audit_insights": "SUMMARY",
    "get_reports": "SUMMARY",
    # PROPOSE tools → PROPOSAL
    "prepare_requisition": "PROPOSAL",
    "prepare_reservation": "PROPOSAL",
    "prepare_stock_issue": "PROPOSAL",
    "prepare_stock_return": "PROPOSAL",
    "prepare_transfer": "PROPOSAL",
    "prepare_transfer_receipt": "PROPOSAL",
    "prepare_stock_adjustment": "PROPOSAL",
    "prepare_audit": "PROPOSAL",
    "prepare_audit_adjustment": "PROPOSAL",
    "prepare_damage": "PROPOSAL",
}

PROPOSAL_ACTION_TYPE_MAP: Dict[str, str] = {
    "prepare_requisition": "REQUISITION",
    "prepare_reservation": "RESERVATION",
    "prepare_stock_issue": "ISSUE",
    "prepare_stock_return": "RETURN",
    "prepare_transfer": "TRANSFER",
    "prepare_transfer_receipt": "TRANSFER_RECEIVE",
    "prepare_stock_adjustment": "ADJUSTMENT",
    "prepare_audit": "AUDIT",
    "prepare_audit_adjustment": "AUDIT_ADJUSTMENT",
    "prepare_damage": "DAMAGE",
}


def _truncate(obj: Any, max_chars: int = 8192) -> Any:
    """Recursively truncate strings/lists in *obj* to keep total size bounded."""
    if isinstance(obj, str):
        if len(obj) > max_chars:
            return obj[:max_chars] + "...[truncated]"
        return obj
    if isinstance(obj, dict):
        return {k: _truncate(v, max_chars) for k, v in obj.items()}
    if isinstance(obj, list):
        result = []
        for item in obj:
            result.append(_truncate(item, max_chars))
        if len(result) > 200:
            result = result[:200] + ["...[truncated]"]
        return result
    return obj


class AgentOrchestrator:
    """Runs a multi-turn agent conversation for an authenticated user.

    Parameters
    ----------
    user:
        Authenticated Django user.
    warehouse:
        Optional :class:`Warehouse` to scope the session to.
    location:
        Optional :class:`Location` to scope the session to.
    provider:
        Optional pre-configured ``AIProvider``. When ``None`` the global
        ``get_ai_provider()`` is used (mock by default).
    language:
        ISO-639-1 language code.
    """

    MAX_TOOL_CALLS_PER_TURN = 10
    MAX_TURN_SECONDS = 120
    MAX_CONVERSATION_TURNS = 10
    MAX_TOOL_OUTPUT_CHARS = 8192

    def __init__(self, user, warehouse=None, location=None,
                 provider=None, language="en"):
        if not is_ai_enabled(user):
            raise AIDisabled("AI is disabled for this organization.")
        self.user = user
        self.warehouse = warehouse
        self.location = location
        self.provider = provider or get_ai_provider()
        self.language = language
        self.context: AgentContext = build_context(user, warehouse, location, language)
        self.registry: AgentToolRegistry = get_registry()
        self.policy = PolicyChecker(self.registry)

    # -- orchestration ------------------------------------------------------

    def chat(self, message: str, session_id: Optional[str] = None,
             args: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Process a multi-turn agent conversation.

        Returns a dict with:
          - ``session_id``: the session UUID (created if not provided)
          - ``reply``: the final assistant text response
          - ``tool_calls``: list of all executed tool-call results
          - ``warnings``: non-fatal warnings (rate-limit, max-turns, etc.)
          - ``provider``: provider info for diagnostics
          - ``turns``: number of LLM turns consumed
          - ``elapsed_ms``: total elapsed time
        """
        args = args or {}
        start = time.monotonic()
        request_id = str(uuid.uuid4())

        check_ai_rate_limit(self.user, "agent_chat")

        session = self._get_or_create_session(session_id, request_id, message)
        session_id = session.session_id

        messages = self._build_messages(message, args)
        tools = self.policy.available_tools(self.context)
        tool_schemas = [t.to_llm_schema() for t in tools]

        all_tool_calls: List[Dict[str, Any]] = []
        warnings: List[str] = []
        turn_count = 0
        reply_text = ""
        response: Optional[AIResponse] = None

        while turn_count < self.MAX_CONVERSATION_TURNS:
            turn_count += 1
            turn_start = time.monotonic()

            try:
                response: AIResponse = self.provider.chat(
                    messages, tools=tool_schemas, temperature=0.0
                )
            except AIProviderTimeout:
                turn_count -= 1
                if all_tool_calls:
                    reply_text = (
                        "I received partial results from my investigation. "
                        "The AI service timed out before I could complete the analysis."
                    )
                else:
                    reply_text = "I apologize, but the AI service timed out. Please try again."
                warnings.append("provider_timeout")
                break
            except AIProviderError as exc:
                turn_count -= 1
                logger.error("Agent provider error: %s", exc)
                if all_tool_calls:
                    reply_text = "I received partial results but encountered an error with the AI service."
                else:
                    reply_text = "I apologize, there was an error contacting the AI service."
                warnings.append("provider_error")
                break

            tool_calls = response.tool_calls or []

            if not tool_calls:
                reply_text = response.text or self._default_reply(all_tool_calls)
                break

            if len(tool_calls) > self.MAX_TOOL_CALLS_PER_TURN:
                tool_calls = tool_calls[:self.MAX_TOOL_CALLS_PER_TURN]
                warnings.append("max_tool_calls_truncated")

            executed = self._process_tool_calls(tool_calls, session_id)
            all_tool_calls.extend(executed)

            tool_messages = self._build_tool_messages(tool_calls, executed)
            messages.extend(tool_messages)

            if time.monotonic() - turn_start > self.MAX_TURN_SECONDS:
                warnings.append("turn_timeout")
                reply_text = "This question required too many reasoning steps. Here's what I found:\n\n" + self._summarize_tool_results(all_tool_calls)
                break

        else:
            warnings.append("max_turns_exceeded")
            reply_text = (
                "I've reached my maximum number of reasoning steps. "
                "Here's what I found:\n\n" + self._summarize_tool_results(all_tool_calls)
            )

        executed_tool_names = [tc["request"]["name"] for tc in all_tool_calls]
        all_ok = not all_tool_calls or all(tc.get("ok") for tc in all_tool_calls)
        self._log_usage(
            request_id,
            "OK" if all_ok else "ERROR",
            executed_tool_names,
            response if turn_count > 0 else None,
            latency_ms=int((time.monotonic() - start) * 1000),
        )

        session.add_turn(role="user", content=message)
        session.add_turn(
            role="assistant", content=reply_text,
            tool_calls=[tc["request"] for tc in all_tool_calls],
        )
        session.save()

        audit(
            self.user, "AGENT_TURN", "AIUsageLog", None, request=None,
            after={
                "session_id": session_id,
                "request_id": request_id,
                "tools": executed_tool_names,
                "turns": turn_count,
                "warnings": warnings,
            },
        )

        return {
            "session_id": session_id,
            "reply": reply_text,
            "tool_calls": all_tool_calls,
            "warnings": warnings,
            "provider": self._provider_info(),
            "turns": turn_count,
            "elapsed_ms": int((time.monotonic() - start) * 1000),
        }

    # -- tool call processing ------------------------------------------------

    def _process_tool_calls(self, tool_calls: List[Dict[str, Any]], session_id: str) -> List[Dict[str, Any]]:
        """Validate and execute a batch of tool calls; return result entries."""
        results: List[Dict[str, Any]] = []
        for call in tool_calls:
            tool_name = call.get("name", "")
            call_id = call.get("id", "")
            tool_args = call.get("arguments", {})

            # Handle string arguments (OpenAI returns JSON strings)
            if isinstance(tool_args, str):
                try:
                    tool_args = json.loads(tool_args) if tool_args else {}
                except json.JSONDecodeError:
                    tool_args = {}
            if not isinstance(tool_args, dict):
                tool_args = {}

            entry = {"request": {"id": call_id, "name": tool_name, "arguments": tool_args}}

            try:
                tool = self.policy.validate(self.context, tool_name, tool_args or {})
                # Defense-in-depth: strip unexpected args before execution
                tool_args = self._sanitize_args(tool, tool_args)
                raw_result = self.registry.execute(tool_name, tool_args, self.context)
                formatted = self._format_tool_result(tool_name, raw_result)
                entry["result"] = formatted
                entry["ok"] = raw_result.get("ok", False)
                if tool.operation_type == PROPOSE and raw_result.get("ok"):
                    persisted_id = self._persist_proposal(tool_name, raw_result, session_id)
                    if persisted_id:
                        entry["proposal_id"] = persisted_id
                    else:
                        entry["warnings"] = ["proposal_not_persisted"]
            except PolicyViolation as exc:
                entry["result"] = {"error": str(exc), "ok": False, "result_type": "ERROR"}
                entry["ok"] = False
            except Exception as exc:
                entry["result"] = {"error": f"Tool error: {exc}", "ok": False, "result_type": "ERROR"}
                entry["ok"] = False

            results.append(entry)
        return results

    def _sanitize_args(self, tool: Any, args: Dict[str, Any]) -> Dict[str, Any]:
        """Strip unexpected argument keys not declared in the tool's input_schema.

        Defense-in-depth against prompt injection where the LLM injects extra
        parameters that the handler does not use.
        """
        schema_props = tool.input_schema.get("properties", {})
        known_keys = set(schema_props.keys()) if schema_props else set()
        if not known_keys:
            return args
        return {k: v for k, v in args.items() if k in known_keys}

    def _format_tool_result(self, tool_name: str, raw_result: Dict[str, Any]) -> Dict[str, Any]:
        """Add result_type label and truncate output to limit LLM input size."""
        result_type = RESULT_TYPE_MAP.get(tool_name, "FACT")
        if not raw_result.get("ok"):
            result_type = "ERROR"

        formatted = dict(raw_result)
        formatted["result_type"] = result_type

        result_data = formatted.get("result", {})
        if isinstance(result_data, dict):
            formatted["result"] = _truncate(result_data, self.MAX_TOOL_OUTPUT_CHARS)
        elif isinstance(result_data, (list, str)):
            formatted["result"] = _truncate(result_data, self.MAX_TOOL_OUTPUT_CHARS)

        if "error" in formatted:
            if len(str(formatted["error"])) > 1000:
                formatted["error"] = str(formatted["error"])[:1000] + "...[truncated]"

        return formatted

    def _persist_proposal(self, tool_name: str, raw_result: Dict[str, Any], session_id: str) -> Optional[str]:
        """Persist a successful PROPOSE tool result as an AIActionProposal record.

        Returns the proposal_id string on success, None on failure (failure is
        logged but does not prevent the agent from continuing).
        """
        try:
            result_data = raw_result.get("result", {})
            action_type = PROPOSAL_ACTION_TYPE_MAP.get(tool_name, tool_name.upper())
            endpoint = result_data.get("endpoint", "")
            warehouse_id = result_data.get("warehouse_id") or result_data.get("destination_warehouse_id")

            warehouse_obj = None
            if warehouse_id:
                from app.models import Warehouse
                try:
                    warehouse_obj = Warehouse.objects.filter(
                        id=warehouse_id, organization_id=self.context.organization_id
                    ).first()
                except Exception:
                    warehouse_obj = None

            session_obj = None
            if session_id:
                from app.models import AIAgentSession
                try:
                    session_obj = AIAgentSession.objects.filter(
                        session_id=session_id, user=self.user
                    ).first()
                except Exception:
                    session_obj = None

            warnings_data = result_data.get("warnings", [])
            if not isinstance(warnings_data, list):
                warnings_data = [str(warnings_data)]

            blocking_errors = []
            blocked = result_data.get("blocked", False)
            if blocked:
                blocking_errors.append("Tool returned blocked=True")

            proposal_record = AIActionProposal.objects.create(
                organization_id=self.context.organization_id,
                user=self.user,
                warehouse=warehouse_obj,
                session=session_obj,
                action_type=action_type,
                tool_name=tool_name,
                endpoint=endpoint,
                proposal=result_data,
                expected_impact=result_data.get("expected_effect", {}),
                warnings=warnings_data,
                blocking_errors=blocking_errors,
                validation_status=(
                    AIActionProposal.VALIDATION_FAIL if blocked else AIActionProposal.VALIDATION_PASS
                ),
                status=AIActionProposal.STATUS_PENDING,
                confirmation_required=result_data.get("confirmation_required", True),
            )
            return str(proposal_record.proposal_id)
        except Exception as exc:
            logger.error("Failed to persist proposal for %s: %s", tool_name, exc)
            return None

    def _build_tool_messages(self, tool_calls: List[Dict[str, Any]],
                            results: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Build OpenAI-format tool result messages for the LLM conversation.

        In the OpenAI format the assistant's tool_calls message precedes the
        tool result messages, with each result carrying the matching
        ``tool_call_id``.
        """
        messages = []
        if not tool_calls:
            return messages

        # 1. Assistant message declaring the tool calls (model response)
        assistant_tool_calls = []
        for call in tool_calls:
            assistant_tool_calls.append({
                "id": call.get("id", ""),
                "type": "function",
                "function": {
                    "name": call.get("name", ""),
                    "arguments": json.dumps(call.get("arguments", {}))
                    if not isinstance(call.get("arguments"), str)
                    else call.get("arguments", ""),
                },
            })
        messages.append({
            "role": "assistant",
            "content": None,
            "tool_calls": assistant_tool_calls,
        })

        # 2. One tool result message per call
        for call, result_entry in zip(tool_calls, results):
            call_id = call.get("id", "")
            tool_name = call.get("name", "")
            formatted = result_entry.get("result", {})
            content = json.dumps(formatted, default=str)
            if len(content) > 16384:
                content = content[:16384] + "...[truncated]"
            messages.append({
                "role": "tool",
                "tool_call_id": call_id,
                "name": tool_name,
                "content": content,
            })
        return messages

    def _summarize_tool_results(self, tool_calls: List[Dict[str, Any]]) -> str:
        """Build a human-readable summary of tool results for error/truncation cases."""
        lines = []
        for tc in tool_calls:
            name = tc.get("request", {}).get("name", "unknown")
            ok = tc.get("ok", False)
            result = tc.get("result", {})
            rtype = result.get("result_type", "FACT")
            if ok:
                data = result.get("result", {})
                if isinstance(data, dict):
                    summary = {k: v for k, v in data.items() if not str(v).startswith("{")}
                    lines.append(f"[{rtype}] {name}: {json.dumps(summary, default=str)[:500]}")
                else:
                    lines.append(f"[{rtype}] {name}: {str(data)[:200]}")
            else:
                lines.append(f"[ERROR] {name}: {result.get('error', 'unknown error')[:200]}")
        return "\n".join(lines)

    # -- message construction ------------------------------------------------

    def _build_messages(self, message: str, args: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Build the initial LLM message array with system context + user request."""
        system_prompt = self._system_prompt()
        context_str = self._context_for_prompt()
        return [
            {"role": "system", "content": f"{system_prompt}\n\nContext: {context_str}"},
            {"role": "user", "content": message},
        ]

    def _system_prompt(self) -> str:
        return (
            "You are an inventory assistant that can answer questions and create "
            "action proposals for inventory changes. You NEVER execute inventory "
            "changes directly — PROPOSAL tools create structured, reviewable "
            "proposals that require human confirmation.\n\n"
            "Rules:\n"
            "1. Use READ tools to gather information needed to answer the user's question.\n"
            "2. Use PROPOSAL tools to create action proposals (requisition, transfer, issue, "
            "return, adjustment, audit, damage). Proposals are persisted and await confirmation.\n"
            "3. You may call multiple tools in parallel when there are no dependencies between them.\n"
            "4. After receiving tool results, you may call additional tools if needed to fully answer the question.\n"
            "5. Never fabricate inventory numbers — only report what the tools return.\n"
            "6. Label your answer sections clearly using [FACT], [CALCULATION], [FORECAST], "
            "[RECOMMENDATION], [ALERT], [SUMMARY], [PROPOSAL].\n"
            "7. If you lack sufficient data, state that clearly rather than guessing.\n"
            "8. If a tool returns an error, report it to the user.\n"
            "9. You may not call EXECUTE tools or any inventory-changing actions directly. "
            "Proposals are the only safe path for changes.\n"
            "10. If multiple items/warehouses match, report the ambiguity and ask the user to clarify.\n"
            "11. Always preserve the user's organization, warehouse, and location scope.\n"
            "12. When creating proposals, include the expected inventory impact and any warnings.\n"
            "13. Use intelligence tools (get_forecast, get_stockout_predictions, "
            "get_reorder_recommendations, get_anomalies, get_cycle_count_priority, "
            "get_audit_insights, get_reports) to surface Stage-1 AI insights. Distinguish "
            "recommendations from facts, forecasts from actuals, and anomalies from "
            "accusations. Report confidence only when the tool provides it; never invent "
            "confidence values.\n"
        )

    def _context_for_prompt(self) -> str:
        """Compact context summary for the system prompt."""
        parts = [
            f"organization: {self.context.organization_code}",
            f"user_id: {self.context.user_id}",
        ]
        if self.context.current_warehouse_id:
            parts.append(f"warehouse_id: {self.context.current_warehouse_id}")
        if self.context.current_location_id:
            parts.append(f"location_id: {self.context.current_location_id}")
        parts.append(f"language: {self.context.language}")
        return ", ".join(parts)

    # -- session management --------------------------------------------------

    def _get_or_create_session(self, session_id, request_id, message) -> "AIAgentSession":
        from app.models import AIAgentSession
        if session_id:
            try:
                return AIAgentSession.objects.get(session_id=session_id, user=self.user)
            except AIAgentSession.DoesNotExist:
                pass
        return AIAgentSession.objects.create(
            session_id=request_id,
            user=self.user,
            warehouse=self.warehouse,
            organization=org_for(self.user),
            model=self.provider.model,
            provider=self.provider.__class__.__name__,
            language=self.language,
        )

    # -- usage logging -------------------------------------------------------

    def _log_usage(self, request_id, status, tool_names, response=None, latency_ms=0):
        AIUsageLog.objects.create(
            organization=org_for(self.user),
            user=self.user if getattr(self.user, "is_authenticated", False) else None,
            warehouse=self.warehouse,
            feature="agent_chat",
            provider=self.provider.__class__.__name__,
            model=self.provider.model,
            tool_names=list(tool_names or []),
            status=status,
            error_category="",
            latency_ms=latency_ms,
            request_id=request_id,
        )

    def _provider_info(self) -> Dict[str, Any]:
        return {
            "provider": self.provider.__class__.__name__,
            "model": self.provider.model,
            "is_mock": getattr(self.provider, "is_mock", False),
        }

    def _default_reply(self, tool_calls: List[Dict[str, Any]]) -> str:
        if not tool_calls:
            return (
                "I can help with stock levels, item details, demand forecasts, "
                "requisition/transfer searches, and anomaly reports. What would "
                "you like to know about your inventory?"
            )
        errors = [tc["result"].get("error") for tc in tool_calls if not tc.get("ok")]
        if errors:
            return f"I encountered errors: {'; '.join(errors)}. Please adjust your request."
        return (
            "Here are the results from my investigation:\n\n"
            + self._summarize_tool_results(tool_calls)
        )
