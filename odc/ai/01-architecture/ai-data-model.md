# AI Data Model

Minimum conceptual entities:

## AIProviderConfig
Stores provider name, model identifier, enable/disable flags, timeout/limit settings and non-secret configuration. Secrets belong in the project's protected secret mechanism.

## AIConversation / AIMessage
Optional conversation state. Keep only what is needed for the feature. Apply retention controls.

## AIUsageLog
Capture user, organization, warehouse scope, feature, request ID, provider/model, tool names, latency, status, token/usage metadata where available, and error category. Never store passwords, tokens, API keys or database credentials.

## AIModelVersion
Stores algorithm name, version, training data window, feature set identifier, metrics, trained timestamp and active/inactive state.

## AIForecast
Stores item/scope, forecast date, horizon, predicted quantity, optional lower/upper range, model/version, generated timestamp and backtest quality metrics/reference.

## AIInsight
Stores type, scope, evidence references, confidence/score if applicable, generated timestamp, status and review metadata.

Exact table names and relationships must follow the existing Django domain conventions.
