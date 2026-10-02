Implement Stage-2 Phase 2.3 — Read-Only Intelligent Agent.

The agent must be able to answer multi-step inventory questions by selecting authorized read-only tools.

Examples:
- "How much stock of item X is available in Warehouse A?"
- "Which items are below reorder level?"
- "What moved out of Warehouse B this week?"
- "Which items are predicted to stock out within 30 days?"
- "Compare stock between Warehouse A and Warehouse B."

Requirements:
- use structured tool calling;
- validate every tool call against the registry;
- enforce user/org/warehouse scope on the server;
- cap tool output sizes;
- distinguish facts from calculated/forecasted information;
- handle insufficient data honestly;
- never fabricate inventory values;
- maintain audit trail of tool calls;
- add conversation continuation support;
- add regression tests for multi-tool questions.

Do not enable write execution.
Do not start Phase 2.4.
