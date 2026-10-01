# Service Layer

Services own business operations such as:
- create receipt
- issue stock
- reserve stock
- approve requisition
- dispatch transfer
- receive transfer
- post audit adjustment

Services should validate authorization preconditions, apply domain rules and use database transactions when state changes span multiple tables.
