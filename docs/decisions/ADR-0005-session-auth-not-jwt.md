# ADR-0005 — Session auth rather than JWT

## Context

SIMS is a same-origin SPA (React) talking to a same-origin API (Django),
deployed behind Caddy in production and via a Vite dev-server proxy in
development (CLAUDE.md §2) — the frontend never needs to call a
third-party API directly, and there is no mobile app or external partner
integration in Phase 0–11's scope.

## Decision

Authentication is Django's session cookie + CSRF, not JWT. The frontend
fetches `/api/auth/csrf/` on boot to obtain a CSRF cookie/token pair before
issuing any unsafe request.

## Consequences

- Revocation is immediate and free: deleting a `Session` row (or logging a
  user out) ends that session everywhere, with no token blacklist to
  maintain and no waiting for a short-lived access token to expire.
- Sessions survive adding OTP/2FA in a later phase with no redesign — the
  session is just "who is this," independent of how they proved it.
- No token is ever stored in `localStorage` or `sessionStorage`, closing off
  an entire class of XSS-driven token-theft concerns that JWT-in-browser-
  storage designs have to mitigate separately.
- The tradeoff this accepts: the API is not usable directly by a third-party
  client or mobile app without adding a separate token-based auth path
  alongside session auth. Nothing in Phases 0–11 needs that; if it's ever
  needed, it is an additive change, not a replacement of this decision.
- CSRF becomes a real, load-bearing mechanism rather than an afterthought —
  every unsafe request must carry a valid CSRF token, and the dev-server
  proxy setup specifically requires `CSRF_TRUSTED_ORIGINS` to include the
  Vite origin (`http://localhost:8400`), because `changeOrigin: true`
  rewrites the `Host` header Django sees without changing the browser's real
  `Origin` header.

## Alternatives rejected

**JWT (access + refresh tokens).** Rejected for a same-origin app with no
external API consumers: it adds token storage, refresh-flow, and
blacklist-on-logout complexity that session auth gets for free from Django,
in exchange for statelessness this deployment does not need (one Django
+ Postgres install, not a fleet of independently-scaling API servers).

**JWT stored in an httpOnly cookie (to get JWT's format with session-like
storage safety).** Rejected as strictly more complex than plain session
auth for no practical gain here — it still requires the refresh/rotation
machinery JWT is chosen for in the first place, while giving up Django's
built-in session revocation.
