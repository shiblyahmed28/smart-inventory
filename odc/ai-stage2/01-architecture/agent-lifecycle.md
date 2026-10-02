# Agent Lifecycle

1. Authenticate request.
2. Build user/org/warehouse/location context.
3. Retrieve allowed tool definitions for the context.
4. Send user request + constrained tool schema to the configured LLM.
5. Validate each requested tool call against the registry.
6. Apply deterministic authorization and scope checks.
7. Execute read tools or create action proposals.
8. For confirmed actions, execute the existing domain workflow.
9. Verify the business result.
10. Return structured output.
11. Record safe audit/usage metadata.
