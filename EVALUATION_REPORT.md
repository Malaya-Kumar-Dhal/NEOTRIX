# Evaluation report

This repository has not yet run the requested scientific benchmark suite. No precision, recall, lead-time, calibration, or model superiority claims are available.

Verified checks on 2026-12-28:

- Pytest: 13 passed, one upstream Starlette deprecation warning.
- Ruff: all checks passed for `backend` and `tests`.
- Frontend: TypeScript and Vite production build passed; Vite warned that the main JavaScript chunk is large.
- Dense memory: one live BGE document indexed in local Qdrant and retrieved by a semantic query with cosine score 0.845. This is a smoke test, not a retrieval benchmark.

The existing `evaluation.py` has a simple chronological count replay with a persistence baseline. It has not yet been evaluated as part of a representative real-world benchmark.
