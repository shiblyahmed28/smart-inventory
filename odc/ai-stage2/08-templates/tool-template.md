# Tool Template

```yaml
name: example_tool
description: Human-readable description
operation_type: READ
permission: inventory.example
scope:
  organization: required
  warehouse: required
  location: optional
confirmation_required: false
timeout_seconds: 10
idempotency: not_applicable
audit_event: ai.tool.example
```

Implementation must call an existing backend service and return a typed response.
