# Verification Prompts

These prompts are used after implementation. Each prompt tells an AI coding agent to audit the repository against the corresponding phase specification and **fix/develop anything missing** rather than merely reporting defects.

Recommended workflow:
1. Finish the phase.
2. Run that phase's verification prompt.
3. Let the agent fix the gaps.
4. Re-run the verification prompt.
5. Accept only when all criteria pass.
6. Run full regression tests.
7. Tag/commit the phase.

Do not move to the next phase while the current verification result is FAIL.
