Implement Stage-2 Phase 2.4 — Action Planning and Preview.

Allow the agent to understand requests that would change inventory, but DO NOT execute them.

Examples:
- "Create a requisition for 30 toner units."
- "Transfer 20 monitors from Warehouse A to Warehouse B."
- "Issue 5 laptops to IT."

Implement:
- structured action proposal;
- item and warehouse resolution;
- quantity validation;
- stock availability validation;
- policy validation;
- warnings and blocking errors;
- expected inventory impact;
- proposal id;
- review payload for frontend.

The proposal must reference the existing business workflow that would execute it.

No database writes from the agent.
No automatic execution.
Do not start Phase 2.5.
