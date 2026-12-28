# Architecture status

The current local baseline stores immutable uploaded bytes, normalized documents, derived artifacts, source schedules, watermarks, dead letters, and audit records in SQLite WAL. `perception.py` parses uploads and public HTTP sources. `chronos.py` performs time-filtered lexical, sparse similarity, and dense BGE retrieval with reciprocal rank fusion. `dense_memory.py` persists incremental BGE embeddings in local Qdrant and filters results by SQLite availability. `nexus.py`, `radar.py`, `oracle.py`, and `synthesis.py` compute graph, signal, forecast, and opportunity artifacts. `council.py` performs deterministic evidence checks. `forge.py` produces and executes one bounded lead-lag report specification. `orchestrator.py` runs analysis and saves artifacts; `api.py` exposes the local REST service.

FORGE proposals are persisted during analysis. An explicit approval request verifies that the linked opportunity remains supported, audits approval, executes the report, and stores the build. The current FORGE implementation is a fixed analytical operation, not yet a compositional application builder.

`forge_pipeline.py` adds validated compositional Polars/scikit-learn workflows that can be proposed, approved, executed, and stored separately. `jobs.py` runs analysis in one background worker with SQLite job status, stage checkpoints, and recovery of interrupted queued/running jobs. A LangGraph council investigation has ten specialist nodes and SQLite checkpoints. The React workstation has fifteen sections; several advanced interactions remain incomplete.

The React UI currently has eight views. The requested fifteen-page workstation and advanced models remain open in `BUILD_PROGRESS.md`.
