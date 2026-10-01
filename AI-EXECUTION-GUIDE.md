# Smart Inventory AI — Complete Execution Guide

This is the operating guide for adding AI to the existing, already-built Smart Inventory system.
You are NOT rebuilding the inventory application.

## 1. Install the AI documentation
Use the new AI add-on archive. Merge its top-level AI files into the existing project root and merge `odc/ai/`
into the existing `odc/` directory. Do not replace the existing root `AGENTS.md`, `DECISIONS.md`, or core `odc/` docs.

Final relevant shape:

```text
smart-inventory/
├── AGENTS.md                         # EXISTING — keep
├── DECISIONS.md                      # EXISTING — keep
├── AI-AGENTS.md                      # ADD
├── AI-EXECUTION-GUIDE.md             # ADD
├── AI-FILE-LIST.txt                  # ADD
└── odc/
    ├── ...existing core docs...
    └── ai/
        ├── 00-project/
        ├── 01-architecture/
        ├── 02-data-ml/
        ├── 03-security/
        ├── 04-phases/
        ├── 05-prompts/
        ├── 06-verification/
        ├── 07-demo/
        └── 08-advanced/
```

## 2. One-time command to the AI coding agent
Send this as the first message after copying the files:

```text
Read the existing root AGENTS.md and DECISIONS.md first.
Then read AI-AGENTS.md and AI-EXECUTION-GUIDE.md.
This is an existing Smart Inventory system. The core inventory has already been built and is currently being verified.
Do NOT rebuild or replace the core inventory system.
Do NOT start implementing later AI phases.
First inspect the existing Docker Compose stack, Django/DRF backend, React/TypeScript frontend, PostgreSQL schema,
Celery/Redis, authentication/RBAC, warehouse scope, inventory transaction services, audit services, reporting,
i18n, settings and automated tests.
Then execute ONLY odc/ai/05-prompts/00-ai-0-implement.md.
Do not execute any other AI implementation prompt.
```

## 3. Phase sequence

| Phase | Capability | Implementation | Verification |
|---|---|---|---|
| AI-0 | Discovery/baseline | `05-prompts/00-ai-0-implement.md` | `06-verification/00-ai-0-verify.md` |
| AI-1 | AI foundation/provider/tool boundary | `05-prompts/01-ai-1-implement.md` | `06-verification/01-ai-1-verify.md` |
| AI-2 | Inventory Copilot | `05-prompts/02-ai-2-implement.md` | `06-verification/02-ai-2-verify.md` |
| AI-3 | NL search/reports | `05-prompts/03-ai-3-implement.md` | `06-verification/03-ai-3-verify.md` |
| AI-4 | Forecasting/stockout prediction | `05-prompts/04-ai-4-implement.md` | `06-verification/04-ai-4-verify.md` |
| AI-5 | Reorder + slow-moving recommendations | `05-prompts/05-ai-5-implement.md` | `06-verification/05-ai-5-verify.md` |
| AI-6 | Anomaly + audit intelligence | `05-prompts/06-ai-6-implement.md` | `06-verification/06-ai-6-verify.md` |
| AI-7 | AI hardening | `05-prompts/07-ai-7-implement.md` | `06-verification/07-ai-7-verify.md` |
| AI-8 | Document AI/OCR | `05-prompts/08-ai-8-implement.md` | `06-verification/08-ai-8-verify.md` |
| AI-9 | Supplier intelligence | `05-prompts/09-ai-9-implement.md` | `06-verification/09-ai-9-verify.md` |
| AI-10 | Inventory optimization/redistribution | `05-prompts/10-ai-10-implement.md` | `06-verification/10-ai-10-verify.md` |
| AI-11 | What-if simulation | `05-prompts/11-ai-11-implement.md` | `06-verification/11-ai-11-verify.md` |
| AI-12 | Permission-aware RAG knowledge base | `05-prompts/12-ai-12-implement.md` | `06-verification/12-ai-12-verify.md` |
| AI-13 | RFID/BLE intelligence | `05-prompts/13-ai-13-implement.md` | `06-verification/13-ai-13-verify.md` |
| AI-14 | Computer vision assistance | `05-prompts/14-ai-14-implement.md` | `06-verification/14-ai-14-verify.md` |
| AI-15 | Voice assistant | `05-prompts/15-ai-15-implement.md` | `06-verification/15-ai-15-verify.md` |
| AI-16 | Agentic inventory operations | `05-prompts/16-ai-16-implement.md` | `06-verification/16-ai-16-verify.md` |
| AI-17 | AI evaluation/governance | `05-prompts/17-ai-17-implement.md` | `06-verification/17-ai-17-verify.md` |
| AI-18 | Reusable AI platform extraction | `05-prompts/18-ai-18-implement.md` | `06-verification/18-ai-18-verify.md` |

## 4. Mandatory execution pattern
For EVERY phase:

```text
IMPLEMENT current phase
        ↓
VERIFY current phase
        ↓
PASS? ── NO → FIX current phase → VERIFY again
  │
 YES
  ↓
NEXT PHASE
```

The verification prompt is an active fix prompt. If it finds a defect, it must implement the fix in the current phase,
retest, and repeat until the acceptance criteria pass.

## 5. Exact command after a phase passes

```text
The previous AI phase verification has passed.
Now read ONLY the next phase document and its matching implementation prompt.
Execute ONLY that phase.
Preserve all previously accepted functionality.
Run regression tests for earlier accepted AI and inventory functionality.
Do not start any later phase.
```

## 6. Exact command when verification fails

```text
The current AI phase verification found missing requirements, defects, or regressions.
Fix/develop every issue found in the CURRENT PHASE ONLY.
Do not move to the next phase.
Re-run relevant automated tests, UI/workflow tests, security tests, and regression tests.
Repeat the current verification until all current acceptance criteria pass.
```

## 7. Recommended release gates
- After AI-2: first Copilot demo.
- After AI-6: first substantive AI release.
- After AI-8: document-assisted inventory release.
- After AI-13: IoT-aware inventory release.
- After AI-16: controlled agentic operations demo.
- After AI-17: governance/security acceptance.
- AI-18 is optional reuse/extraction and should not be allowed to destabilize the application.

## 8. Deployment
Development: existing desktop, Docker Compose, CPU-first.
Production-like VM: deploy after the relevant hardening gates. External LLM APIs are optional; mock/offline mode must remain for testing.
No GPU, Kubernetes, Kafka or mandatory AI microservices are required.
