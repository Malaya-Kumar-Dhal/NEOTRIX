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


def test_replay_returns_timestamped_forecasts_observations_and_prior_only_intervals():
    first = date(2025, 1, 1)
    docs = [{"published_at": (first + timedelta(days=i)).isoformat() + "T00:00:00Z",
             "observed_at": (first + timedelta(days=i)).isoformat() + "T00:00:00Z",
             "ingested_at": (first + timedelta(days=i)).isoformat() + "T00:00:00Z"}
            for i in range(24)]
    result = replay_counts(docs, horizon_days=2, min_history_days=3)
    assert result["timeline"]
    first_window = result["timeline"][0]
    assert first_window["cutoff_at"].startswith("2025-01-04T00:00:00")
    assert first_window["forecast"] == 2
    assert first_window["actual"] == 2
    assert first_window["daily_actuals"] == [{"date": "2025-01-04", "count": 1},
                                               {"date": "2025-01-05", "count": 1}]
    assert first_window["residual"] == 0
    assert first_window["interval_lower"] is None
    assert first_window["interval_upper"] is None
    assert result["timeline"][3]["interval_calibration_windows"] == 3
    assert result["timeline"][3]["interval_level"] == .9


def _first_available(doc):
    from neotrix.evaluation import _available_day

    return _available_day(doc)
