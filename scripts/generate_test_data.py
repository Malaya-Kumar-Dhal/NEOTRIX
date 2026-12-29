"""Generate deterministic synthetic NEOTRIX acceptance fixtures (no real-world data)."""
from __future__ import annotations

import csv
import random
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "TEST_DATA"


def write(name: str, rows: list[dict]) -> None:
    with (ROOT / name).open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def quakes(count: int) -> list[dict]:
    rng = random.Random(8417 + count)
    start = date(2020, 1, 1)
    result = []
    for i in range(count):
        event_day = start + timedelta(days=i // 3)
        # Known anomaly: one large event, surrounded by a modest regional cluster.
        magnitude = 7.2 if i == count // 2 else round(2.0 + rng.random() * 2.2, 1)
        region = "Central Ridge" if count // 2 - 5 <= i <= count // 2 + 5 else rng.choice(["North Basin", "West Range", "South Coast"])
        result.append({"event_id": f"EQ-{count}-{i:05d}", "title": f"Earthquake near {region}",
                       "text": f"Magnitude {magnitude} earthquake recorded near {region}.",
                       "latitude": round(32 + rng.random() * 8, 5), "longitude": round(-120 + rng.random() * 8, 5),
                       "magnitude": magnitude, "region": region, "event_date": event_day.isoformat(),
                       "published_at": event_day.isoformat(), "observed_at": event_day.isoformat()})
    return result


def main() -> None:
    ROOT.mkdir(exist_ok=True)
    for count in (20, 100, 1000, 8394):
        write(f"earthquakes_{count}.csv", quakes(count))
    write("research_abstracts.csv", [
        {"title": "Grid storage coordination", "abstract": "Researchers at Pacific Grid Institute evaluate long-duration battery storage and renewable power dispatch.", "published_at": "2024-01-10"},
        {"title": "Coastal sensor network", "abstract": "Harbor University measures coastal flooding using a resilient sensor network and satellite observations.", "published_at": "2024-02-11"},
        {"title": "Battery recycling methods", "abstract": "A consortium compares lithium battery recovery methods and supply-chain impacts.", "published_at": "2024-03-12"},
    ])
    trends = []
    start = date(2023, 1, 1)
    for month in range(24):
        d = start + timedelta(days=month * 30)
        trends.extend([{"title": "Grid scale battery research", "text": "Grid scale battery research update", "published_at": d.isoformat()}] * (2 + month // 4))
        trends.extend([{"title": "Legacy coal turbine", "text": "Legacy coal turbine maintenance", "published_at": d.isoformat()}] * max(1, 8 - month // 3))
    write("temporal_trends.csv", trends)
    write("anomalies.csv", [{"title": f"Sensor observation {i}", "text": "Regional sensor reading", "magnitude": (91 if i == 17 else 10 + (i % 3)), "published_at": (date(2024, 1, 1) + timedelta(days=i)).isoformat()} for i in range(40)])
    write("forecasting.csv", [{"title": f"Monthly count {i}", "text": "Historical monthly event count", "count": 12 + i * 2 + (i % 3), "published_at": (date(2022, 1, 1) + timedelta(days=i * 30)).isoformat()} for i in range(24)])
    write("contradictory_evidence.csv", [
        {"title": "Trial A", "text": "Controlled trial reports intervention improved recovery by 18 percent.", "published_at": "2024-01-01"},
        {"title": "Trial B", "text": "Independent controlled trial reports intervention did not improve recovery versus placebo.", "published_at": "2024-02-01"},
        {"title": "Review", "text": "Review finds small samples and mixed evidence for the intervention.", "published_at": "2024-03-01"},
    ])
    (ROOT / "malformed_data.csv").write_bytes(b"title,text,published_at\n\xff,broken,2024-01-01\n")


if __name__ == "__main__":
    main()
