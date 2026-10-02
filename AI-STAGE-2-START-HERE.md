# Start Here — Stage-2 Inventory AI Agent

Your Smart Inventory core is already built and being verified.
Stage-1 AI is considered the baseline.

### Step 1 — Copy the package
Merge this package into the existing repository as described in `AI-STAGE-2-COPY-INSTRUCTIONS.md`.

### Step 2 — Read the controls
The coding agent must read:
- root `AGENTS.md`
- root `DECISIONS.md`
- `AI-STAGE-2-AGENTS.md`
- `AI-STAGE-2-EXECUTION-GUIDE.md`
- `odc/ai-stage2/00-project/README.md`
- `odc/ai-stage2/00-project/roadmap.md`

### Step 3 — Start Phase 2.1
Give the agent this instruction:

Read the existing root `AGENTS.md` and `DECISIONS.md`.
Then read `AI-STAGE-2-AGENTS.md`, `AI-STAGE-2-EXECUTION-GUIDE.md`, and all Stage-2 architecture documents required by the Phase-2.1 prompt.

The core Smart Inventory application is already built. Do not rebuild it.
Implement ONLY Stage-2 Phase 2.1 using:
`odc/ai-stage2/05-prompts/02-1-implement.md`

Run the relevant tests and report what was implemented.
Do not start Phase 2.2.

### Step 4 — Verify Phase 2.1
Give the agent:

Read:
`odc/ai-stage2/06-verification/02-1-verify.md`

Actively verify the current phase. For every issue:
REPRODUCE → DIAGNOSE → FIX/DEVELOP → RETEST.
Do not merely report defects.
Do not start Phase 2.2 until Phase 2.1 passes.

Repeat the same pattern through Phase 2.9.
