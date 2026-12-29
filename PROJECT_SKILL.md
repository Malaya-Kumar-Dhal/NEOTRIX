# Working in NEOTRIX

Use Python 3.12 and Node.js on Windows. Install Python packages from `backend/requirements.lock.txt` in a project `.venv`; install frontend packages with `npm ci` in `frontend`. The SQLite database defaults to `%USERPROFILE%\.neotrix\neotrix.sqlite3` and can be overridden with `NEOTRIX_DB_PATH`.

Backend source lives in `backend/neotrix`. `storage.py` is the durable contract: raw records, normalized documents, derived artifacts, source schedules, watermarks, dead letters, and audit events. Keep publication timestamps nullable. A historical `as_of` query must check both observation and ingestion times. Every derived finding should carry `evidence_ids`. The eight engine modules are `perception`, `chronos`, `nexus`, `radar`, `oracle`, `synthesis`, `council`, and `forge`; `orchestrator.py` composes them.

Run `$env:PYTHONPATH='backend'; .\.venv\Scripts\python.exe -m pytest -q` and `.\.venv\Scripts\ruff.exe check backend tests` after backend changes. Run `npm run build` from `frontend` after UI changes. The API and UI commands are in [README.md](README.md).

Local analysis is bounded to the latest 10,000 normalized documents per run; the run summary reports truncation. Optional BGE and Groq entries in the model registry report configuration, but are not execution paths in the baseline. Maintain evidence and method fields when replacing local algorithms.

NEXUS keeps observed co-occurrence edges separate from `candidate_links`; candidates are inferred from common neighbors and have no direct document evidence. Keep those distinctions in API and UI changes. RADAR term IDs are stable hashes; lifecycle continuity compares evidence IDs from the previous run.
