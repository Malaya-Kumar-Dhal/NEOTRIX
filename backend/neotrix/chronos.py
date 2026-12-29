"""Time travel and source-grounded hybrid retrieval."""
from collections import Counter
from datetime import UTC, datetime, timedelta

from .storage import Store


def query(store: Store, question: str, as_of: str | None = None, limit: int = 20) -> list[dict]:
    tokens = [word for word in question.replace('"', ' ').split() if len(word) > 2]
    if not tokens:
        return store.list_documents(limit=limit, as_of=as_of)
    candidates = store.list_documents(limit=10000, as_of=as_of)
    if not candidates:
        return []
    try:
        lexical = store.list_documents(limit=1000, as_of=as_of, query=" OR ".join(tokens))
    except Exception:  # noqa: BLE001 - malformed FTS input falls back to a safe scan
        terms = [x.lower() for x in tokens]
        lexical = [d for d in candidates if any(t in (d["title"] + " " + d["text"]).lower() for t in terms)]
    # Sparse semantic retrieval is fitted lazily on the time-filtered corpus.
    # Char n-grams recover related surface forms and misspellings while keeping
    # the default installation CPU-only and free of model downloads.
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.metrics.pairwise import linear_kernel

    corpus = [(d["title"] + " " + d["text"])[:10000] for d in candidates]
    vectorizer = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), min_df=1, max_features=50000)
    matrix = vectorizer.fit_transform(corpus + [question])
    similarities = linear_kernel(matrix[-1], matrix[:-1]).ravel()
    semantic = sorted(range(len(candidates)), key=lambda i: similarities[i], reverse=True)
    scores: dict[str, float] = {}
    for rank, doc in enumerate(lexical):
        scores[doc["id"]] = scores.get(doc["id"], 0) + 1 / (60 + rank + 1)
    for rank, index in enumerate(semantic[:max(limit * 5, 100)]):
        if similarities[index] <= 0:
            break
        key = candidates[index]["id"]
        scores[key] = scores.get(key, 0) + 1 / (60 + rank + 1)
    # Dense results are an additional independent ranking once the persistent
    # BGE index has been built. The SQLite availability filter remains final.
    from .dense_memory import DenseMemory

    memory = DenseMemory(store)
    try:
        dense = memory.search(question, as_of=as_of, limit=max(limit * 5, 100))
        for rank, doc in enumerate(dense):
            scores[doc["id"]] = scores.get(doc["id"], 0) + 1 / (60 + rank + 1)
    finally:
        memory.close()
    by_id = {d["id"]: d for d in candidates}
    feedback_weight = store.active_ranking_config()["retrieval_feedback_weight"]
    if feedback_weight:
        ratings = store.feedback_ratings("document")
        for identity in scores:
            scores[identity] += feedback_weight * ratings.get(identity, 0.0)
    return [by_id[key] for key in sorted(scores, key=scores.get, reverse=True)[:limit]]


def changes(store: Store, days: int = 30, as_of: str | None = None) -> dict:
    end = datetime.fromisoformat(as_of) if as_of else datetime.now(UTC)
    if end.tzinfo is None:
        end = end.replace(tzinfo=UTC)
    end = end.astimezone(UTC)
    start = end - timedelta(days=days)
    docs = store.list_documents(limit=10000, as_of=end.isoformat())
    recent = [d for d in docs if start.isoformat() <= d["observed_at"] <= end.isoformat()]
    before = [d for d in docs if d["observed_at"] < start.isoformat()]
    current = Counter(k for d in recent for k in d["metadata"].get("keywords", []))
    baseline = Counter(k for d in before for k in d["metadata"].get("keywords", []))
    emerging = [{"term": term, "current": count, "previous": baseline[term],
                 "evidence_ids": [d["id"] for d in recent if term in d["metadata"].get("keywords", [])]}
                for term, count in current.most_common(30)]
    return {"window_start": start.isoformat(), "window_end": end.isoformat(),
            "recent_documents": len(recent), "previous_documents": len(before), "topics": emerging}
