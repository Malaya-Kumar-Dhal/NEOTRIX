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
