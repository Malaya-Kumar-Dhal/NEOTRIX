"""Create a deterministic 10,000 row temporal systems diagnostic CSV."""
from __future__ import annotations

import csv
import math
import random
from datetime import UTC, datetime, timedelta
from pathlib import Path


def main() -> None:
    out = Path(__file__).resolve().parents[1] / "reports" / "neotrix_groq_test_dataset.csv"
    out.parent.mkdir(parents=True, exist_ok=True)
    rng = random.Random(927150)
    start = datetime(2022, 1, 1, tzinfo=UTC)
    fields = ["record_id", "timestamp", "region", "sector", "sensor", "temperature_c",
              "demand_index", "failure_rate", "precipitation_mm", "capacity_mw", "event_label"]
    with out.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        for i in range(10_000):
            day = i // 10
            seasonal = math.sin(2 * math.pi * day / 365.25)
            trend = max(0, day - 500) * 0.012
            shift = 5.0 if day >= 760 else 0.0
            region = ("north", "south", "east", "west")[i % 4]
            region_offset = {"north": 1.4, "south": -0.8, "east": 0.5, "west": -1.1}[region]
            anomaly = i % 997 in (0, 1) or (day in range(900, 905) and i % 28 == 0)
            temp = 16 + 9 * seasonal + region_offset + shift + rng.gauss(0, 2.1)
            demand = 42 + temp * 0.72 + trend + rng.gauss(0, 4.2)
            fail = max(0, 0.8 + demand * 0.008 + (2.5 if anomaly else 0) + rng.gauss(0, .45))
            precip = max(0, 6 + 5 * (1 - seasonal) + rng.gauss(0, 4))
            capacity = 160 + demand * 1.8 + rng.gauss(0, 8)
            if anomaly:
                demand *= 1.9
                temp += 12
                label = "anomaly"
            elif day >= 500:
                label = "emerging_trend"
            else:
                label = "baseline"
            stamp = start + timedelta(days=day, minutes=(i % 10) * 137)
            values: dict[str, object] = {"record_id": f"NEOTRIX-{i:05d}", "timestamp": stamp.isoformat(),
                    "region": region, "sector": ("energy", "transport", "water", "manufacturing")[i % 4],
                    "sensor": f"sensor-{i % 36:02d}", "temperature_c": round(temp, 3),
                    "demand_index": round(demand, 3), "failure_rate": round(fail, 3),
                    "precipitation_mm": round(precip, 3), "capacity_mw": round(capacity, 3),
                    "event_label": label}
            for col, modulus in (("temperature_c", 131), ("precipitation_mm", 173), ("failure_rate", 211)):
                if i % modulus == 0:
                    values[col] = ""
            writer.writerow(values)
    print(f"Created {out} (10000 rows)")


if __name__ == "__main__":
    main()
