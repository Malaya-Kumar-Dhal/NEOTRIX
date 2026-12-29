"""Measure deterministic fixture ingestion against an isolated temporary SQLite DB."""
from __future__ import annotations

import csv
import time
from pathlib import Path
from tempfile import TemporaryDirectory

from neotrix.perception import ingest_bytes
from neotrix.storage import Store

ROOT = Path(__file__).resolve().parents[1]
REPORTS = ROOT / "TEST_REPORTS"


def main() -> None:
    REPORTS.mkdir(exist_ok=True)
    results = []
    with TemporaryDirectory(prefix="neotrix-ingest-bench-") as temporary:
        store = Store(Path(temporary) / "bench.sqlite3")
        try:
            for count in (20, 100, 1000, 8394):
                path = ROOT / "TEST_DATA" / f"earthquakes_{count}.csv"
                data = path.read_bytes()
                dataset = store.add_dataset(path.name, path.name, 0, len(data))
                wall_start, cpu_start = time.perf_counter(), time.process_time()
                docs = ingest_bytes(store, path.name, data, dataset_id=dataset["id"])
                elapsed, cpu_elapsed = time.perf_counter() - wall_start, time.process_time() - cpu_start
                inserted = sum(bool(doc["inserted"]) for doc in docs)
                results.append({"dataset": path.name, "record_count": inserted, "pipeline_stage": "ingestion",
                                "execution_time_seconds": round(elapsed, 6),
                                "records_per_second": round(inserted / elapsed, 3) if elapsed else "",
                                "peak_ram_mb": "", "average_cpu_percent": round(cpu_elapsed / elapsed * 100, 2) if elapsed else "",
                                "status": "PASS" if inserted == count else f"FAIL expected {count}, got {inserted}"})
        finally:
            store.close()
    fields = ["dataset", "record_count", "pipeline_stage", "execution_time_seconds", "records_per_second", "peak_ram_mb", "average_cpu_percent", "status"]
    with (REPORTS / "performance_benchmarks.csv").open("w", newline="", encoding="utf-8-sig") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(results)


if __name__ == "__main__":
    main()
