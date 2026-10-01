# Master AI Instruction

Use this only as the persistent phase-execution instruction. Still execute one numbered implementation prompt at a time.

You are extending an EXISTING verified Smart Inventory Management System with a secure AI layer.
The core inventory system is the system of record and must not be rebuilt.
Read the root `AGENTS.md`, `DECISIONS.md`, `AI-AGENTS.md`, and current phase documents before editing.

For each phase:
- inspect first;
- reuse existing services/components/permissions/i18n/Celery/Redis/Docker patterns;
- implement backend + API + frontend + persistence/configuration + tests together;
- maintain CPU-first, Docker Compose compatible architecture;
- enforce organization/warehouse scope and normal business workflows;
- keep AI provider and model details behind adapters;
- prevent direct DB/SQL/shell/model writes;
- add robust error handling and provider outage isolation;
- verify with the matching verification prompt;
- fix defects in the same phase until PASS;
- do not start another phase early.
