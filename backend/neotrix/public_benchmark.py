"""Pre-registered, bounded Hacker News historical topic diagnostic.

Posting timestamps proxy availability. The current HN index is not an archival
snapshot, so deletions and reindexing can bias retrospective results.
"""
from __future__ import annotations

import argparse
import json
import re
import time
import tracemalloc
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path

import requests

from .forecast_lab import compare_models
from .radar import detect_signals

SCENARIOS = (
    {"id": "chatgpt_2022", "start": "2022-04", "cutoff": "2022-12",
     "end": "2023-04", "topics": {"chatgpt": "chatgpt", "postgresql": "postgresql", "kubernetes": "kubernetes"}},
    {"id": "vector_database_2023", "start": "2022-09", "cutoff": "2023-05",
     "end": "2023-09", "topics": {"vector database": "vector", "postgresql": "postgresql",
                                            "kubernetes": "kubernetes"}},
    {"id": "ai_agents_2023", "start": "2023-04", "cutoff": "2023-12",
     "end": "2024-04", "topics": {"ai agents": "agents", "postgresql": "postgresql",
                                      "kubernetes": "kubernetes"}},
    {"id": "stable_diffusion_2022_exploratory", "start": "2022-01", "cutoff": "2022-08",
     "end": "2022-12", "topics": {"stable diffusion": "diffusion", "postgresql": "postgresql",
                                     "kubernetes": "kubernetes"}},
)
GROUND_TRUTH = {"future_months": 4, "minimum_future_posts": 8,
                "minimum_growth_ratio": 2.0, "baseline_months": 4}
MAX_PAGES = 10
PAGE_SIZE = 100


def _months(start: str, end: str) -> list[str]:
    year, month = map(int, start.split("-"))
    result = []
    while f"{year:04d}-{month:02d}" < end:
        result.append(f"{year:04d}-{month:02d}")
        month += 1
        if month == 13:
            year, month = year + 1, 1
    return result


def _next_month(month: str) -> str:
    year, number = map(int, month.split("-"))
    return f"{year + (number == 12):04d}-{number % 12 + 1:02d}"


def _timestamp(month: str) -> int:
    return int(datetime.fromisoformat(month + "-01T00:00:00+00:00").timestamp())


def fetch_month(session: requests.Session, phrase: str, month: str) -> list[dict]:
    start = _timestamp(month)
    end = _timestamp(_next_month(month))
    return _fetch_range(session, phrase, month, start, end)


def _fetch_range(session: requests.Session, phrase: str, month: str, start: int, end: int) -> list[dict]:
    results = []
    for page in range(MAX_PAGES):
        response = session.get("https://hn.algolia.com/api/v1/search_by_date", params={
            "query": phrase, "tags": "story", "numericFilters": f"created_at_i>={start},created_at_i<{end}",
            "hitsPerPage": PAGE_SIZE, "page": page}, timeout=15)
        response.raise_for_status()
        payload = response.json()
        hits = payload.get("hits", [])
        for hit in hits:
            title = hit.get("title") or ""
            if phrase.lower() in title.lower() and start <= int(hit.get("created_at_i", 0)) < end:
                results.append({"id": str(hit["objectID"]), "source": "hackernews",
                                "month": month, "timestamp": hit["created_at"],
                                "tokens": sorted(set(re.findall(r"[a-z][a-z0-9-]{2,}", title.lower())))})
        if len(hits) < PAGE_SIZE:
            return results
        time.sleep(.2)
    if end - start <= 86400:
        raise ValueError(f"Search day truncated: {phrase} {month}")
    middle = start + (end - start) // 2
    return (_fetch_range(session, phrase, month, start, middle) +
            _fetch_range(session, phrase, month, middle, end))


def fetch_dataset(path: str | Path) -> dict:
    """Fetch title token bags only; the label rule is fixed above."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        payload = json.loads(path.read_text(encoding="utf-8"))
        registered = list(SCENARIOS)
        if payload["ground_truth_rule"] != GROUND_TRUTH or payload["scenarios"] != registered[:len(payload["scenarios"])]:
            raise ValueError("Existing benchmark cache uses different preregistration")
        payload["scenarios"] = registered
    else:
        payload = {"source": "Hacker News Algolia public story metadata",
                   "fetched_at": datetime.now(UTC).isoformat(), "ground_truth_rule": GROUND_TRUTH,
                   "scenarios": SCENARIOS, "records": [], "completed_windows": [],
                   "limitations": "Current search index is not an archival snapshot; exact title phrase filter; query-restricted universe."}
    session = requests.Session()
    session.headers["User-Agent"] = "NEOTRIX historical benchmark (public metadata research)"
    try:
        for scenario in SCENARIOS:
            for phrase in scenario["topics"]:
                for month in _months(scenario["start"], scenario["end"]):
                    key = f"{scenario['id']}|{phrase}|{month}"
                    if key in payload["completed_windows"]:
                        continue
                    for record in fetch_month(session, phrase, month):
                        payload["records"].append({**record, "scenario": scenario["id"], "query": phrase})
                    payload["completed_windows"].append(key)
                    temporary = path.with_suffix(".tmp")
                    temporary.write_text(json.dumps(payload), encoding="utf-8")
                    temporary.replace(path)
                    time.sleep(.2)
    finally:
        session.close()
    return payload


def evaluate(payload: dict) -> dict:
    if payload["ground_truth_rule"] != GROUND_TRUTH:
        raise ValueError("Ground-truth rule differs from pre-registration")
    if "completed_windows" in payload:
        expected = {f"{scenario['id']}|{phrase}|{month}" for scenario in SCENARIOS
                    for phrase in scenario["topics"] for month in _months(scenario["start"], scenario["end"])}
        if not expected <= set(payload["completed_windows"]):
            raise ValueError("Benchmark cache has incomplete query windows")
    tracemalloc.start()
    started = time.perf_counter()
    results = []
    for scenario in SCENARIOS:
        records = [r for r in payload["records"] if r["scenario"] == scenario["id"]]
        before = [r for r in records if r["month"] < scenario["cutoff"]]
        docs = [{"id": r["id"], "source": r["source"], "title": " ".join(r["tokens"]),
                 "text": "", "published_at": r["timestamp"], "observed_at": r["timestamp"],
                 "ingested_at": r["timestamp"]} for r in before]
        signals = detect_signals(docs, candidate_terms=set(scenario["topics"].values()))
        found = {s["label"] for s in signals if s["score"] >= 20}
        monthly = Counter((r["query"], r["month"]) for r in records)
        baseline_periods = _months(scenario["start"], scenario["cutoff"])[-4:]
        outcome_periods = _months(scenario["cutoff"], scenario["end"])
        labels = []
        for phrase, term in scenario["topics"].items():
            prior = sum(monthly[phrase, m] for m in baseline_periods)
            future = sum(monthly[phrase, m] for m in outcome_periods)
            truth = future >= GROUND_TRUTH["minimum_future_posts"] and future >= 2 * max(1, prior)
            labels.append({"phrase": phrase, "term": term, "prior_posts": prior, "future_posts": future,
                           "ground_truth_emerged": truth, "radar_detected_at_cutoff": term in found,
                           "keyword_baseline_detected": prior >= 5})
        tp = sum(x["ground_truth_emerged"] and x["radar_detected_at_cutoff"] for x in labels)
        fp = sum(not x["ground_truth_emerged"] and x["radar_detected_at_cutoff"] for x in labels)
        fn = sum(x["ground_truth_emerged"] and not x["radar_detected_at_cutoff"] for x in labels)
        tn = sum(not x["ground_truth_emerged"] and not x["radar_detected_at_cutoff"] for x in labels)
        precision = tp / (tp + fp) if tp + fp else None
        recall = tp / (tp + fn) if tp + fn else None
        f1 = 2 * precision * recall / (precision + recall) if precision is not None and recall is not None and precision + recall else None
        baseline_tp = sum(x["ground_truth_emerged"] and x["keyword_baseline_detected"] for x in labels)
        baseline_fp = sum(not x["ground_truth_emerged"] and x["keyword_baseline_detected"] for x in labels)
        baseline_fn = sum(x["ground_truth_emerged"] and not x["keyword_baseline_detected"] for x in labels)
        baseline_tn = sum(not x["ground_truth_emerged"] and not x["keyword_baseline_detected"] for x in labels)
        target_phrase = next(iter(scenario["topics"]))
        forecast_errors = []
        naive_errors = []
        interval_hits = []
        selected_models = []
        for month in outcome_periods:
            history = [monthly[target_phrase, period] for period in _months(scenario["start"], month)]
            if len(history) < 7:
                continue
            try:
                forecast = compare_models(history)
            except ValueError:
                continue
            actual = monthly[target_phrase, month]
            forecast_errors.append(actual - forecast["estimate"])
            naive_errors.append(actual - history[-1])
            interval_hits.append(forecast["lower"] <= actual <= forecast["upper"])
            selected_models.append(forecast["selected_model"])
        n_forecasts = len(forecast_errors)
        results.append({"scenario": scenario["id"], "cutoff": scenario["cutoff"], "records": len(records),
                        "registration": ("exploratory_added_after_initial_results" if
                                         scenario["id"].endswith("_exploratory") else "initial_preregistration"),
                        "labels": labels, "precision": precision, "recall": recall, "f1": f1,
                        "false_positive_rate": fp / (fp + tn) if fp + tn else None,
                        "confusion": {"tp": tp, "fp": fp, "fn": fn, "tn": tn},
                        "keyword_baseline": {"rule": "at least five posts in prior four months",
                                             "confusion": {"tp": baseline_tp, "fp": baseline_fp,
                                                           "fn": baseline_fn, "tn": baseline_tn}},
                        "forecast": {"windows": n_forecasts,
                                     "mae": sum(abs(x) for x in forecast_errors) / n_forecasts if n_forecasts else None,
                                     "rmse": (sum(x*x for x in forecast_errors) / n_forecasts) ** .5 if n_forecasts else None,
                                     "interval_coverage": sum(interval_hits) / n_forecasts if n_forecasts else None,
                                     "naive_mae": sum(abs(x) for x in naive_errors) / n_forecasts if n_forecasts else None,
                                     "selected_models": selected_models}})
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    return {"dataset": payload["source"], "fetched_at": payload["fetched_at"],
            "ground_truth_rule": GROUND_TRUTH, "scenarios": results,
            "runtime_seconds": round(time.perf_counter() - started, 3),
            "python_peak_memory_mb": round(peak / 1024**2, 3),
            "limitations": payload["limitations"]}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", default="benchmarks/data/hn_topic_metadata.json")
    parser.add_argument("--fetch", action="store_true")
    parser.add_argument("--output", default="benchmarks/hn_topic_results.json")
    options = parser.parse_args()
    dataset = fetch_dataset(options.data) if options.fetch else json.loads(Path(options.data).read_text(encoding="utf-8"))
    output = evaluate(dataset)
    Path(options.output).parent.mkdir(parents=True, exist_ok=True)
    Path(options.output).write_text(json.dumps(output, indent=2), encoding="utf-8")
    print(json.dumps(output, indent=2))
