# Database Constraints

Enforce at database/service level where feasible:
- unique username and email;
- unique warehouse code within organization;
- unique SKU within organization;
- unique OID within organization;
- unique identifier value + type within organization;
- unique role permission pairs;
- unique role warehouse scope pairs;
- non-negative inventory balance quantities;
- reserved <= on-hand;
- serialized inventory unit quantity = 1;
- positive UOM conversion factors;
- no self-parent inventory unit;
- no circular parent inventory-unit relationship;
- snapshot month unique per organization;
- posted transaction reference uniqueness/idempotency where applicable.
