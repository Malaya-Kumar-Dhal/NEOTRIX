"""Small-sample count forecasts with explicit uncertainty."""
from __future__ import annotations

import math

from .forecast_lab import _predict, compare_models


def forecast_signals(signals: list[dict], *, horizon: int = 3, max_model_comparisons: int = 6) -> list[dict]:
    if not 1 <= max_model_comparisons <= 30:
        raise ValueError("Model comparison budget must be between 1 and 30")
    results = []
    comparisons: dict[tuple[int | float, ...], dict] = {}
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
        comparison = None
        if len(values) >= 10:
            key = tuple(values)
            if key not in comparisons:
                if sum(bool(result) for result in comparisons.values()) < max_model_comparisons:
                    try:
                        comparisons[key] = compare_models(values)
                    except ValueError:
                        comparisons[key] = {}
                else:
                    comparisons[key] = {}
            comparison = comparisons[key] or None
        recent = values[-3:]
        level = sum(recent) / len(recent)
        slope = (recent[-1] - recent[0]) / max(1, len(recent) - 1)
        year, month = map(int, keys[-1].split('-'))
        points = []
        for step in range(1, horizon + 1):
            month += 1
            if month > 12:
                year, month = year + 1, 1
            if comparison:
                if step == 1:
                    estimate = comparison['estimate']
                else:
                    estimate = max(0.0, _predict(values + [p['estimate'] for p in points], comparison['selected_model']))
                spread = (comparison['upper'] - comparison['lower']) / 2 * math.sqrt(step)
            else:
                estimate = max(0.0, level + slope * step)
                # Poisson-style uncertainty; widen for sparse history and horizon.
                spread = 1.96 * math.sqrt(max(1, estimate)) * math.sqrt(step) * (1.5 if len(values) < 3 else 1.0)
            points.append({'period': f'{year:04d}-{month:02d}', 'estimate': round(estimate, 2),
                           'lower': round(max(0, estimate - spread), 2), 'upper': round(estimate + spread, 2)})
        results.append({'id': 'fc_' + signal['id'], 'signal_id': signal['id'], 'label': signal['label'],
                        'history': history, 'forecast': points, 'evidence_ids': signal.get('evidence_ids', []),
                        'method': ('walk-forward selected count model with residual interval' if comparison else
                                   'three-period local linear count forecast with Poisson-scale interval'),
                        'model_comparison': comparison,
                        'caution': 'Exploratory forecast; sparse observations create wide intervals.'})
    return results
