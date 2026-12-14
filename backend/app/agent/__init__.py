"""Stage-2 Inventory AI Agent Foundation.

This package implements the agent orchestration layer described in
odc/ai-stage2. It builds on top of the Stage-1 AI provider abstraction
(app.ai.providers.get_ai_provider) and reuses the existing inventory
authorization helpers in app.services (org_for, accessible_warehouses,
has_permission, is_super_admin, audit).

Phase 2.1 scope (READ-ONLY):
  - AgentContext builder (user / org / warehouse / location / permissions)
  - Stage-2 typed tool contract and registry
  - Authorization / policy hooks
  - AgentOrchestrator lifecycle (context -> tools -> LLM -> validate -> execute -> audit)
  - Agent chat API endpoint
  - AIAgentSession persistence
  - AI audit metadata (reusing AIUsageLog)
  - Minimal internal dev UI
  - Tests
"""
