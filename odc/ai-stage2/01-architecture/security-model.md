# Security Model

## Trust boundaries

User input is untrusted.
LLM output is untrusted.
Tool arguments are untrusted.
Tool results are trusted only after backend validation.

## Required controls
- authenticated user context
- organization isolation
- warehouse/location scope
- permission checks
- server-side object lookup
- typed parameter validation
- action-level confirmation
- CSRF/session/API security consistent with the existing app
- rate limiting
- audit logging
- secret redaction
- prompt-injection resistance
- no arbitrary SQL
