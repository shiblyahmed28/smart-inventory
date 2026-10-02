# Master Stage-2 Instruction

You are implementing Stage-2 of an existing Smart Inventory Management System.

The core system already exists and is the source of truth.

Read:
1. existing root AGENTS.md
2. existing root DECISIONS.md
3. AI-STAGE-2-AGENTS.md
4. AI-STAGE-2-EXECUTION-GUIDE.md
5. odc/ai-stage2/00-project/*
6. the current phase document
7. the current phase implementation prompt

Work only on the current phase.

Never:
- rebuild the core inventory application;
- create a second competing inventory service;
- let the LLM access PostgreSQL directly;
- allow arbitrary SQL;
- bypass RBAC or warehouse scope;
- silently execute material inventory actions;
- alter immutable history;
- start later phases before verification passes.

Use:
- existing services;
- existing permissions;
- existing transaction workflows;
- existing frontend patterns;
- existing Docker/Redis/Celery;
- existing Stage-1 AI provider abstraction.

After implementation:
- run relevant tests;
- run inventory regression tests;
- verify Docker startup/health as applicable;
- summarize changed files and evidence;
- stop.
