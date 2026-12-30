"""Small, reproducible historical replay laboratory.

The replay never exposes records later than the evaluation cutoff to the
forecaster. It reports error against a seasonal-free persistence baseline.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable, Mapping
from datetime import UTC, datetime, time, timedelta
from math import ceil
from math import sqrt


def _day(value: object):
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(str(value))
        if parsed.tzinfo is None:
            return None
        return parsed.astimezone(UTC).date()
    except (ValueError, TypeError):
        return None


def _available_day(document: Mapping[str, object]):
    publication = _day(document.get("published_at"))
    if publication is None:
        return None
    dates = [publication]
    for field in ("observed_at", "ingested_at", "available_at"):
        if document.get(field):
            parsed = _day(document[field])
            if parsed is None:
                return None
            dates.append(parsed)
    return max(dates)


def replay_counts(
    documents: Iterable[Mapping[str, object]],
    *,
    horizon_days: int = 7,
    min_history_days: int = 14,
) -> dict:
    """Walk daily cutoffs and forecast next-window document count.

    A simple trailing-rate forecast is intentionally explicit and is useful as
    a regression benchmark for richer forecasting models. Undated records are
    excluded, never assigned an artificial publication date.
    """
    if horizon_days < 1 or min_history_days < 1:
        raise ValueError("window sizes must be positive")
    dates = [_available_day(d) for d in documents]
    counts = Counter(day for day in dates if day is not None)
    if not counts:
        return {"windows": 0, "mae": None, "rmse": None, "baseline_mae": None,
                "undated": len(dates), "timeline": []}
    start, end = min(counts), max(counts)
    errors: list[float] = []
    baseline_errors: list[float] = []
    timeline: list[dict] = []
    cutoff = start + timedelta(days=min_history_days)
    while cutoff + timedelta(days=horizon_days) <= end:
        history = sum(counts[cutoff - timedelta(days=i)] for i in range(1, min_history_days + 1))
        previous = sum(counts[cutoff - timedelta(days=i)] for i in range(1, horizon_days + 1))
        actual = sum(counts[cutoff + timedelta(days=i)] for i in range(horizon_days))
        prediction = history * horizon_days / min_history_days
        residual = actual - prediction
        baseline_residual = actual - previous
        # Calibrate only from prior replay residuals so each reported interval is
        # available at the historical forecast time (no future leakage).
        radius = None
        if len(errors) >= 3:
            ordered = sorted(abs(error) for error in errors)
            radius = ordered[max(0, ceil(.9 * len(ordered)) - 1)]
        cutoff_at = datetime.combine(cutoff, time.min, UTC)
        target_end = cutoff + timedelta(days=horizon_days - 1)
        timeline.append({
            "cutoff_at": cutoff_at.isoformat(),
            "target_start": cutoff.isoformat(),
            "target_end": target_end.isoformat(),
            "horizon_days": horizon_days,
            "forecast": prediction,
            "interval_lower": max(0.0, prediction - radius) if radius is not None else None,
            "interval_upper": prediction + radius if radius is not None else None,
            "interval_level": .9 if radius is not None else None,
            "interval_calibration_windows": len(errors) if radius is not None else 0,
            "actual": actual,
            "daily_actuals": [{"date": (cutoff + timedelta(days=i)).isoformat(),
                               "count": counts[cutoff + timedelta(days=i)]}
                              for i in range(horizon_days)],
            "residual": residual,
            "baseline_forecast": previous,
            "baseline_residual": baseline_residual,
        })
        errors.append(residual)
        baseline_errors.append(baseline_residual)
        cutoff += timedelta(days=horizon_days)
    n = len(errors)
    return {
        "windows": n,
        "mae": sum(abs(e) for e in errors) / n if n else None,
        "rmse": sqrt(sum(e * e for e in errors) / n) if n else None,
        "baseline_mae": sum(abs(e) for e in baseline_errors) / n if n else None,
        "undated": sum(day is None for day in dates),
        "horizon_days": horizon_days,
        "min_history_days": min_history_days,
        "timeline": timeline,
    }
