# Migration Strategy

Use Django migrations only.

Never edit an already-applied migration in shared/deployed history.

For breaking changes:
1. additive migration;
2. data backfill;
3. code switch;
4. constraint hardening;
5. later cleanup migration.

Before closing a phase, test migrations on a clean PostgreSQL database and the current development database.
