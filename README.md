# AION

AION is a local-first temporal intelligence workbench. Upload dated source material, run analysis, and inspect evidence-linked signals, relationships, forecasts, opportunities, and analytical outputs. SQLite stores raw input, normalized documents, derived artifacts, and audit history across restarts. The default workflow needs no external AI account.

## Run on Windows

Requirements: Python 3.12 and Node.js 20 or newer.

For a packaged checkout, run `SETUP_AION.bat` once, `VERIFY_AION.bat` to check the installation, and `START_AION.bat` to open the local API and UI servers. Then open `http://127.0.0.1:5173/`.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend\requirements.lock.txt
cd frontend
npm ci
cd ..
$env:PYTHONPATH = "backend"
.\.venv\Scripts\python.exe -m uvicorn aion.api:app --reload --host 127.0.0.1 --port 8000
```

In a second terminal:

```powershell
cd frontend
npm run dev
```

Open `http://localhost:5173`. API documentation is at `http://127.0.0.1:8000/docs`. The SQLite database defaults to `%USERPROFILE%\.aion\aion.sqlite3` and can be changed with `AION_DB_PATH`.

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
.\VERIFY_AION.bat
```

`VERIFY_AION.bat` regenerates synthetic fixtures, runs pytest, Ruff, ingestion benchmarks and the frontend build, and runs Playwright when the API and UI are already listening on ports 8000 and 5173. CSV results are written to `TEST_REPORTS/`; browser captures go to `TEST_SCREENSHOTS/`. The first verification run requires `SETUP_AION.bat`.

```powershell
$env:PYTHONPATH = "backend"
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\ruff.exe check backend tests
cd frontend
npm run build
```

The local analysis uses persistent Qdrant/BGE embeddings, HDBSCAN and incremental semantic clusters, walk-forward forecasts, a checkpointed ten-role Council, and approved compositional FORGE workflows. BGE downloads lazily on first indexing. The workstation has fifteen pages; scores and forecasts remain exploratory and preserve cited evidence and methods.

## Optional Groq provider

The centralized server-side Groq provider uses the official SDK for dataset understanding (`POST /api/ai/classify/{dataset_id}`), retrieved-evidence assistant chat, bounded post-analysis explanations for RADAR/clusters/forecasts, typed Council hypotheses, and FORGE workflow proposals. Configure `GROQ_ENABLED=true`, `GROQ_API_KEY`, and optionally `GROQ_MODEL` (default `openai/gpt-oss-120b`) in the API process environment. See `.env.example`; never put credentials in frontend variables or commit them. Verify the selected model from Settings or `POST /api/ai/check`; `/api/ai/status` displays actual process-local request, token, latency, rate-limit, and sanitized error counters. Counters reset on API restart. Statistical engines compute numbers independently; LLM calls explain or structure proposals only. Dense embeddings remain on the configured local BGE model. Current verified scope and untested remote cases are in [GROQ_INTEGRATION_REPORT.md](GROQ_INTEGRATION_REPORT.md), with CSVs and the 10,000-row dataset under `reports/`.

In PowerShell, set these in the same terminal before starting Uvicorn:

```powershell
$env:GROQ_ENABLED = "true"
$env:GROQ_API_KEY = "<your Groq API key>"
$env:GROQ_MODEL = "openai/gpt-oss-120b"
$env:PYTHONPATH = "backend"
.\.venv\Scripts\python.exe -m uvicorn aion.api:app --host 127.0.0.1 --port 8000
```

`examples/sample_evidence.csv` can be uploaded through **Import source**. `examples/forge_forecast_rows.json` can be pasted into FORGE Studio for a small forecast workflow. Use a fresh database for examples if you want to keep them separate from existing evidence.

All `TEST_DATA/*.csv` files are reproducible synthetic fixtures generated with `python scripts/generate_test_data.py`; they contain no real-world records. The suite verifies ingestion at 20, 100, 1,000 and 8,394 rows, while the complete analysis pipeline has been directly exercised on the 20-row fixture. Large-fixture full-pipeline timing and peak process RAM are not yet established. Current `performance_benchmarks.csv` measures ingestion only; blank RAM fields mean that peak OS memory was not sampled.

## Council and FORGE

Select an opportunity on the AI Council page to run a bounded investigation. Findings, evidence IDs, conclusions and review rounds are persisted. Without `GROQ_API_KEY`, the Strategist uses a labelled deterministic fallback. To test Groq, set `GROQ_API_KEY` in the API process environment, optionally set `GROQ_MODEL` (default `openai/gpt-oss-120b`), restart the API, then investigate an opportunity and inspect `mode` in `/api/council/investigations`. Do not put the key in repository files.

The FORGE Studio inspects input rows and the chosen opportunity, proposes a typed operator DAG, and waits for explicit approval before construction. Approved applications can run on new rows, keep version and execution history, and export a ZIP containing the reviewed workflow and a runner. A configured Groq model may propose a DAG; all plans still pass typed validation and the same approval boundary.

## Historical diagnostics and release

`python -m aion.public_benchmark --fetch` fetches a bounded public Hacker News story metadata dataset using three initial scenarios, one labelled exploratory scenario, and the ground-truth rule fixed in source. The cache stores title token bags, IDs and timestamps; it does not store full stories. Run without `--fetch` to reproduce evaluation from the cached dataset. Results are diagnostic because the current search index is not an archival snapshot. See `EVALUATION_REPORT.md` for measured scope and limits.

Run `powershell -ExecutionPolicy Bypass -File .\PACKAGE_AION.ps1 -ArchiveName AION_FINAL.zip` to build the source release at `release\AION_FINAL.zip`. The package excludes `.venv`, `node_modules`, caches, credentials and the local SQLite database. Extract the ZIP, run `SETUP_AION.bat`, `VERIFY_AION.bat`, then `START_AION.bat`.
