"""AI layer exceptions. AI failures never break ordinary inventory operations."""


class AIError(Exception):
    """Base AI error."""


class AIDisabled(AIError):
    """AI feature is disabled (feature flag off)."""


class AIAccessDenied(AIError):
    """Authorization or scope failure."""


class UnknownToolError(AIError):
    """Requested tool is not on the allow-list."""


class AIToolExecutionError(AIError):
    """A typed tool raised during execution."""


class AIProviderError(AIError):
    """Provider returned an error response."""


class AIProviderTimeout(AIError):
    """Provider call exceeded the configured timeout."""


class AIRateLimited(AIError):
    """AI request frequency exceeded the configured rate limit."""
