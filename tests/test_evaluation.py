from datetime import date, timedelta

from aion.evaluation import replay_counts


def test_replay_excludes_undated_and_uses_only_past():
    first = date(2025, 1, 1)
    docs = [{"published_at": (first + timedelta(days=i)).isoformat() + "T00:00:00Z"} for i in range(35)]
    docs.append({"published_at": None})
    result = replay_counts(docs, horizon_days=7, min_history_days=14)
    assert result["windows"] > 0
    assert result["undated"] == 1
    assert result["mae"] == 0
