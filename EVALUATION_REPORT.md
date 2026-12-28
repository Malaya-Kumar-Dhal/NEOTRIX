# Evaluation report

This repository has not yet run the requested scientific benchmark suite. No precision, recall, lead-time, calibration, or model superiority claims are available.

Verified checks on 2026-12-28:

- Pytest: 13 passed, one upstream Starlette deprecation warning.
- Ruff: all checks passed for `backend` and `tests`.
- Frontend: TypeScript and Vite production build passed; Vite warned that the main JavaScript chunk is large.
- Dense memory: one live BGE document indexed in local Qdrant and retrieved by a semantic query with cosine score 0.845. This is a smoke test, not a retrieval benchmark.

The existing `evaluation.py` has a simple chronological count replay with a persistence baseline. It has not yet been evaluated as part of a representative real-world benchmark.

## Synthetic diagnostic run

The first run of `python -m aion.benchmark` on 36 deterministic synthetic records measured signal precision 0.50, recall 1.00, F1 0.6667, and three false-positive terms against three injected target terms. Three BGE/HDBSCAN clusters retained all identities on an unchanged rerun. The graph found two nodes and zero observed edges, so this fixture did not exercise link prediction. Three chronological replay windows had MAE and RMSE 0.0; the persistence baseline also had MAE 0.0. On a separate twelve-period count fixture, Holt had the lowest four-window MAE (0.9192) among six models. Dense and hybrid Recall@5 were both 0.625 against eight relevant records. Qdrant stored 36 vectors. Runtime was 90.111 seconds and Python `tracemalloc` peak was 372.331 MB; this excludes native allocations and model file cache.

The follow-up run of the extended benchmark measured dense and hybrid reciprocal rank of 1.0 for the first relevant document, and the validated FORGE simulation executed successfully. Runtime was 91.025 seconds and Python `tracemalloc` peak was 358.068 MB. These results are diagnostic on a small synthetic fixture. They do not establish real-world signal accuracy or model superiority. Recall@5 uses eight relevant documents as denominator, so 0.625 means five relevant documents occupied all five returned slots.

Reproduce with `$env:PYTHONPATH='backend'; .\.venv\Scripts\python.exe -m aion.benchmark`. Public historical datasets, false-positive rate with a defensible universe, detection lead time, interval coverage, link prediction, ablations, and browser execution benchmarks remain open.

## Live browser verification

With the FastAPI and Vite development servers running locally, `npm run test:e2e` passed two Playwright tests. The tests visited all fifteen workstation sections and saved a FORGE proposal, approved it, and displayed its computed aggregation. Screenshots from the running application are in `frontend/screenshots/`: `intelligence-overview.png`, `forge-studio.png`, and `forge-executed.png`. These are route and workflow smoke tests, not complete interaction coverage for every page.

## Current verification

The 2026-12-28 Council/FORGE milestone passed 42 Python tests, Ruff, TypeScript/Vite build, and two live Playwright tests. The browser test now asserts that all fifteen sections load without an API 5xx and verifies generated FORGE approval and re-execution. A separate three-case test generated forecast, anomaly, and resource optimization workflows from dataset inspection and executed each twice with reordered fresh inputs. The forecasting laboratory now reports each model's expanding-window MAE and RMSE, observed interval coverage calibrated only on prior residuals, and its measured MAE difference from the naive baseline. These are fixture-level diagnostics. Public historical datasets and scientific performance claims remain open.

## Public Hacker News topic diagnostic

The benchmark script `python -m aion.public_benchmark` evaluated public Hacker News Algolia story metadata fetched on 2026-12-28. The checked-in cache has 8,403 scenario records across 141 complete monthly query windows. It stores IDs, posting timestamps and title token bags; source story text is excluded. The original three scenarios and their candidate terms were fixed before fetching. A fourth stable-diffusion scenario was added after inspecting the initial three outcomes and is explicitly exploratory.

At each historical cutoff, RADAR saw only records posted before that cutoff. Ground truth was defined as at least eight exact-title-phrase posts in the following four months and at least twice the prior four-month count. The candidate universe was each target plus PostgreSQL and Kubernetes controls. The keyword baseline flagged any candidate with at least five prior posts. This small, query-restricted design does not estimate performance on the full Hacker News feed.

| Scenario | Outcome target | RADAR TP/FP/FN | Keyword TP/FP/FN | Forecast MAE | Naive MAE | Interval coverage |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| ChatGPT 2022 | emerged | 1/2/0 | 0/2/1 | 409.39 | 390.75 | 0.75 |
| Vector database 2023 | emerged | 1/2/0 | 1/2/0 | 4.14 | 4.00 | 0.50 |
| AI agents 2023 | did not meet threshold | 0/3/0 | 0/3/0 | 3.80 | 3.75 | 0.25 |
| Stable diffusion 2022 (exploratory) | emerged | 0/2/1 | 0/2/1 | 123.90 | 87.50 | 0.50 |

RADAR's false-positive rate among the two stable controls was 1.0 in every scenario. The selected forecast had higher MAE than the naive forecast in every scenario. The diagnostic evaluation took 44.765 seconds and Python `tracemalloc` peaked at 50.489 MB; native model allocations are excluded. The present search index is not an archival snapshot, so deletions and later indexing may bias historical replay. Independent evidence grounding, retrieval Recall@K/MRR, cluster stability, link prediction, detection delay, public-data ablations and native peak memory remain unmeasured. No general predictive superiority is claimed.

## Final build verification

The current build passed 53 Python tests, Ruff, and the TypeScript/Vite production build. The production JavaScript chunks are 98.81 KB for the application, 142.94 KB for React and 481.20 KB for charts; Vite issued no large-chunk warning. The public benchmark is reproducible from `benchmarks/data/hn_topic_metadata.json` with `python -m aion.public_benchmark --data benchmarks/data/hn_topic_metadata.json`. These tests do not establish accuracy on a representative global topic universe.
