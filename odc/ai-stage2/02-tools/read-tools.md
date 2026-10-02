# Read Tool Rules

Read tools must:
- use existing services/querysets where possible;
- enforce user/org/warehouse scope;
- paginate or cap large outputs;
- return structured data;
- expose source identifiers where useful;
- avoid sensitive fields not needed by the request;
- produce deterministic results for the same data/time snapshot when practical.
