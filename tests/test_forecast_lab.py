import pytest
from aion.forecast_lab import compare_models


def test_walk_forward_selection_and_intervals():
    result = compare_models([2, 3, 2, 4, 3, 5, 4, 6, 5, 7], models=("naive", "mean"))
    assert result["selected_model"] in {"naive", "mean"}
    assert result["lower"] <= result["estimate"] <= result["upper"]
    assert all(item["windows"] == 4 for item in result["model_comparisons"])


def test_short_and_invalid_series_rejected():
    with pytest.raises(ValueError):
        compare_models([1, 2, 3])
    with pytest.raises(ValueError):
        compare_models([1, 2, -1, 4, 5, 6, 7])
