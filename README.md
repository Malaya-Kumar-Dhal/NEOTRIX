# AION

AION is a local-first temporal intelligence workbench. Upload dated source material, run analysis, and inspect evidence-linked signals, relationships, forecasts, opportunities, and analytical outputs. SQLite stores raw input, normalized documents, derived artifacts, and audit history across restarts. The default workflow needs no external AI account.

## Run on Windows

Requirements: Python 3.12 and Node.js 20 or newer.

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

Remote public feed and API ingestion is available through `POST /api/ingest/url` with `{ "url": "https://..." }`. Register a source for background polling with `POST /api/sources` using `{ "url": "https://...", "name": "Source name", "interval_seconds": 900 }`; polling resumes when the API restarts. The system stores ingestion failures as dead letters. Historical document lookup uses `/api/documents?as_of=<UTC timestamp>` and `/api/changes?days=30`. `/api/lineage?evidence_ids=<comma-separated IDs>` resolves citations, and `/api/models` reports available local and optional model capabilities.

Named research connectors are available at `POST /api/connectors/{provider}/ingest?q=<query>&limit=20` for `arxiv`, `openalex`, `crossref`, `hackernews`, `github`, and `gdelt`. Sources may enforce rate limits or other access restrictions. `POST /api/memory/index` lazily downloads the configured BGE model and persists new document vectors in local Qdrant; `/api/memory/search?q=<query>&as_of=<UTC timestamp>` searches them.

## Verify

```powershell
$env:PYTHONPATH = "backend"
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\ruff.exe check backend tests
cd frontend
npm run build
```

The CPU-only baseline uses deterministic local analysis and sparse hybrid retrieval. The registry reports optional BGE and Groq availability, but this release does not run those models. The requested full platform is not yet implemented: persistent Qdrant embeddings, image understanding, streaming density clustering, learned forecasting, agent checkpoints, optimization, and interactive graph playback remain future work. Scores and forecasts are exploratory and preserve their cited evidence and method in the stored artifacts.
