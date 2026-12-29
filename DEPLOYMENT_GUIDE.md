# NEOTRIX deployment

## Local Windows

Run `SETUP_NEOTRIX.bat`, configure the ignored `.env`, then use `START_NEOTRIX.bat`. The default database and Qdrant collection are local and persistent. Use `NEOTRIX_DB_PATH` and `NEOTRIX_QDRANT_PATH` to select durable locations.

## Render

`render.yaml` defines a FastAPI service and a Vite static site. Supply `OPENROUTER_API_KEY` only to the API service. Set `VITE_API_URL` on the static site to the API HTTPS origin, and `NEOTRIX_ALLOWED_ORIGINS` on the API to the static-site HTTPS origin. These are separate values. Keep `OPENROUTER_MODEL=openrouter/free`; the gateway checks catalog pricing and never selects a paid OpenRouter endpoint. Groq requires explicit selection or `AI_ALLOW_GROQ_FALLBACK=true`.

The Render blueprint enables `NEOTRIX_LIGHTWEIGHT=true` to avoid local embedding and clustering model loads on small instances. This retains ingestion, RADAR term cohorts, graph, forecasts, opportunities, Council and FORGE. Turn it off only when the instance has enough memory and model storage. The full Python dependency manifest is still used; check Render build memory limits before production rollout.

Free Render web services have ephemeral filesystems. Attach persistent storage on a compatible plan and point `NEOTRIX_DB_PATH` and `NEOTRIX_QDRANT_PATH` into it, or configure `NEOTRIX_QDRANT_URL` and `NEOTRIX_QDRANT_API_KEY` for hosted vector storage. Hosted Qdrant does not replace SQLite's evidence records. Do not claim durable production records until SQLite has durable storage.

The API binds to `0.0.0.0:$PORT`, exposes `/api/health`, and reads credentials only on the server. The static site must be rebuilt when `VITE_API_URL` changes. Run the local benchmark with `python scripts/benchmark_suite.py` and review `reports/benchmark_suite.json` before making performance claims.
