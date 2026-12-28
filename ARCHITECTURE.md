# Architecture status

The current local baseline stores immutable uploaded bytes, normalized documents, derived artifacts, source schedules, watermarks, dead letters, and audit records in SQLite WAL. `perception.py` parses uploads and public HTTP sources. `chronos.py` performs time-filtered lexical and sparse similarity retrieval. `nexus.py`, `radar.py`, `oracle.py`, and `synthesis.py` compute graph, signal, forecast, and opportunity artifacts. `council.py` performs deterministic evidence checks. `forge.py` produces and executes one bounded lead-lag report specification. `orchestrator.py` runs analysis and saves artifacts; `api.py` exposes the local REST service.

FORGE proposals are persisted during analysis. An explicit approval request verifies that the linked opportunity remains supported, audits approval, executes the report, and stores the build. The current FORGE implementation is a fixed analytical operation, not yet a compositional application builder.

The React UI currently has eight views. The requested fifteen-page workstation and advanced models remain open in `BUILD_PROGRESS.md`.
