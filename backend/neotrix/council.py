"""Independent deterministic reviewer lenses for hypothesis verification."""
from __future__ import annotations


def verify_opportunities(opportunities: list[dict], documents: list[dict]) -> list[dict]:
    by_id = {d['id']: d for d in documents}
    reviewed = []
    for item in opportunities:
        cited = [by_id[x] for x in item.get('evidence_ids', []) if x in by_id]
        sources = {d.get('source') for d in cited if d.get('source')}
        dated = sum(bool(d.get('published_at')) for d in cited)
        checks = [
            {'reviewer': 'provenance', 'pass': len(cited) >= 2, 'detail': f'{len(cited)} source records found'},
            {'reviewer': 'corroboration', 'pass': len(sources) >= 2, 'detail': f'{len(sources)} distinct sources'},
            {'reviewer': 'temporal', 'pass': dated >= 2, 'detail': f'{dated} publication timestamps'},
        ]
        passed = sum(c['pass'] for c in checks)
        reviewed.append({**item, 'reviews': checks, 'verification_score': round(passed / len(checks), 4),
                         'status': 'supported' if passed == 3 else 'needs_validation'})
    return reviewed
