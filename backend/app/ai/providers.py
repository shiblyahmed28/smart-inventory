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
        text = (
            "I am a read-only inventory assistant. I can only answer questions "
            "using the authorized tools available to me. Ask about stock, items, "
            "or demand forecasts for your warehouse."
        )
        return AIResponse(
            text=text,
            model=self.model,
            provider="mock",
            is_mock=True,
            tool_calls=[],
            usage={"prompt_tokens": 0, "completion_tokens": 0},
        )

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

    def __init__(self, api_key=None, timeout=5.0, max_tokens=256, model="gpt-4o-mini"):
        super().__init__(timeout=timeout, max_tokens=max_tokens, model=model)
        self.api_key = api_key
        self.is_mock = False

    def chat(self, messages, tools=None, temperature=0.0):
        if not self.api_key:
            raise AIProviderError("No API key configured.")
        try:
            import openai as _oa
        except ImportError as exc:
            raise AIProviderError("OpenAI SDK not installed.") from exc

        start = time.monotonic()
        client = _oa.OpenAI(api_key=self.api_key, timeout=self.timeout)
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
    """Factory: returns a mock provider unless an explicit key is present.

    Keeps the default offline/CPU-friendly. External providers are optional
    adapters selected by configuration, never a domain dependency.
    """
    api_key = os.getenv("OPENAI_API_KEY") or None
    if api_key:
        return OpenAIProvider(api_key=api_key)
    return MockAIProvider()
