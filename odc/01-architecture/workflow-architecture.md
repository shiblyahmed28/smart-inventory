# Workflow Architecture

Workflows are configurable and reusable.

Core concepts:
- Workflow definition
- Ordered steps
- Eligibility by role/user within scope
- Approval mode: ANY_ONE, ALL_REQUIRED, MINIMUM_N_OF_M
- Self-approval configuration
- Approval instance
- Approval action history

Business transactions own their workflow state, but generic approval infrastructure records who approved what and when.
