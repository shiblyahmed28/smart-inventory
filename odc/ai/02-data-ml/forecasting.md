# Forecasting

## Initial outputs
- expected demand by item and warehouse for a future horizon;
- prediction interval/range where the chosen method supports it;
- model/version and training window;
- backtesting metrics.

## Rules
- split data chronologically;
- never train on future periods relative to the forecast origin;
- compare against a simple baseline;
- prefer the simplest model that performs adequately;
- expose insufficient-data status;
- schedule generation through Celery when appropriate;
- cache or persist generated forecasts to avoid recomputation on every page view.

Forecasts are advisory and must not directly modify stock.
