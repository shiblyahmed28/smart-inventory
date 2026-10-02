# Stage-2 Inventory Operations AI Agent

Stage-2 adds an AI agent dedicated to operating the existing Smart Inventory application.

This is not the final reusable AI platform. That is Stage-3.

The agent uses:
- the existing Stage-1 AI provider abstraction
- the existing Django/DRF backend
- the existing inventory domain services
- existing RBAC and warehouse/location scope
- existing PostgreSQL data through controlled backend services
- existing Redis/Celery where useful

The agent has two major responsibilities:
1. understand natural-language inventory requests;
2. call authorized typed tools and, after confirmation where required, invoke existing business workflows.

## Non-goals
- direct SQL by the LLM
- autonomous unrestricted database writes
- replacing existing business rules
- building a separate local LLM platform
- extracting a multi-application agent framework
