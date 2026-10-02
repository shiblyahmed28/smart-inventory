Implement Stage-2 Phase 2.9 — Security, Evaluation and Production Hardening.

Perform full hardening of the Inventory AI Agent.

Cover:
- prompt injection
- malicious tool arguments
- unauthorized warehouse access
- organization data leakage
- tool enumeration/abuse
- action replay
- stale proposal execution
- confirmation tampering
- arbitrary SQL attempts
- oversized outputs
- rate limiting
- provider failure
- timeout handling
- logging/secret redaction
- concurrency/idempotency
- regression tests
- frontend security
- API security
- operational health checks
- metrics and observability
- Docker resource behavior

Add an evaluation suite with representative inventory tasks and expected tool behavior.

The model is untrusted.
Tool authorization is deterministic.
Existing inventory business rules remain authoritative.

Do not start Stage-3.
