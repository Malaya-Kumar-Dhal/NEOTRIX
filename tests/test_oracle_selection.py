from neotrix import oracle


def test_long_signal_uses_walk_forward_selection(monkeypatch):
    calls = []
    monkeypatch.setattr(oracle, "compare_models", lambda counts: {"selected_model": "naive", "estimate": 8,
                        "lower": 6, "upper": 10, "model_comparisons": []})
    monkeypatch.setattr(oracle, "_predict", lambda counts, model: calls.append((counts, model)) or counts[-1])
    history = {f"2024-{month:02d}": month for month in range(1, 11)}
    result = oracle.forecast_signals([{"id": "s", "label": "Signal", "monthly_counts": history}])[0]
    assert result["model_comparison"]["selected_model"] == "naive"
    assert result["forecast"][0]["estimate"] == 8
    assert len(calls) == 2


def test_oracle_reuses_equal_monthly_histories(monkeypatch):
    calls = []

    def compare(values):
        calls.append(tuple(values))
        return {"selected_model": "naive", "estimate": 3.0, "lower": 1.0, "upper": 5.0}

    monkeypatch.setattr(oracle, "compare_models", compare)
    history = {f"2024-{month:02d}": month for month in range(1, 13)}
    signals = [{"id": name, "label": name, "monthly_counts": history} for name in ("one", "two")]

    results = oracle.forecast_signals(signals, horizon=1)

    assert len(results) == 2
    assert len(calls) == 1


def test_oracle_bounds_full_model_comparisons(monkeypatch):
    calls = []

    def compare(values):
        calls.append(tuple(values))
        return {"selected_model": "naive", "estimate": float(values[-1]), "lower": 0.0,
                "upper": float(values[-1] + 1)}

    monkeypatch.setattr(oracle, "compare_models", compare)
    signals = []
    for index in range(4):
        history = {f"2024-{month:02d}": month + index for month in range(1, 13)}
        signals.append({"id": str(index), "label": str(index), "monthly_counts": history})

    results = oracle.forecast_signals(signals, max_model_comparisons=2)

    assert len(calls) == 2
    assert sum(item["model_comparison"] is not None for item in results) == 2
    assert len(results) == 4
