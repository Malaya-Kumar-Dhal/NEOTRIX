from neotrix.signal_statistics import bayesian_change_probability, diagnostics, hawkes_fit


def test_change_and_burst_diagnostics_are_computed():
    result = diagnostics([1, 1, 1, 1, 8, 9, 8, 9], [10] * 8)
    assert 0 <= result["bocpd_probability"] <= 1
    assert result["kleinberg"]["active"]
    assert result["cusum"]["triggered"]
    assert result["outliers"] is not None
    assert result["pelt_breakpoints"][-1] == 8
    assert bayesian_change_probability([1, 2]) is None


def test_hawkes_requires_sufficient_distinct_event_times():
    assert hawkes_fit([1, 2, 3]) is None
    assert hawkes_fit([1, 1, 2, 3, 4, 5]) is None
