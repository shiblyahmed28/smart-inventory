# Model Strategy

Stage-1 and Stage-2 do not require one fixed vendor/model.

## Stage-1
Provider abstraction + external or configured LLM provider + deterministic ML tools.

## Stage-2
Reuse the same provider abstraction. The Inventory Agent orchestration is application code, not a model.

## Stage-3
The planned target is a local/open-source low-resource model such as Qwen3.5-2B behind a pluggable inference runtime.

The agent must therefore never depend on model-specific prompt hacks or proprietary APIs.
