import time

from neotrix.jobs import submit
from neotrix.storage import Store


def test_analysis_job_persists_across_store_reopen(tmp_path):
    path = tmp_path / "jobs.sqlite3"
    store = Store(path)
    job = submit(store)
    for _ in range(100):
        current = store.get_job(job["id"])
        if current["status"] in {"completed", "failed"}:
            break
        time.sleep(.05)
    assert current["status"] == "completed", current
    store.close()
    reopened = Store(path)
    assert reopened.get_job(job["id"])["result"]["documents"] == 0
