# API Conventions

Base path: `/api/v1/`.

Use resource-oriented naming and consistent JSON errors:

```json
{
  "code": "VALIDATION_ERROR",
  "message": "One or more fields are invalid.",
  "details": {}
}
```

List endpoints are paginated.

Important write APIs should support an idempotency/reference mechanism.

Never return secrets, internal password hashes or unauthorized warehouse data.
