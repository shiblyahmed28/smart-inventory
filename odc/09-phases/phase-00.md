# Phase 0 — Engineering Foundation

## Objective
Create the runnable technical foundation without implementing inventory business features.

## In scope
- repository structure
- Docker Compose
- React + TypeScript shell
- Django + DRF shell
- PostgreSQL
- Redis
- Celery
- environment configuration
- health checks
- API v1 conventions
- logging/error handling
- test framework
- base documentation

## Out of scope
- Unlisted future-phase features.
- Unnecessary framework rewrites or unrelated refactors.

## Acceptance criteria
- docker compose up starts required services
- frontend loads
- backend health endpoint works
- database migrations run
- Celery worker/beat path starts or is explicitly configured as later-enabled
- API test scaffold passes
- frontend test scaffold passes
- no inventory business entities implemented

## Required engineering behavior
- Preserve earlier accepted behavior.
- Add regression tests for changes affecting earlier phases.
- Update documentation and phase status.
- Do not claim completion until all acceptance criteria are verified.