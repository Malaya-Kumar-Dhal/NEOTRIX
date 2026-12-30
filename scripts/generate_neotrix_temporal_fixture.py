"""Generate a deterministic synthetic temporal-shift fixture for NEOTRIX QA.

The file is synthetic and contains explicit ground-truth labels. It is intended
for pipeline validation, not as evidence about real-world storage markets.
"""
from __future__ import annotations

import csv
import json
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from random import Random

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "TEST_DATA" / "neotrix_temporal_regime_shift.csv"
MANIFEST = ROOT / "TEST_DATA" / "neotrix_temporal_regime_shift_manifest.json"
SEED = 6142026
START = date(2024, 1, 1)
END = date(2026, 1, 1)
CHANGE = date(2025, 1, 1)
ANOMALY_DAYS = {date(2024, 3, 15), date(2024, 9, 12), date(2025, 2, 22), date(2025, 8, 19)}
TOPICS = ("grid battery storage", "sodium ion storage", "thermal energy storage", "hydrogen electrolyzer")
REGIONS = ("North Coast", "Central Basin", "Eastern Ridge", "South Valley", "Western Reach")
SOURCES_BEFORE = ("utility-monitor", "university-lab", "manufacturer-bulletin")
SOURCES_AFTER = ("utility-monitor", "regional-grid-operator", "manufacturer-bulletin", "public-procurement")
FIELDS = ("event_id", "published_at", "observed_at", "source", "region", "topic", "title", "text",
          "deployment_index", "activity_count", "policy_regime", "ground_truth_anomaly", "injection_type")


def generate() -> dict:
    rng = Random(SEED)
    rows: list[dict] = []
    day = START
    sequence = 0
    while day < END:
        regime = "scale_up" if day >= CHANGE else "pilot"
        days_from_start = (day - START).days
        shift = 14.0 if regime == "scale_up" else 0.0
        trend = days_from_start * 0.035
        baseline_index = 18.0 + trend + shift
        regular_count = 2 + days_from_start // 240 + (2 if regime == "scale_up" else 0)
        is_anomaly_day = day in ANOMALY_DAYS
        total_count = regular_count + (12 if is_anomaly_day else 0)
        sources = SOURCES_AFTER if regime == "scale_up" else SOURCES_BEFORE
        for offset in range(total_count):
            sequence += 1
            anomaly = is_anomaly_day and offset >= regular_count
            topic = TOPICS[(days_from_start + offset) % len(TOPICS)]
            region = REGIONS[(days_from_start // 7 + offset) % len(REGIONS)]
            source = sources[(days_from_start + offset) % len(sources)]
            metric = baseline_index + rng.uniform(-2.5, 2.5) + (42.0 if anomaly else 0.0)
            stamp = datetime.combine(day, datetime.min.time(), timezone.utc) + timedelta(hours=offset % 24)
            event = "unexpected dispatch surge" if anomaly else "field deployment observation"
            regime_context = ("Grid interconnection approvals accelerated and procurement moved from pilot sites to regional rollout."
                              if regime == "scale_up" else
                              "Pilot installations remained limited to monitored research and utility demonstration sites.")
            text = (f"{event}: {topic} activity in {region}. {regime_context} "
                    f"The deployment index measured {metric:.1f}; operators reported commissioning, supply and utilization updates.")
            rows.append({
                "event_id": f"NTX-{sequence:06d}",
                "published_at": stamp.isoformat().replace("+00:00", "Z"),
                "observed_at": (stamp + timedelta(hours=6)).isoformat().replace("+00:00", "Z"),
                "source": source,
                "region": region,
                "topic": topic,
                "title": f"{region} {topic} monitoring update",
                "text": text,
                "deployment_index": round(metric, 3),
                "activity_count": total_count,
                "policy_regime": regime,
                "ground_truth_anomaly": str(anomaly).lower(),
                "injection_type": "single-day-spike" if anomaly else "none",
            })
        day += timedelta(days=1)

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    with OUTPUT.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(rows)
    manifest = {
        "fixture": OUTPUT.name,
        "synthetic": True,
        "seed": SEED,
        "records": len(rows),
        "date_start": START.isoformat(),
        "date_end_exclusive": END.isoformat(),
        "injected_anomaly_records": sum(row["ground_truth_anomaly"] == "true" for row in rows),
        "known_anomaly_days": [value.isoformat() for value in sorted(ANOMALY_DAYS)],
        "known_trend": "deployment_index rises gradually over the full observation period",
        "structural_change": {"date": CHANGE.isoformat(),
                              "change": "pilot to scale_up; baseline index shift and source-mix expansion"},
        "limitations": ["Synthetic QA fixture; values and event narratives are not real market observations.",
                        "Ground-truth labels are carried as input columns and are not used by the detector."]
    }
    MANIFEST.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return manifest


if __name__ == "__main__":
    print(json.dumps(generate(), indent=2))
