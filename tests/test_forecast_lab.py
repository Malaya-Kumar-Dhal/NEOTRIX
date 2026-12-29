import pytest
from neotrix.forecast_lab import compare_models, simulate_scenarios


def test_walk_forward_selection_and_intervals():
    result = compare_models([2, 3, 2, 4, 3, 5, 4, 6, 5, 7], models=("naive", "mean"))
    assert result["selected_model"] in {"naive", "mean"}
    assert result["lower"] <= result["estimate"] <= result["upper"]
    assert all(item["windows"] == 4 for item in result["model_comparisons"])
    assert all(item["interval_windows"] == 1 for item in result["model_comparisons"])
    assert result["baseline_comparison"]["same_windows"]
    assert result["baseline_comparison"]["measured_mae_reduction"] >= 0


def test_interval_backtest_uses_only_prior_residuals():
    prefix = [2, 3, 2, 4, 3, 5, 4, 6, 5, 7]
    first = compare_models(prefix, models=("naive",))
    extended = compare_models(prefix + [100], models=("naive",))
    assert extended["model_comparisons"][0]["residuals"][:-1] == first["model_comparisons"][0]["residuals"]
    assert extended["model_comparisons"][0]["interval_windows"] == 2


def test_short_and_invalid_series_rejected():
    with pytest.raises(ValueError):
        compare_models([1, 2, 3])
    with pytest.raises(ValueError):
        compare_models([1, 2, -1, 4, 5, 6, 7])


def test_bounded_scenarios_are_reproducible_and_ordered():
    counts = [2, 3, 2, 4, 3, 5, 4, 6, 5, 7, 6, 8]
    first = simulate_scenarios(counts, horizon=3, draws=100, models=("naive", "mean"))
    second = simulate_scenarios(counts, horizon=3, draws=100, models=("naive", "mean"))
    assert first["scenarios"] == second["scenarios"]
    assert len(first["scenarios"]) == 3
    assert all(x["adverse"] <= x["favorable"] for x in first["scenarios"])
    assert set(first["sensitivity"]) == {"last_three_minus_10pct", "last_three_plus_10pct"}
    with pytest.raises(ValueError):
        simulate_scenarios(counts, horizon=7, models=("naive",))
