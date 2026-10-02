# Stage-2 Execution Guide

## Goal
Build an Inventory Operations AI Agent on top of the completed Stage-1 AI layer.

## Current model strategy
Stage-2 does not hard-code a particular model. It reuses the Stage-1 provider abstraction.
The model can therefore be changed through configuration without changing inventory business logic.

For current testing, use whichever Stage-1 provider is already working.
For Stage-3, the target will be a low-resource local/open-source model such as Qwen3.5-2B served locally.

## Phase order
1. 2.1 Agent Foundation
2. 2.2 Complete Tool Registry
3. 2.3 Read-Only Intelligent Agent
4. 2.4 Action Planning and Preview
5. 2.5 Confirmation and Workflow Execution
6. 2.6 Agent UI Integration
7. 2.7 Intelligence Integration
8. 2.8 Proactive Background Agent
9. 2.9 Security, Evaluation and Production Hardening

## Rule
Never ask the coding agent to implement multiple phases at once.

For every phase:
IMPLEMENT → VERIFY/FIX → ACCEPT → NEXT PHASE

## First command
Give the coding agent the prompt contained in:
`odc/ai-stage2/05-prompts/02-1-implement.md`

## First verification
After implementation, give:
`odc/ai-stage2/06-verification/02-1-verify.md`

## If a phase fails
Do not continue.
Tell the agent to fix all discovered issues, rerun the tests, and repeat verification.

## Completion definition
Stage-2 is complete when all 2.1–2.9 phases pass their verification criteria and the existing inventory regression suite remains green.
