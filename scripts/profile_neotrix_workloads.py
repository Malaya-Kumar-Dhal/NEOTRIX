"""Measure stage wall time, Python allocations, and native process RSS.

Uses OS process counters (not tracemalloc) for RSS and samples every 10 ms.
Pass an input CSV explicitly so this profiler can run against a generated fixture.
"""
from __future__ import annotations

import argparse
import gc
import json
import os
import threading
import time
import tracemalloc
from pathlib import Path
from tempfile import TemporaryDirectory

from neotrix import council_graph, orchestrator
from neotrix.council_graph import investigate
from neotrix.evaluation import replay_counts
from neotrix.orchestrator import run_analysis
from neotrix.perception import ingest_bytes
from neotrix.storage import Store


def rss_bytes() -> int:
    if os.name == "nt":
        import ctypes
        from ctypes import wintypes

        class Counters(ctypes.Structure):
            _fields_ = [("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD),
                        ("PeakWorkingSetSize", ctypes.c_size_t), ("WorkingSetSize", ctypes.c_size_t),
                        ("QuotaPeakPagedPoolUsage", ctypes.c_size_t), ("QuotaPagedPoolUsage", ctypes.c_size_t),
                        ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t), ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                        ("PagefileUsage", ctypes.c_size_t), ("PeakPagefileUsage", ctypes.c_size_t)]

        counters = Counters()
        counters.cb = ctypes.sizeof(counters)
        kernel32 = ctypes.windll.kernel32
        psapi = ctypes.windll.psapi
        kernel32.GetCurrentProcess.restype = wintypes.HANDLE
        psapi.GetProcessMemoryInfo.argtypes = [wintypes.HANDLE, ctypes.POINTER(Counters), wintypes.DWORD]
        psapi.GetProcessMemoryInfo.restype = wintypes.BOOL
        handle = kernel32.GetCurrentProcess()
        if not psapi.GetProcessMemoryInfo(handle, ctypes.byref(counters), counters.cb):
            raise OSError("GetProcessMemoryInfo failed")
        return int(counters.WorkingSetSize)
    try:
        with open("/proc/self/status", encoding="ascii") as status:
            for line in status:
                if line.startswith("VmRSS:"):
                    return int(line.split()[1]) * 1024
    except OSError:
        pass
    import resource
    value = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return int(value * (1024 if value < 10**9 else 1))


def measured(name: str, operation):
    baseline = rss_bytes()
    high = [baseline]
    stop = threading.Event()

    def sample():
        while not stop.wait(.01):
            high[0] = max(high[0], rss_bytes())

    tracemalloc.reset_peak()
    started = time.perf_counter()
    watcher = threading.Thread(target=sample, daemon=True)
    watcher.start()
    try:
        value = operation()
    finally:
        high[0] = max(high[0], rss_bytes())
        stop.set()
        watcher.join()
    elapsed = time.perf_counter() - started
    _, python_peak = tracemalloc.get_traced_memory()
    result = {"stage": name, "wall_seconds": round(elapsed, 3),
              "rss_before_mb": round(baseline / 1024**2, 2),
              "rss_peak_mb": round(high[0] / 1024**2, 2),
              "rss_delta_mb": round(max(0, high[0] - baseline) / 1024**2, 2),
              "python_tracemalloc_peak_mb": round(python_peak / 1024**2, 2)}
    return value, result


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("dataset", type=Path)
    parser.add_argument("--output", type=Path, default=None)
    args = parser.parse_args()
    dataset_path = args.dataset.resolve()
    os.environ["NEOTRIX_LIGHTWEIGHT"] = "true"  # Render blueprint setting, do not load BGE on 512 MB.
    orchestrator.is_configured = lambda: False  # Keep the resource profile offline and reproducible.
    tracemalloc.start()
    with TemporaryDirectory(prefix="neotrix-memory-profile-") as directory:
        store = Store(Path(directory) / "profile.sqlite3")
        try:
            dataset = store.add_dataset(dataset_path.name, dataset_path.name, 0, dataset_path.stat().st_size)

            def ingest():
                payload = dataset_path.read_bytes()
                documents = ingest_bytes(store, dataset_path.name, payload, dataset_id=dataset["id"])
                store.conn.execute("UPDATE datasets SET record_count=? WHERE id=?",
                                   (sum(bool(doc["inserted"]) for doc in documents), dataset["id"]))
                store.conn.commit()
                count = len(documents)
                del documents, payload
                return count

            _, ingestion = measured("source_ingestion", ingest)
            gc.collect()
            analysis, analysis_profile = measured(
                "lightweight_analysis", lambda: run_analysis(store, dataset_id=dataset["id"]))
            gc.collect()
            replay, forecast_profile = measured(
                "historical_forecasting",
                lambda: replay_counts(store.list_documents(limit=10000, dataset_id=dataset["id"])))
            opportunities = store.list_artifacts("opportunities", 1, dataset_id=dataset["id"])
            council_graph.is_configured = lambda: False

            def council_run():
                if not opportunities or not opportunities[0]["payload"].get("items"):
                    return {"status": "skipped", "reason": "analysis found no opportunity to investigate"}
                docs = store.list_documents(limit=10000, dataset_id=dataset["id"])
                return investigate(opportunities[0]["payload"]["items"][0], docs,
                                   Path(directory) / "council.sqlite3", "memory-profile")

            council, council_profile = measured("ai_council_deterministic_mode", council_run)
            report = {"fixture": str(dataset_path), "analysis_profile": analysis["profile"],
                      "records_ingested": store.count_documents(dataset["id"]),
                      "analysis_summary": {key: analysis[key] for key in
                                           ("signals", "clusters", "nodes", "edges", "forecasts", "opportunities")},
                      "replay_windows": replay["windows"],
                      "council_status": council.get("status"),
                      "stages": [ingestion, analysis_profile, forecast_profile, council_profile],
                      "process_rss_peak_mb": round(rss_bytes() / 1024**2, 2),
                      "render_free_memory_limit_mb": 512,
                      "notes": ["RSS is process working set sampled at 10 ms; short peaks can be under-sampled.",
                                "tracemalloc is reported separately and does not include native allocations.",
                                "AI Council used deterministic fallback; no provider request was made."]}
        finally:
            store.close()
    output = args.output or Path("TEST_REPORTS") / "neotrix_workload_memory_profile.json"
    if not output.is_absolute():
        output = Path(__file__).resolve().parents[1] / output
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
