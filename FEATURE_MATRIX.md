# NEOTRIX feature matrix

This matrix describes implemented behavior, not intended behavior. The measured benchmark is in `reports/benchmark_suite.json`.

| Area | Implemented | Remaining limit |
| --- | --- | --- |
| Perception | Uploads, RSS/Atom, named research and news connectors, GitHub repositories and releases, scheduled public URLs, deduplication, source poll history, manual refresh, schedule controls | No dedicated announcement registry or general cursor-based API pagination |
| CHRONOS | SQLite evidence authority, local or hosted Qdrant, incremental BGE vectors, temporal filtering, FTS5 BM25, character TF-IDF, dense search and RRF | No separate cross-encoder reranker or first-class entity-memory version table |
| RADAR | Volume-normalized emergence, growth, acceleration, novelty, corroboration, persistence, burst and change-point diagnostics, HDBSCAN and stream clusters, score contributions | Seasonal adjustment and duplicate-news-family resolution remain limited |
| Knowledge graph | Evidence-linked graph, traversal, historical entity timeline and interactive explorer | Entity resolution and temporal-edge coverage require further evaluation |
| NEXUS | Checkpointed LangGraph Council with Researcher, Analyst, Forecaster, Critic, Controller, Strategist, Evidence Verifier, Risk Analyst and Builder roles plus timeline and graph specialists; bounded review rounds | Quantitative disagreement arbitration and model-assisted role-specific tool budgets need further evaluation |
| ORACLE | Multiple baselines, walk-forward comparison, residual intervals, Monte Carlo scenarios and sensitivity | Scenario assumptions are exploratory; causal counterfactuals are not established |
| Opportunities | Evidence-linked paired-signal ranking, contribution metadata and alternative interpretation | Impact, feasibility and strategic relevance are not independently measured |
| FORGE | Typed DAG composition, validated operators, approval, execution history, ZIP package and CSV/PDF/HTML report exports | Strategic roadmap and risk-assessment templates remain to be implemented |
| Evaluation | Controlled benchmark, retrieval metrics, cluster coherence and silhouette, historical replay, measured runtime and agent trace | Real-world lead time, numerical grounding accuracy, ablations and statistical significance are unmeasured |
| Adaptive intelligence | Persistent feedback, versioned retrieval weight and rollback | Automatic policy tuning and forecast-error feedback loops are not implemented |
| Deployment | Render blueprint, CORS origins, health endpoint, optional hosted Qdrant, lightweight analysis profile | Render free filesystem is ephemeral; durable SQLite needs a persistent disk or another durable store. Multi-user authentication and session isolation are not implemented. |

The lightweight profile skips embedding, HDBSCAN and streaming vector clusters. Full local analysis remains the default outside the Render blueprint. AI interpretation remains optional; numerical calculations are deterministic.
