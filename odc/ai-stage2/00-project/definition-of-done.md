# Stage-2 Definition of Done

Stage-2 is DONE only when:
- all phases 2.1–2.9 pass;
- existing inventory tests still pass;
- RBAC and warehouse scope are enforced for every tool;
- direct database access by the model is impossible;
- write actions use existing domain workflows;
- confirmation is explicit and tamper-resistant;
- tool calls and actions are auditable;
- provider failures are handled gracefully;
- prompt-injection and tool-abuse tests pass;
- latency and resource behavior are documented;
- deployment and rollback instructions exist;
- the agent can perform useful inventory work end-to-end.
