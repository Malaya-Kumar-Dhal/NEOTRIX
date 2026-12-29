# Groq integration report

## Implemented

- Added a centralized server-side Groq provider using the official Python SDK. `GROQ_ENABLED`, `GROQ_API_KEY`, configurable model, timeout, retries, and token limit are read from the API process environment. The default model is `openai/gpt-oss-120b`.
- Added model-list availability checks before chat completions, synchronous/asynchronous calls, streaming, JSON mode with Pydantic schema validation, bounded SDK retries/timeouts, an in-process 5-minute response cache, and sanitized request/token/latency/rate-limit telemetry.
- Routed Council structured hypotheses and FORGE workflow proposals through the provider. Their deterministic fallback and typed validation remain in place; FORGE still requires explicit approval before execution.
- Added one bounded, schema-validated orchestrator interpretation call after deterministic RADAR, cluster, and forecast calculations. It can explain those outputs and cite retrieved evidence, while preventing the LLM from changing numeric engine results. Results are stored under `ai_insights` and exposed to Settings.
- Added `/api/ai/status`, `/api/ai/check`, and `/api/ai/chat`. Assistant context is retrieved from stored evidence and returned with evidence IDs. The Settings page displays provider state, counters, actual recorded activity, engine configuration, and a grounded assistant form.
- Added a user-triggered, bounded PERCEPTION classification action to Data Sources. It analyzes a maximum of twelve stored sample records and returns typed field roles, quality caveats, possible relationships, and uncertainty without mutating source records.
- Added a reproducible 10,000-record synthetic systems dataset at `reports/aion_groq_test_dataset.csv` with timestamps, categorical fields, correlated numeric measures, seasonality, a growing trend, a structural change, missing values, and injected anomalies.

## Verification state

The local suite covers existing Council and FORGE behavior, schema parsing, mocked rate-limit/network/model errors, and deterministic fallback. A live verification read the configured credential from Windows User scope without printing it. The original API process did not inherit it; after restarting the API with the User-scoped value passed into its environment, `/api/ai/status` reported `configured=true`.

Groq's model-list request returned `PermissionDeniedError` (HTTP 403). A minimal live completion through the backend provider also returned HTTP 403 for both `openai/gpt-oss-120b` (3.412 s) and the documented `llama-3.1-8b-instant` diagnostic (3.316 s). No completion text or key was written to output. Available model IDs could not be retrieved, no inference succeeded, and token usage remained zero. This is consistent with a Groq permission restriction, though the exact organization/project policy could not be read from the API response. Groq documents 403 as permission restrictions and says model access can be restricted at organization/project level: [API error codes](https://console.groq.com/docs/errors), [model permissions](https://console.groq.com/docs/model-permissions). Check the organization and project model permissions and enable the required models. Invalid-credential and rate-limit responses were not observed live.

The 10,000-record file was uploaded through the actual UI in 33.423 seconds and the API confirmed 10,000 records. Its full local analysis completed embeddings but remained in clustering without a progress update for about ten minutes; the job was cancelled. A resource sample during that run measured about 1.74 GB private memory. This is a **BLOCKED** full-pipeline acceptance check, not a passing result.

PERCEPTION classification, RADAR interpretation, temporal-cluster labeling, and forecast explanations are implemented but **NOT TESTED against live Groq**. Numeric/statistical engines remain deterministic. Dense memory continues to use the configured local BGE embedding model, not a Groq chat model; retrieval-grounded reasoning is provided by the assistant.

The provider does not persist prompts, completions, API keys, or raw exception text. Telemetry is process-local and resets when the API process restarts. The SDK handles retry/backoff for retryable server and rate-limit responses according to its configured retry count. No remote behavior is claimed from local tests.

## Setup

Copy `.env.example` to `.env` and set `GROQ_API_KEY` in the API server environment (or export it before launching the API). Keep the file private and untracked. Set `GROQ_MODEL` to a model available to the account. Restart the API, use **Settings → Verify model availability**, and check `GET /api/ai/status`. The assistant, Council, and FORGE provider paths then use the server-side key. Without the key, Council and FORGE retain their deterministic paths; assistant calls return an explicit service-unavailable response.

## Artifacts

- `reports/groq_integration_report.csv`
- `reports/feature_verification.csv`
- `reports/model_performance.csv`
- `reports/api_latency.csv`
- `reports/aion_groq_test_dataset.csv`
