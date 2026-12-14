"""AI provider abstraction. Providers are adapters, not domain dependencies.

The default provider is the deterministic :class:`MockAIProvider`, which requires
no network and is always used when no external key is configured. External
providers (e.g. OpenAI) are loaded lazily and never coupled to the inventory
domain. Provider secrets are read from ``SystemSetting`` only and never logged.
"""
import os
import time

from .exceptions import AIProviderTimeout, AIProviderError


class AIResponse:
    """Normalized provider response. Keeps token counts (usage metrics only)."""

    def __init__(self, text, model, provider, is_mock, tool_calls=None, usage=None):
        self.text = text
        self.model = model
        self.provider = provider
        self.is_mock = is_mock
        self.tool_calls = tool_calls or []
        self.usage = usage or {}

    def to_dict(self):
        return {
            "text": self.text,
            "model": self.model,
            "provider": self.provider,
            "is_mock": self.is_mock,
            "tool_calls": self.tool_calls,
            "usage": self.usage,
        }


class AIProvider:
    """Abstract provider interface.

    Implementations must not perform arbitrary SQL, shell access, or direct
    database writes. They only translate between the chat protocol and the
    underlying provider.
    """

    def __init__(self, timeout=5.0, max_tokens=256, model="mock-simple"):
        self.timeout = timeout
        self.max_tokens = max_tokens
        self.model = model

    def chat(self, messages, tools=None, temperature=0.0):
        raise NotImplementedError

    def health(self):
        return {"available": True, "provider": self.__class__.__name__, "model": self.model}


class MockAIProvider(AIProvider):
    """Deterministic, offline provider for development and tests.

    Never makes network calls. Returns a conservative response that defers to
    the typed tool results produced by the orchestrator, so real inventory
    facts are never hallucinated.
    """

    def __init__(self, timeout=5.0, max_tokens=256, model="mock-simple"):
        super().__init__(timeout=timeout, max_tokens=max_tokens, model=model)
        self.is_mock = True

    def chat(self, messages, tools=None, temperature=0.0):
        from app.ai.exceptions import AIProviderError
        tool_schemas = tools or []
        _tool_names = []
        for t in tool_schemas:
            fn = t.get("function", t)
            _tool_names.append(fn.get("name", ""))
        tool_names = [n for n in _tool_names if n]
        last_user_text = ""
        for m in reversed(messages):
            if isinstance(m, dict) and m.get("role") == "user" and m.get("content"):
                last_user_text = m["content"][-1].get("text", "") if isinstance(m["content"], list) else m["content"]
                break

        intent = self._classify(last_user_text)
        tool_call = None
        if intent and intent in tool_names and tools:
            tool_call = self._build_call(intent, last_user_text, tool_schemas)
            if tool_call is None:
                for fallback in self._fallback_intents(intent, tool_names):
                    tool_call = self._build_call(fallback, last_user_text, tool_schemas)
                    if tool_call is not None:
                        break

        if tool_call:
            return AIResponse(
                text="",
                model=self.model,
                provider="mock",
                is_mock=True,
                tool_calls=[tool_call],
                usage={"prompt_tokens": 10, "completion_tokens": 5},
            )
        return AIResponse(
            text="I can help you with inventory questions about stock levels, item details, "
                 "forecasts, reorder recommendations, anomalies, audit insights, reports, "
                 "item movements, and warehouses. What would you like to know?",
            model=self.model,
            provider="mock",
            is_mock=True,
            tool_calls=[],
            usage={"prompt_tokens": 10, "completion_tokens": 5},
        )

    def _classify(self, text: str) -> str:
        t = text.lower()
        if any(w in t for w in ["forecast", "demand", "future"]):
            return "get_forecast"
        if any(w in t for w in ["stockout", "short", "running out"]):
            return "get_stockout_predictions"
        if any(w in t for w in ["anomal", "discrepan", "unusual"]):
            return "get_anomalies"
        if any(w in t for w in ["reorder", "buy", "order", "purchase"]):
            return "get_reorder_recommendations"
        if any(w in t for w in ["cycle count", "count item", "audit item", "counting"]):
            return "get_cycle_count_priority"
        if any(w in t for w in ["audit", "last audit", "audit log"]):
            return "get_audit_insights"
        if any(w in t for w in ["report", "summary", "analytics"]):
            return "get_reports"
        if any(w in t for w in ["movement", "transaction", "history", "recent"]):
            return "get_item_movements"
        if any(w in t for w in ["items", "item", "sku"]):
            return "get_item"
        if any(w in t for w in ["stock", "quantity", "on hand", "balance", "level"]):
            return "get_current_stock"
        if any(w in t for w in ["warehouse", "location", "where"]):
            return "get_warehouses"
        return ""

    def _fallback_intents(self, intent: str, tool_names: list) -> list:
        candidates = {
            "get_current_stock": ["get_stock_by_location", "get_available_stock",
                                  "search_items", "get_items", "get_warehouses",
                                  "get_anomalies", "get_reports"],
            "get_item": ["search_items", "get_items", "get_warehouses"],
            "get_forecast": ["get_anomalies", "get_reports", "get_reorder_recommendations",
                             "get_stockout_predictions", "get_audit_insights",
                             "get_cycle_count_priority", "search_items"],
            "get_reorder_recommendations": ["get_anomalies", "get_reports", "get_forecast",
                                             "search_items", "get_warehouses"],
            "get_anomalies": ["get_reports", "get_forecast", "get_reorder_recommendations",
                              "search_items", "get_warehouses"],
            "get_reports": ["get_anomalies", "get_forecast", "get_reorder_recommendations",
                            "search_items", "get_warehouses"],
            "get_item_movements": ["search_items", "get_items", "get_warehouses"],
            "get_stockout_predictions": ["get_anomalies", "get_reports", "get_forecast",
                                         "search_items"],
            "get_audit_insights": ["get_reports", "get_anomalies", "search_items"],
            "get_cycle_count_priority": ["get_reports", "get_anomalies", "search_items"],
        }
        desired = candidates.get(intent, ["search_items", "get_warehouses", "get_anomalies", "get_reports"])
        return [c for c in desired if c in tool_names]

    def _build_call(self, intent: str, text: str, tool_schemas: list) -> dict:
        schema = next((t for t in tool_schemas if t.get("function", t).get("name") == intent), {})
        fn_def = schema.get("function", schema)
        params = fn_def.get("parameters", schema.get("input_schema", {}))
        props = params.get("properties", {}) if isinstance(params, dict) else {}
        required = params.get("required", []) if isinstance(params, dict) else []
        _contextual = {"warehouse_id", "warehouse", "location_id", "location"}
        arguments = {}
        import re
        for prop_name, prop_info in props.items():
            if prop_name == "item_id":
                m = re.search(r'[A-Z0-9]{3,}', text)
                arguments[prop_name] = m.group(0) if m else ""
            elif prop_name == "sku":
                m = re.search(r'SKU\s*:\s*(\S+)', text, re.IGNORECASE) or re.search(r'[A-Z0-9]{3,}', text)
                arguments[prop_name] = m.group(0) if m else ""
            elif prop_name == "warehouse_id" or prop_name == "warehouse":
                pass
            elif prop_name == "days":
                arguments[prop_name] = 30
            elif prop_name in ("page", "limit"):
                arguments[prop_name] = 1 if prop_name == "page" else 20
            elif prop_name == "start_date":
                arguments[prop_name] = ""
            elif prop_name == "end_date":
                arguments[prop_name] = ""
        for req in required:
            if req in _contextual:
                continue
            if arguments.get(req) == "":
                return None
        return {"name": intent, "arguments": arguments, "id": f"call_{intent}"}

    def health(self):
        return {
            "available": True,
            "provider": "mock",
            "model": self.model,
            "offline": True,
            "requires_api_key": False,
        }


class OpenAIProvider(AIProvider):
    """Adapter over an OpenAI-compatible chat completions API.

    The API key is obtained from the protected ``ai.provider_api_key`` system
    setting (decrypted at call time) and never written to logs or responses.
    Used only when ``OPENAI_API_KEY`` is configured; otherwise the orchestrator
    falls back to the mock provider.
    """

    def __init__(self, api_key=None, timeout=5.0, max_tokens=256, model="gpt-4o-mini",
                 base_url=None):
        super().__init__(timeout=timeout, max_tokens=max_tokens, model=model)
        self.api_key = api_key
        self.base_url = base_url or os.getenv("OPENAI_API_BASE")
        self.is_mock = False

    def chat(self, messages, tools=None, temperature=0.0):
        if not self.api_key:
            raise AIProviderError("No API key configured.")
        try:
            import openai as _oa
        except ImportError as exc:
            raise AIProviderError("OpenAI SDK not installed.") from exc

        start = time.monotonic()
        cli_kwargs = {"api_key": self.api_key, "timeout": self.timeout}
        if self.base_url:
            cli_kwargs["base_url"] = self.base_url
        client = _oa.OpenAI(**cli_kwargs)
        kwargs = {
            "model": self.model,
            "messages": messages,
            "max_tokens": self.max_tokens,
            "temperature": temperature,
        }
        if tools:
            openai_tools = [
                {"type": "function", "function": {"name": t["name"],
                 "description": t.get("description", ""),
                 "parameters": t.get("parameters", {})}}
                for t in tools
            ]
            kwargs["tools"] = [{"type": "function", "function": f["function"]} for f in openai_tools]
        try:
            resp = client.chat.completions.create(**kwargs)
        except _oa.APITimeoutError as exc:
            raise AIProviderTimeout(str(exc)) from exc
        except Exception as exc:
            cls = exc.__class__.__name__
            if "timeout" in str(exc).lower() or cls == "Timeout":
                raise AIProviderTimeout(str(exc)) from exc
            raise AIProviderError(str(exc)) from exc
        elapsed_ms = int((time.monotonic() - start) * 1000)
        choice = resp.choices[0]
        message = choice.message
        tool_calls = []
        if getattr(message, "tool_calls", None):
            for tc in message.tool_calls:
                tool_calls.append({
                    "name": tc.function.name,
                    "arguments": tc.function.arguments,
                    "id": tc.id,
                })
        return AIResponse(
            text=getattr(message, "content", "") or "",
            model=getattr(resp, "model", self.model),
            provider="openai",
            is_mock=False,
            tool_calls=tool_calls,
            usage={"prompt_tokens": getattr(resp.usage, "prompt_tokens", 0) if resp.usage else 0,
                   "completion_tokens": getattr(resp.usage, "completion_tokens", 0) if resp.usage else 0},
        )

    def health(self):
        return {
            "available": bool(self.api_key),
            "provider": "openai",
            "model": self.model,
            "offline": False,
            "requires_api_key": True,
        }


def get_ai_provider():
    """Factory: returns a provider based on environment configuration.

    Priority:
    1. If OPENAI_API_KEY is set, return OpenAIProvider (supports any OpenAI-compatible
       endpoint via OPENAI_API_BASE, e.g. DeepSeek at https://api.deepseek.com/v1)
    2. Otherwise, return MockAIProvider (offline, deterministic)

    This keeps the default offline/CPU-friendly. External providers are optional
    adapters selected by configuration, never a domain dependency.
    """
    api_key = os.getenv("OPENAI_API_KEY") or None
    if api_key:
        model = os.getenv("OPENAI_API_MODEL", "gpt-4o-mini")
        base_url = os.getenv("OPENAI_API_BASE")
        return OpenAIProvider(api_key=api_key, model=model, base_url=base_url)
    return MockAIProvider()
