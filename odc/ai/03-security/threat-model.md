# AI Threat Model

| Threat | Example | Mitigation |
|---|---|---|
| Data leakage | User sees stock from another warehouse | Server-side scope checks on every tool |
| Prompt injection | Inventory text attempts to override instructions | Treat retrieved text as untrusted; fixed system rules; tool allow-list |
| Tool abuse | Model requests destructive function | Read-only tools by default; write actions use normal workflows and explicit confirmation |
| Hallucination | Model invents stock quantity | Require tool-backed facts; label generated summaries |
| Secret leakage | API key appears in prompt/log | Secret redaction and configuration isolation |
| Provider outage | LLM unavailable | Deterministic fallback / clear error; core inventory remains operational |
| Cost abuse | Repeated large requests | Rate/size limits and bounded tool results |
| Model drift | Forecast quality degrades | Versioning, backtesting and monitoring |
| False accusation | Anomaly interpreted as fraud | Neutral wording and evidence-based review workflow |
