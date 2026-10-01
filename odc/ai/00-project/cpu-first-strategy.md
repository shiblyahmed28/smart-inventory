# CPU-First AI Strategy

## Runtime assumptions
The target hardware has no dedicated GPU. AI therefore uses lightweight CPU-friendly methods.

## LLM strategy
Use an external provider through a small adapter interface, with a mock provider for tests. Keep prompts compact by passing only the authorized records needed for the task.

## ML strategy
Start with deterministic baselines:
- moving average;
- weighted moving average;
- exponential smoothing;
- seasonal naive where enough history exists.

Use scikit-learn models only where backtesting demonstrates a useful improvement.

## Job strategy
Use Celery/Redis for forecast generation, anomaly jobs, scheduled summaries, and expensive report preparation. Cache safe repeated queries. Keep synchronous UI interactions within practical timeout limits.

## No-GPU rule
Do not introduce a GPU dependency, local large language model, vector database, or heavyweight ML framework merely because it is fashionable. Add them only when measured requirements justify them and document the decision.
