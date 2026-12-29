# NEOTRIX

NEOTRIX is a local-first temporal intelligence workbench in the NEOTRIX repository. Upload dated source material, run analysis, and inspect evidence-linked signals, relationships, forecasts, opportunities, and analytical outputs. SQLite stores raw input, normalized documents, derived artifacts, and audit history across restarts. The default workflow needs no external AI account.

Current capabilities and limits are recorded in [FEATURE_MATRIX.md](FEATURE_MATRIX.md). Deployment settings are in [DEPLOYMENT_GUIDE.md](DEPLOYMENT_GUIDE.md). The controlled benchmark script is `python scripts/benchmark_suite.py`; it writes measured results to `reports/benchmark_suite.json` and is summarized in [EVALUATION_REPORT.md](EVALUATION_REPORT.md).

Source management supports manual refresh, schedule controls and poll history. Temporal memory offers hybrid BM25/TF-IDF/dense retrieval and dense-only search. The graph exposes historical entity timelines. Approved FORGE applications can export CSV, PDF and passive HTML reports as well as the original reproducible ZIP package.

## Run on Windows

Requirements: Python 3.12 and Node.js 20 or newer.

For a packaged checkout, run `SETUP_NEOTRIX.bat` once, `VERIFY_NEOTRIX.bat` to check the installation, and `START_NEOTRIX.bat` to open the local API and UI servers. Then open `http://127.0.0.1:5173/`.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend\requirements.lock.txt
cd frontend
npm ci
cd ..
$env:PYTHONPATH = "backend"
.\.venv\Scripts\python.exe -m uvicorn neotrix.api:app --reload --host 127.0.0.1 --port 8000
```

In a second terminal:

```powershell
cd frontend
npm run dev
```

Open `http://localhost:5173`. API documentation is at `http://127.0.0.1:8000/docs`. The SQLite database defaults to `%USERPROFILE%\.neotrix\neotrix.sqlite3` and can be changed with `NEOTRIX_DB_PATH`.

## Workflow

1. Upload a CSV, Excel, JSON, JSONL, Parquet, TXT, Markdown, PDF, RSS, or Atom file. Each normalized record retains its source, observation and ingestion times; absent publication times stay null.
2. Run analysis. RADAR scores term cohorts against monthly source volume; NEXUS constructs evidence-backed co-occurrence edges, centrality, communities and separate inferred link candidates; ORACLE forecasts counts with uncertainty; SYNTHESIS forms hypotheses; COUNCIL checks provenance; FORGE prepares bounded analytical proposals where evidence permits.
3. Open the graph, signal, opportunity, and run views to trace results to source document IDs.
4. Review a FORGE proposal and choose **Approve and execute** to run its analysis. The approval and resulting build are recorded in SQLite audit history.

Use **Run analysis** to queue a persistent local job. The Engineering control page shows progress and offers pause, resume, and cancel controls. Cancellation takes effect at the next analysis stage checkpoint.

The Data sources page also lists uploaded datasets with file size, record count, a bounded preview and schema. **Analyze dataset** queues work scoped to that dataset; **Reset results** preserves source records; **Delete dataset** requires a confirmation dialog and removes its raw records, normalized documents, vectors and derived artifacts. Identical file bytes are recognized as a duplicate upload. Row identity includes all source columns, so earthquake records with matching text and timestamp but different coordinates or magnitude remain distinct.

Remote public feed and API ingestion is available through `POST /api/ingest/url` with `{ "url": "https://..." }`. Register a source for background polling with `POST /api/sources` using `{ "url": "https://...", "name": "Source name", "interval_seconds": 900 }`; polling resumes when the API restarts. The system stores ingestion failures as dead letters. Historical document lookup uses `/api/documents?as_of=<UTC timestamp>` and `/api/changes?days=30`. `/api/lineage?evidence_ids=<comma-separated IDs>` resolves citations, `/api/models` reports local and optional model capabilities, and `/api/ai/status` reports sanitized Groq process telemetry.

Named research connectors are available at `POST /api/connectors/{provider}/ingest?q=<query>&limit=20` for `arxiv`, `openalex`, `crossref`, `hackernews`, `github`, and `gdelt`. Sources may enforce rate limits or other access restrictions. `POST /api/memory/index` lazily downloads the configured BGE model and persists new document vectors in local Qdrant; `/api/memory/search?q=<query>&as_of=<UTC timestamp>` searches them.

## Verify

```powershell
$env:PYTHONPATH = "backend"
.\.venv\Scripts\python.exe scripts\generate_test_data.py
.\VERIFY_NEOTRIX.bat
```

`VERIFY_NEOTRIX.bat` regenerates synthetic fixtures, runs pytest, Ruff, ingestion benchmarks and the frontend build, and runs Playwright when the API and UI are already listening on ports 8000 and 5173. CSV results are written to `TEST_REPORTS/`; browser captures go to `TEST_SCREENSHOTS/`. The first verification run requires `SETUP_NEOTRIX.bat`.

```powershell
$env:PYTHONPATH = "backend"
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\ruff.exe check backend tests
cd frontend
npm run build
```

The local analysis uses persistent Qdrant/BGE embeddings, HDBSCAN and incremental semantic clusters, walk-forward forecasts, a checkpointed ten-role Council, and approved compositional FORGE workflows. BGE downloads lazily on first indexing. The workstation has fifteen pages; scores and forecasts remain exploratory and preserve cited evidence and methods.

## AI providers

The shared server-side AI gateway defaults to OpenRouter. Set `AI_PROVIDER=openrouter`, `OPENROUTER_API_KEY`, `OPENROUTER_BASE_URL=https://openrouter.ai/api/v1`, and `OPENROUTER_MODEL=openrouter/free` in the ignored `.env` file or deployment environment. The gateway discovers zero-price `:free` catalog entries and never selects paid models. It handles dataset understanding, evidence-grounded assistant chat, post-analysis explanations, Council hypotheses, and FORGE workflow proposals. Groq remains available with `GROQ_API_KEY`; set `AI_ALLOW_GROQ_FALLBACK=true` only if cross-provider fallback is desired. Settings can switch among configured providers for the current API process without exposing credentials. `/api/ai/check` verifies a real inference response, `/api/ai/status` reports measured telemetry, and `/api/ai/free-models` lists discovered free models. Statistical engines compute numbers independently; AI calls only interpret evidence or propose validated workflows.

The project `.env` file is loaded automatically by the backend. It is listed in `.gitignore` and is excluded from release packaging. If `.env` is absent, the API can still use process environment variables:

```powershell
$env:AI_PROVIDER = "openrouter"
$env:OPENROUTER_API_KEY = "<your OpenRouter API key>"
$env:OPENROUTER_MODEL = "openrouter/free"
$env:PYTHONPATH = "backend"
.\.venv\Scripts\python.exe -m uvicorn neotrix.api:app --host 127.0.0.1 --port 8000
```

`examples/sample_evidence.csv` can be uploaded through **Import source**. `examples/forge_forecast_rows.json` can be pasted into FORGE Studio for a small forecast workflow. Use a fresh database for examples if you want to keep them separate from existing evidence.

For Render, configure the backend's environment variables above in the service dashboard and start it with `PYTHONPATH=backend uvicorn neotrix.api:app --host 0.0.0.0 --port $PORT`. Build the frontend as a static site from `frontend` with `npm ci && npm run build`, publish `frontend/dist`, and set `VITE_API_URL` to the backend HTTPS origin at build time. Set backend `NEOTRIX_ALLOWED_ORIGINS` to the frontend HTTPS origin. Use persistent storage for `NEOTRIX_DB_PATH` and local vector data; Render's ephemeral filesystem should not hold production records. Keep all API keys in backend service environment variables.

All `TEST_DATA/*.csv` files are reproducible synthetic fixtures generated with `python scripts/generate_test_data.py`; they contain no real-world records. The complete deterministic analysis pipeline was exercised on a 10,000-record synthetic dataset in about 152 seconds. HDBSCAN uses a compact PCA projection above 2,000 records, and dense vectors are reused by temporal and streaming clustering. Forecast model comparison is bounded to six distinct signal histories per run; remaining signals retain the deterministic local linear forecast with uncertainty intervals. Current performance artifacts and limitations are in `reports/` and `GROQ_INTEGRATION_REPORT.md`.

## Council and FORGE

Select an opportunity on the AI Council page to run a bounded investigation. Findings, evidence IDs, conclusions and review rounds are persisted. Without a usable configured AI provider, the Strategist uses a labelled deterministic fallback. Inspect `mode` in `/api/council/investigations` to see which provider answered.

The FORGE Studio inspects input rows and the chosen opportunity, proposes a typed operator DAG, and waits for explicit approval before construction. Approved applications can run on new rows, keep version and execution history, and export a ZIP containing the reviewed workflow and a runner. A configured AI provider may propose a DAG; all plans still pass typed validation and the same approval boundary.

## Historical diagnostics and release

`python -m neotrix.public_benchmark --fetch` fetches a bounded public Hacker News story metadata dataset using three initial scenarios, one labelled exploratory scenario, and the ground-truth rule fixed in source. The cache stores title token bags, IDs and timestamps; it does not store full stories. Run without `--fetch` to reproduce evaluation from the cached dataset. Results are diagnostic because the current search index is not an archival snapshot. See `EVALUATION_REPORT.md` for measured scope and limits.

Run `powershell -ExecutionPolicy Bypass -File .\PACKAGE_NEOTRIX.ps1 -ArchiveName NEOTRIX_FINAL.zip` to build the source release at `release\NEOTRIX_FINAL.zip`. The package excludes `.venv`, `node_modules`, caches, credentials and the local SQLite database. Extract the ZIP, run `SETUP_NEOTRIX.bat`, `VERIFY_NEOTRIX.bat`, then `START_NEOTRIX.bat`.
