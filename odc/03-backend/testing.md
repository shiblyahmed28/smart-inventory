# Backend Testing

Minimum expectations:
- unit tests for service rules;
- API tests for validation and serialization;
- RBAC and scope tests;
- transaction rollback tests;
- concurrency tests for reservation/issue where implemented;
- regression tests for accepted phase behavior.

Prefer realistic factories/fixtures over brittle hand-built database state.
