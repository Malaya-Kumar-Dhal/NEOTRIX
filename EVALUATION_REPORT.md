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
