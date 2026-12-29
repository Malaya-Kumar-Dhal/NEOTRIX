from datetime import date, timedelta

from neotrix.evaluation import replay_counts


def test_replay_excludes_undated_and_uses_only_past():
    first = date(2025, 1, 1)
    docs = [{"published_at": (first + timedelta(days=i)).isoformat() + "T00:00:00Z"} for i in range(35)]
    docs.append({"published_at": None})
    result = replay_counts(docs, horizon_days=7, min_history_days=14)
    assert result["windows"] > 0
    assert result["undated"] == 1
    assert result["mae"] == 0


def test_replay_uses_late_ingestion_as_availability():
    first = date(2025, 1, 1)
    docs = [{"published_at": (first + timedelta(days=i)).isoformat() + "T00:00:00Z",
             "ingested_at": (first + timedelta(days=i + 10)).isoformat() + "T00:00:00Z"}
            for i in range(35)]
    late = replay_counts(docs, horizon_days=7, min_history_days=14)
    published_only = replay_counts([{"published_at": d["published_at"]} for d in docs],
                                   horizon_days=7, min_history_days=14)
    assert late["windows"] == published_only["windows"]
    assert late["mae"] == 0
    assert _first_available(docs[0]) == date(2025, 1, 11)


def _first_available(doc):
    from neotrix.evaluation import _available_day

    return _available_day(doc)
