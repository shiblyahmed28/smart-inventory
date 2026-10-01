# AI Action Safety

AI actions are proposals until explicitly confirmed.

## Safe flow
User intent → AI interpretation → authorization → typed action plan → validation → preview → confirmation → normal workflow → audit.

## Never allow
- arbitrary SQL
- direct ORM writes from the model
- shell/tool execution
- silent approval of material inventory changes
- bypass of business rules

## Idempotency
Every action request should have an idempotency/request ID so retries cannot duplicate business transactions.

## Human confirmation
Require confirmation for issue, receipt, transfer, adjustment, requisition submission, approval, supplier changes,
and other material state changes unless a documented low-risk automation policy has been approved.
