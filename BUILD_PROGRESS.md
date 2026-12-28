# AION build progress

## Verified baseline

- [x] Inspected repository source, manifests, tests, UI, and project instructions.
- [x] Restore pinned Python and Node dependencies; run baseline checks.

## Milestones

- [x] A — environment and baseline verification
- [ ] B — ingestion and persistent temporal memory
- [ ] C — temporal graph and signal discovery
- [ ] D — forecasting and opportunity discovery
- [ ] E — bounded agent investigations
- [ ] F — approved compositional FORGE applications
- [ ] G — orchestration and fifteen functional UI pages
- [ ] H — leakage-safe historical replay, benchmarks, security
- [ ] I — end-to-end verification and release packaging

## Current findings

The repository contains a deterministic local intelligence baseline with SQLite persistence, source ingestion, sparse retrieval, graph analysis, term signals, forecasts, opportunity review, and a single fixed FORGE report. It is not the requested full platform. In particular, there is no persisted dense vector index, dynamic clustering, learned forecast comparison, LangGraph council, compositional FORGE engine, complete fifteen-page UI, or benchmark suite. The existing analysis automatically executes FORGE reports without approval; this is being corrected first.

FORGE now keeps proposals unexecuted during analysis. `POST /api/solutions/{id}/approve` checks the current supported opportunity, logs approval, executes the bounded report, and persists the build. The UI exposes approval from a proposal detail panel. An API integration test covers the approval boundary.

Initial checks could not start because the existing `.venv` lacked pytest/Ruff and frontend dependencies were absent. Both environments are now installed from the pinned manifests.

`npm ci`, `npm run build`, Ruff, and Pytest passed after installation. Pytest: 13 passed, one upstream Starlette deprecation warning. Vite reports a large output chunk warning. The first Python test attempt encountered `ModuleNotFoundError: fastapi` while dependency installation was still running; the later complete run passed.

## Continuation

Persistent BGE dense embeddings now use local Qdrant. `POST /api/memory/index` indexes new evidence; `GET /api/memory/search` returns dense results filtered by SQLite availability. Normal memory queries fuse lexical, sparse, and indexed dense ranks. A restart test passed with a fake deterministic encoder, and a live BGE smoke run indexed and retrieved one document (cosine score 0.845). The BGE model was downloaded lazily. Continue with RADAR temporal clustering and the remaining mandatory functionality. The remaining unchecked milestones are substantial and should not be reported as complete.

RADAR now also derives BGE/HDBSCAN document clusters with monthly volume normalization, PELT change-point flags, centroid matching, stable IDs, and lifecycle labels. The previous lexical signal detector remains for baseline comparison. Cluster artifacts are persisted during analysis and exposed through `/api/clusters`. A deterministic cluster identity test passed. This is not yet the full requested signal detection suite.

ORACLE now has a separate walk-forward forecast laboratory with naive, trailing mean, Holt, ARIMA, XGBoost, and LightGBM one-step count models. It selects by comparable historical MAE and reports a residual-based interval. `/api/forecast/compare` accepts a count series. A 12-period smoke run evaluated all six models; Holt had the lowest MAE (0.9192) on that small fixture. The primary signal forecast path still uses its earlier local linear method, so model selection is not yet integrated into autonomous analysis.

FORGE now also has a validated compositional Polars/scikit-learn pipeline executor with filtering, aggregation, ratio feature engineering, regression, classification, KMeans clustering, Isolation Forest anomaly detection, model-comparison forecasting, Monte Carlo simulation, and bounded row optimization. `POST /api/forge/proposals` persists a specification without execution; `POST /api/forge/proposals/{id}/approve` executes on supplied rows and persists the build. Two pipeline tests passed. It still lacks autonomous specification generation, broad optimization, application packaging, repair cycles, and generated interactive application UI.

The React workstation now has fifteen navigable sections connected to live local services. Several sections expose only the currently implemented subset of their requested workflows; they are not yet acceptance-verified in a browser. The Council now has a ten-role LangGraph investigation with SQLite checkpoints. Deterministic roles execute retrieval, timeline, signal, graph, forecast, corroboration, citation audit, and validation operations. When configured, the Strategist invokes Groq for a structured hypothesis. A ten-role local checkpoint test passed. This does not yet implement full bounded multi-agent tool calling, retries, budgets, or adversarial debate.

Historical count replay now uses the latest supplied publication, observation, ingestion, and simulated availability date. A deterministic synthetic benchmark ran on 36 records; measured results are in `EVALUATION_REPORT.md`. It does not cover all requested benchmarks or public historical data. Browser route tests and screenshots remain open.

Playwright now passed two live browser tests: all fifteen sections rendered and a FORGE proposal was saved, approved, executed, and displayed. Three actual screenshots are in `frontend/screenshots`. More UI interaction coverage and public historical benchmarks remain open.

PERCEPTION now has named arXiv, OpenAlex, Crossref, Hacker News, GitHub, and GDELT connector adapters with bounded result limits, normalized fields, public-host validation, and short 429/503 retry waits. A live Hacker News query ingested two records with preserved timestamps. A live OpenAlex request returned HTTP 429; the source rate limit prevented that smoke test and is not treated as a passing connector check. Full Medallion storage, semantic deduplication, and quality profiles remain open.

Analysis now has a single-worker persistent job queue in SQLite with queued/running/completed/failed states, progress stages, pause/resume, cancellation checks, and restart recovery. The Engineering page polls and controls jobs. An empty-dataset job persisted its completion across Store reopening. Cancellation is checked between stages, so a long model operation already in progress is not interrupted immediately; partial artifact persistence is not yet transactional.

RADAR term signals now attach computed Bayesian online change-point probability, two-state Kleinberg burst path, CUSUM, PELT breakpoints, Isolation Forest and LOF flags, and a stationary exponential Hawkes fit when ten distinct event dates are available. An injected step-change diagnostic test passed after correcting the CUSUM reference window to use the first half of the series. The term detector now excludes records without any supplied timestamp instead of assigning the current date. These diagnostics do not yet amount to validated weak-signal classification or an ablation study.
