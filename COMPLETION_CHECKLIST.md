# NEOTRIX completion checklist

Updated 2026-12-28. Preserve this checklist when continuing work.

- [x] Inspect project instructions, architecture, repository history, current changes, and existing test commands.
- [x] Preserve pre-existing uncommitted edits in `backend/neotrix/perception.py` and `backend/neotrix/storage.py`.
- [x] Add dataset schema migration and dataset list, preview, confirmed deletion, result reset, and scoped analysis routes.
- [x] Add dataset controls to the Data Sources page and associated dense-vector cleanup.
- [x] Generate the existing fixtures and the requested reproducible 10,000-row temporal systems CSV.
- [x] Run the full automated backend, lint, frontend build, and browser checks; record actual outcomes.
- [x] Upload all generated fixtures through the browser UI; run the complete pipeline on 20 rows and ingestion benchmarks at all four scales.
- [x] Produce the six requested CSV reports and actual screenshot evidence for all fifteen pages.
- [x] Update README, BUILD_PROGRESS, EVALUATION_REPORT, and prepare the release ZIP.
- [x] Inspect the release archive contents and launch the final app locally at `http://127.0.0.1:5173/`.

Final Groq integration checks: 71 Python tests passed, Ruff passed, the frontend production build passed, and Playwright passed 5/5. The 10,000-row dataset uploaded through the UI in 33.423 seconds. Full analysis on that dataset remains blocked in clustering after roughly ten minutes; sampled private memory was 1.74 GB. Live Groq calls remain not tested because `GROQ_API_KEY` is unavailable. The final ZIP was inspected and is at `release/NEOTRIX_FINAL.zip`.
