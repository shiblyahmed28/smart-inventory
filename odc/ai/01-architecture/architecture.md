# AI Architecture

```text
React AI UI
    |
Django AI API / service boundary
    |
AI Access Controller
    |
+-----------------------------+
| Typed safe tools             |
| - stock search               |
| - movement lookup            |
| - report query               |
| - forecast lookup            |
| - audit variance lookup      |
| - transfer/requisition state |
+-----------------------------+
    |
Existing domain services / report services
    |
PostgreSQL + Redis + Celery

Optional:
Django AI Provider Adapter -> external LLM provider
```

The LLM is an interpreter/planner for allowed capabilities, not the source of truth.

## Core components
- `AIProvider`: provider abstraction for chat/structured responses.
- `AIToolRegistry`: explicit allow-list of typed tools.
- `AIAccessController`: authentication, org, warehouse, permission and data-minimization checks.
- `AIOrchestrator`: turns approved user requests into tool calls and response composition.
- `AIForecastService`: CPU-friendly time-series logic.
- `AIAnomalyService`: anomaly scoring and evidence retrieval.
- `AIUsageLog`: operational telemetry.

Names are conceptual; reuse the repository's conventions and app layout rather than blindly creating a fixed package name.
