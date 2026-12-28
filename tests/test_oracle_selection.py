from aion import oracle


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
