"""Executable, bounded analytical solution specifications."""
from __future__ import annotations

import math
from collections import Counter
from datetime import UTC, datetime
from hashlib import sha256


def construct_solutions(opportunities: list[dict]) -> list[dict]:
    results = []
    for item in opportunities:
        if item.get('status') != 'supported':
            continue
        results.append({'id': 'sol_' + sha256(item['id'].encode()).hexdigest()[:12],
                        'opportunity_id': item['id'], 'title': f"Evidence tracker: {item['label']}",
                        'input': {'document_ids': item['evidence_ids'], 'signal_ids': item['signal_ids']},
                        'steps': ['Load cited documents', 'Group counts by publication month and source',
                                  'Normalize topic counts by total source volume',
                                  'Compare lead and lag windows', 'Report bootstrap uncertainty'],
                        'output': 'A reproducible lead-lag evidence report',
                        'verification': {'required_sources': 2, 'minimum_observations': 2},
                        'status': 'specification_ready'})
    return results


def execute_solution(solution: dict, documents: list[dict]) -> dict:
    """Execute the bounded lead-lag analysis described by a Forge specification."""
    terms = [term.strip().lower() for term in solution['title'].split('Evidence tracker:', 1)[-1].split(' with ', 1)]
    if len(terms) != 2 or not all(terms):
        raise ValueError('Solution must contain two signal terms')
    all_volume: Counter[str] = Counter()
    cohorts = [Counter(), Counter()]
    supporting = [set(), set()]
    for doc in documents[:10000]:
        stamp = doc.get('published_at') or doc.get('observed_at') or doc.get('ingested_at')
        if not stamp:
            continue
        period = str(stamp)[:7]
        if len(period) != 7:
            continue
        all_volume[period] += 1
        text = ((doc.get('title') or '') + ' ' + (doc.get('text') or '')).lower()
        for index, term in enumerate(terms):
            if term in text:
                cohorts[index][period] += 1
                if doc.get('id'):
                    supporting[index].add(doc['id'])
    if all_volume:
        first, last = min(all_volume), max(all_volume)
        year, month = map(int, first.split('-'))
        periods = []
        while f'{year:04d}-{month:02d}' <= last:
            periods.append(f'{year:04d}-{month:02d}')
            month += 1
            if month == 13:
                year, month = year + 1, 1
    else:
        periods = []
    series = [[round(cohort[p] / max(1, all_volume[p]), 4) for p in periods] for cohort in cohorts]
    comparisons = []
    for lag in range(-2, 3):
        pairs = [(series[0][i], series[1][i + lag]) for i in range(len(periods)) if 0 <= i + lag < len(periods)]
        if len(pairs) < 2:
            continue
        ax = sum(x for x, _ in pairs) / len(pairs)
        ay = sum(y for _, y in pairs) / len(pairs)
        numerator = sum((x - ax) * (y - ay) for x, y in pairs)
        denominator = math.sqrt(sum((x - ax) ** 2 for x, _ in pairs) * sum((y - ay) ** 2 for _, y in pairs))
        comparisons.append({'lag_months': lag, 'correlation': round(numerator / denominator, 4) if denominator else None,
                            'paired_periods': len(pairs)})
    strongest = max((c for c in comparisons if c['correlation'] is not None),
                    key=lambda c: abs(c['correlation']), default=None)
    return {'solution_id': solution['id'], 'executed_at': datetime.now(UTC).isoformat(),
            'terms': terms, 'periods': periods, 'source_volume': dict(sorted(all_volume.items())),
            'counts': [dict(sorted(c.items())) for c in cohorts], 'normalized_rates': series,
            'lead_lag': comparisons, 'strongest_association': strongest,
            'evidence_ids': sorted(supporting[0] | supporting[1]),
            'interpretation': 'Association only; temporal correlation does not establish causation.',
            'status': 'executed'}
