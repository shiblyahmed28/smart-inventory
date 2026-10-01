"""
Security headers middleware.

Adds Content-Security-Policy, HSTS, and other security headers to every response.
Uses a restrictive default policy that allows:
- Same-origin for all resource types
- Inline styles only from same-origin (for admin theme)
- No inline scripts (CSP nonce-based if needed in future)
- No external resources by default
"""
from django.conf import settings


class SecurityHeadersMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response
        self.csp_enabled = getattr(settings, "CSP_ENABLED", True)
        self.csp_policy = getattr(
            settings,
            "CSP_POLICY",
            "default-src 'self'; "
            "script-src 'self'; "
            "style-src 'self' 'unsafe-inline'; "
            "img-src 'self' data:; "
            "font-src 'self'; "
            "connect-src 'self'; "
            "frame-ancestors 'none'; "
            "base-uri 'self'; "
            "form-action 'self'",
        )
        self.hsts_seconds = getattr(settings, "SECURE_HSTS_SECONDS", 0)

    def __call__(self, request):
        response = self.get_response(request)

        if self.csp_enabled:
            if not response.get("Content-Security-Policy"):
                response["Content-Security-Policy"] = self.csp_policy
            if not response.get("X-Frame-Options"):
                response["X-Frame-Options"] = "DENY"
            if not response.get("X-Content-Type-Options"):
                response["X-Content-Type-Options"] = "nosniff"
            if not response.get("Referrer-Policy"):
                response["Referrer-Policy"] = "strict-origin-when-cross-origin"
            if self.hsts_seconds and not response.get("Strict-Transport-Security"):
                response["Strict-Transport-Security"] = (
                    f"max-age={self.hsts_seconds}; includeSubDomains; preload"
                )

        return response
