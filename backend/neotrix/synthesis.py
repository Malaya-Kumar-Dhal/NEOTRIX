"""Cross-domain opportunity hypotheses grounded in signal evidence."""
from __future__ import annotations

from hashlib import sha256
from itertools import combinations


def discover_opportunities(signals: list[dict], graph: dict | None = None, *, limit: int = 12) -> list[dict]:
    ranked = sorted(signals, key=lambda s: s.get('score', 0), reverse=True)[:15]
    results = []
    for a, b in combinations(ranked, 2):
        ea, eb = set(a.get('evidence_ids', [])), set(b.get('evidence_ids', []))
        if not ea or not eb:
            continue
        overlap = len(ea & eb) / len(ea | eb)
        # Favor independently supported bridges over near-duplicate topics.
        if overlap > .8:
            continue
        score = round((a['score'] + b['score']) / 2 * (1 - .4 * overlap), 2)
        components = {'mean_emergence': round((a['score'] + b['score']) / 2, 2),
                      'evidence_overlap_penalty': round(.4 * overlap, 4),
                      'distinct_evidence': len(ea | eb),
                      'source_diversity_proxy': max(a.get('source_diversity', 0), b.get('source_diversity', 0))}
        label = f"{a['label']} with {b['label']}"
        results.append({'id': 'opp_' + sha256(label.encode()).hexdigest()[:12], 'label': label,
                        'hypothesis': f"Investigate whether {a['label']} can enable or accelerate {b['label']}.",
                        'score': score, 'signal_ids': [a['id'], b['id']],
                        'ranking_components': components,
                        'uncertainty': 'Exploratory association; impact and feasibility require validation.',
                        'alternative_interpretation': 'Shared coverage or source bias may explain co-emergence.',
                        'evidence_ids': sorted(ea | eb), 'status': 'unverified',
                        'test': f"Compare time series for {a['label']} and {b['label']} across independent sources."})
    return sorted(results, key=lambda x: -x['score'])[:limit]
