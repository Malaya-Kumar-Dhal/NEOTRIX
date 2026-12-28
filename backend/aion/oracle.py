"""Small-sample count forecasts with explicit uncertainty."""
from __future__ import annotations

import math


def forecast_signals(signals: list[dict], *, horizon: int = 3) -> list[dict]:
    results = []
    for signal in signals:
        history = signal.get('monthly_counts', {})
        observed = sorted(signal.get('monthly_source_volume') or history)
        if not observed:
            continue
        year, month = map(int, observed[0].split('-'))
        keys = []
        while f'{year:04d}-{month:02d}' <= observed[-1]:
            keys.append(f'{year:04d}-{month:02d}')
            month += 1
            if month == 13:
                year, month = year + 1, 1
        values = [history.get(k, 0) for k in keys]
        if not values:
            continue
        recent = values[-3:]
        level = sum(recent) / len(recent)
        slope = (recent[-1] - recent[0]) / max(1, len(recent) - 1)
        year, month = map(int, keys[-1].split('-'))
        points = []
        for step in range(1, horizon + 1):
            month += 1
            if month > 12:
                year, month = year + 1, 1
            estimate = max(0.0, level + slope * step)
            # Poisson-style uncertainty; widen for sparse history and horizon.
            spread = 1.96 * math.sqrt(max(1, estimate)) * math.sqrt(step) * (1.5 if len(values) < 3 else 1.0)
            points.append({'period': f'{year:04d}-{month:02d}', 'estimate': round(estimate, 2),
                           'lower': round(max(0, estimate - spread), 2), 'upper': round(estimate + spread, 2)})
        results.append({'id': 'fc_' + signal['id'], 'signal_id': signal['id'], 'label': signal['label'],
                        'history': history, 'forecast': points, 'evidence_ids': signal.get('evidence_ids', []),
                        'method': 'three-period local linear count forecast with Poisson-scale interval',
                        'caution': 'Exploratory forecast; sparse observations create wide intervals.'})
    return results
