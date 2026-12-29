"""Single-worker persistent analysis queue with stage-level cancellation."""
from __future__ import annotations

import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Lock

from .orchestrator import run_analysis
from .storage import Store

_pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="neotrix-analysis")
_active: set[str] = set()
_lock = Lock()


class JobCancelled(Exception):
    pass


def _path(store: Store) -> Path:
    return Path(store.conn.execute("PRAGMA database_list").fetchone()[2])


def _execute(path: Path, job_id: str) -> None:
    store = Store(path)
    try:
        def checkpoint(stage: str) -> None:
            while True:
                job = store.get_job(job_id)
                if job["status"] == "cancelled":
                    raise JobCancelled()
                if job["status"] != "paused":
                    break
                time.sleep(.2)
            store.update_job(job_id, status="running", progress=stage)

        result = run_analysis(store, checkpoint=checkpoint, dataset_id=store.get_job(job_id).get("dataset_id"))
        store.update_job(job_id, status="completed", progress="completed", result=result)
        store.audit("job_completed", {"job_id": job_id, "run_id": result["id"]})
    except JobCancelled:
        store.audit("job_cancelled", {"job_id": job_id})
    except Exception as exc:  # noqa: BLE001 - persist background failures
        store.update_job(job_id, status="failed", error=str(exc))
        store.audit("job_failed", {"job_id": job_id, "error": str(exc)})
    finally:
        store.close()
        with _lock:
            _active.discard(job_id)


def _schedule(path: Path, job_id: str) -> None:
    with _lock:
        if job_id in _active:
            return
        _active.add(job_id)
    _pool.submit(_execute, path, job_id)


def submit(store: Store, dataset_id: str | None = None) -> dict:
    if len([job for job in store.list_jobs(100) if job["status"] in {"queued", "running", "paused"}]) >= 32:
        raise ValueError("Analysis queue is full")
    job = store.create_job("analysis", dataset_id)
    _schedule(_path(store), job["id"])
    store.audit("job_queued", {"job_id": job["id"]})
    return job


def recover(store: Store) -> None:
    for job in reversed(store.list_jobs(100)):
        if job["status"] in {"queued", "running"}:
            store.update_job(job["id"], status="queued", progress="recovered")
            _schedule(_path(store), job["id"])


def resume(store: Store, job_id: str) -> dict:
    job = store.update_job(job_id, status="queued")
    _schedule(_path(store), job_id)
    return job
