"""Volume-normalized weak signal detection with stable lexical cluster identities."""
from __future__ import annotations

import math
import re
from collections import Counter
from datetime import datetime
from hashlib import sha256

from .signal_statistics import diagnostics, hawkes_fit

STOP = {'the', 'and', 'for', 'with', 'from', 'this', 'that', 'into', 'about', 'have', 'has', 'are', 'was', 'were', 'will', 'can', 'its', 'their', 'our', 'your', 'a', 'an', 'of', 'to', 'in', 'on', 'at', 'by', 'as', 'is', 'it', 'or', 'be', 'not', 'we'}


def terms(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z][a-z0-9-]{2,}", text.lower()) if w not in STOP}


def _date(doc: dict) -> str:
    return (doc.get('published_at') or doc.get('observed_at') or doc.get('ingested_at') or '')[:10]


def detect_signals(documents: list[dict], *, min_docs: int = 2, max_signals: int = 30,
                   candidate_terms: set[str] | None = None) -> list[dict]:
    """Cluster documents by informative terms, then score recent activity per source volume.

    The denominator uses all observations in each period, preventing ingest volume
    changes from masquerading as growth. Missing publication dates remain missing.
    """
    if not documents:
        return []
    records = [(d, terms((d.get('title') or '') + ' ' + (d.get('text') or '')))
               for d in documents if _date(d)]
    if not records:
        return []
    df = Counter(t for _, ts in records for t in ts)
    # Rare and singleton terms cannot independently establish a signal.
    candidates = [t for t, count in df.items() if count >= min_docs and count <= max(2, int(len(records) * .8))]
    if candidate_terms is not None:
        candidates = [t for t in candidates if t in candidate_terms]
    if not candidates and len(records) >= min_docs:
        candidates = [t for t, _ in df.most_common(10) if df[t] >= min_docs and
                      (candidate_terms is None or t in candidate_terms)]
    volume = Counter(_date(d)[:7] for d, _ in records)
    periods = sorted(volume)
    # Shared denominator diagnostics are independent of the term cohort. Compute
    # them once; running change point and density fits for every lexical term was
    # dominating both latency and peak allocation on year-scale datasets.
    volume_diagnostics = diagnostics([volume[p] for p in periods],
                                     [volume[p] for p in periods])
    term_hits: dict[str, list[dict]] = {term: [] for term in candidates}
    for document, words in records:
        for term in words.intersection(term_hits):
            term_hits[term].append(document)
    grouped: list[dict] = []
    for term in candidates:
        hits = term_hits[term]
        if len(hits) < min_docs:
            continue
        monthly = Counter(_date(d)[:7] for d in hits)
        previous = periods[-2] if len(periods) > 1 else None
        rates = [monthly[p] / max(1, volume[p]) for p in periods]
        current_rate = rates[-1]
        previous_rate = rates[-2] if previous else 0.0
        growth = (current_rate - previous_rate) / max(.05, previous_rate) if previous else 0.0
        acceleration = (rates[-1] - 2 * rates[-2] + rates[-3]) if len(rates) >= 3 else 0.0
        baseline = rates[:-1]
        baseline_mean = sum(baseline) / len(baseline) if baseline else current_rate
        baseline_variance = sum((r - baseline_mean) ** 2 for r in baseline) / max(1, len(baseline))
        change_point = len(rates) >= 3 and current_rate > baseline_mean + 2 * math.sqrt(baseline_variance + .01)
        sources = {d.get('source') or 'unknown' for d in hits}
        corroboration = min(1.0, len(sources) / 3)
        rarity = 1 - len(hits) / len(records)
        persistence = min(1.0, len(monthly) / 3)
        # Keep term-specific count diagnostics. Hawkes fitting is quadratic in
        # event count despite its optimizer recursion, and was repeated for every
        # signal. Bound it to a reproducible 512-event sample; retain the fit as
        # explicitly sampled metadata rather than silently dropping it.
        statistics = diagnostics([monthly[p] for p in periods], [volume[p] for p in periods])
        event_days = sorted({(datetime.fromisoformat(_date(d)).date() -
                              datetime.fromisoformat(_date(hits[0])).date()).days for d in hits})
        sampled_days = event_days if len(event_days) <= 512 else event_days[::max(1, len(event_days) // 512)][:512]
        statistics['hawkes'] = hawkes_fit(sampled_days) if len(sampled_days) >= 10 else None
        if len(event_days) > len(sampled_days):
            statistics['hawkes_sample'] = {'used': len(sampled_days), 'available': len(event_days),
                                           'method': 'evenly spaced deterministic sample'}
        novelty = rarity * .45 + max(0, growth) / (1 + max(0, growth)) * .35 + corroboration * .2
        components = {'novelty': round(25 * novelty, 2),
                      'growth': round(20 * min(1.0, max(0, growth)), 2),
                      'corroboration': round(18 * corroboration, 2),
                      'persistence': round(12 * persistence, 2),
                      'frequency': round(10 * current_rate, 2),
                      'acceleration': round(10 * min(1.0, max(0, acceleration)), 2),
                      'change_point': 5 if change_point else 0}
        score = round(100 * (.25 * novelty + .20 * min(1.0, max(0, growth)) + .18 * corroboration + .12 * persistence + .10 * current_rate + .10 * min(1.0, max(0, acceleration)) + .05 * change_point), 2)
        evidence = sorted({d['id'] for d in hits if d.get('id')})
        grouped.append({'id': 'sig_' + sha256(term.encode()).hexdigest()[:12], 'label': term,
                        'score': score, 'novelty': round(novelty, 4), 'growth': round(growth, 4),
                        'score_components': components,
                        'uncertainty': 'limited source diversity' if len(sources) < 2 else 'exploratory association',
                        'acceleration': round(acceleration, 4), 'change_point': change_point,
                        'statistics': statistics,
                        'source_diversity': len(sources), 'first_seen': min(_date(d) for d in hits),
                        'last_seen': max(_date(d) for d in hits), 'monthly_counts': dict(sorted(monthly.items())),
                        'monthly_source_volume': dict(sorted(volume.items())), 'evidence_ids': evidence,
                        'lifecycle': 'growth' if growth > .2 else 'decline' if growth < -.2 else 'stable',
                        'method': 'term cohort; monthly volume-normalized frequency'})
    grouped.sort(key=lambda x: (-x['score'], x['label']))
    return grouped[:max_signals]


def match_cluster_lifecycle(previous: list[dict], current: list[dict]) -> list[dict]:
    """Assign stable IDs through Jaccard evidence overlap and report birth/revival."""
    old = {item['id']: item for item in previous}
    for item in current:
        same = old.get(item['id'])
        if same:
            old_ids = set(same.get('evidence_ids', []))
            new_ids = set(item.get('evidence_ids', []))
            overlap = len(old_ids & new_ids) / max(1, len(old_ids | new_ids))
            item['lifecycle'] = ('revival' if same.get('lifecycle') == 'dormant' and new_ids else
                                 'growth' if len(new_ids) > len(old_ids) else
                                 'decline' if len(new_ids) < len(old_ids) else 'stable')
            item['continuity'] = round(overlap, 4)
        else:
            item['lifecycle'] = 'birth'
            item['continuity'] = 0.0
    return current
