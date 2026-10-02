# Stage-2 Architecture

```text
React Inventory UI
        |
        v
Django/DRF AI Agent API
        |
        +--> Context Builder
        +--> Agent Orchestrator
        +--> Tool Registry
        +--> Policy/Scope Checker
        +--> Action/Confirmation Manager
        +--> Result Verifier
        +--> AI Audit Logger
        |
        +--> Stage-1 Provider Abstraction
        |
        +--> Existing Inventory Services
                 |
                 v
            PostgreSQL
```

The model never talks directly to PostgreSQL.

The agent may:
- read through approved tools;
- prepare actions;
- ask for confirmation;
- execute approved actions through existing services;
- explain deterministic results.

The agent may not:
- invent a second inventory implementation;
- bypass workflow validation;
- alter posted ledger history.
