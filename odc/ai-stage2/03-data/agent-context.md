# Agent Context

Minimum context:
- authenticated user id
- organization id
- role/permission summary
- authorized warehouses
- authorized locations where relevant
- preferred language
- current page/context when available
- current timestamp
- relevant object id from current UI page when safely available

Do not place unnecessary secrets, passwords, access tokens or complete sensitive records into model context.
