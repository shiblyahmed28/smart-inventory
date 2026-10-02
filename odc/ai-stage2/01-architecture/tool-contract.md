# Tool Contract

Each tool must declare:

- `name`
- `description`
- `input_schema`
- `output_schema`
- `permission`
- `scope`
- `operation_type`: READ / PROPOSE / EXECUTE
- `confirmation_required`
- `idempotency_policy`
- `audit_event`
- `timeout`

Tool inputs are validated before execution.
Tool outputs are filtered to the caller's authorization scope.
