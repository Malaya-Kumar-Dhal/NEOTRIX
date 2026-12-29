"""Walk-forward count forecasting with explicit baseline comparisons."""
from __future__ import annotations

import warnings
from math import sqrt

import numpy as np


def _predict(history: list[float], model: str) -> float:
    values = np.asarray(history, dtype=float)
    if model == "naive":
        return float(values[-1])
    if model == "mean":
        return float(np.mean(values[-min(3, len(values)):]))
    if model == "holt":
        from statsmodels.tsa.holtwinters import Holt

        return float(Holt(values, initialization_method="estimated").fit(optimized=True).forecast(1)[0])
    if model == "holt_winters":
        if len(values) < 8:
            raise ValueError("Seasonal smoothing requires at least eight periods")
        from statsmodels.tsa.holtwinters import ExponentialSmoothing

        return float(ExponentialSmoothing(values, trend="add", seasonal="add", seasonal_periods=4,
                                          initialization_method="estimated").fit(optimized=True).forecast(1)[0])
    if model == "arima":
        from statsmodels.tsa.arima.model import ARIMA

        return float(ARIMA(values, order=(1, 0, 0)).fit().forecast(1)[0])
    if model in {"xgboost", "lightgbm"}:
        if len(values) < 8:
            raise ValueError("Tree forecasts require at least eight periods")
        features = np.array([_tree_features(values, i) for i in range(3, len(values))])
        targets = values[3:]
        if model == "xgboost":
            from xgboost import XGBRegressor

            estimator = XGBRegressor(n_estimators=40, max_depth=2, learning_rate=0.05,
                                     n_jobs=1, random_state=42)
        else:
            from lightgbm import LGBMRegressor

            estimator = LGBMRegressor(n_estimators=40, max_depth=2, num_leaves=3,
                                      min_child_samples=2, verbosity=-1, n_jobs=1, random_state=42)
        estimator.fit(features, targets)
        return float(estimator.predict(_tree_features(values, len(values)).reshape(1, -1))[0])
    raise ValueError(f"Unsupported forecast model: {model}")


def _tree_features(values: np.ndarray, index: int) -> np.ndarray:
    recent = values[index - 3:index]
    return np.array([recent[-1], recent[-2], recent[-3], recent.mean(),
                     recent[-1] - recent[-2], index], dtype=float)


def compare_models(counts: list[int | float], *, min_train: int = 6,
                   models: tuple[str, ...] = ("naive", "mean", "holt", "holt_winters", "arima",
                                              "xgboost", "lightgbm")) -> dict:
    """Select by past one-step errors; report empirical residual interval.

    Training for each cutoff uses only observations before that cutoff.
    Models that cannot fit a short series are reported with their failure.
    """
    if min_train < 3 or any(x < 0 for x in counts):
        raise ValueError("Counts must be nonnegative and min_train at least three")
    if len(counts) <= min_train:
        raise ValueError("More observations than min_train are required")
    comparisons = []
    shared_cutoff = max(min_train, 8) if len(counts) > 8 and any(
        name in {"xgboost", "lightgbm"} for name in models) else min_train
    for name in models:
        errors = []
        interval_hits = []
        interval_widths = []
        warning_count = 0
        failure = None
        for cutoff in range(shared_cutoff, len(counts)):
            try:
                with warnings.catch_warnings(record=True) as caught:
                    warnings.simplefilter("always")
                    prediction = max(0.0, _predict(counts[:cutoff], name))
                warning_count += len(caught)
            except (ValueError, RuntimeError, np.linalg.LinAlgError) as exc:
                failure = str(exc)
                break
            error = float(counts[cutoff]) - prediction
            if len(errors) >= 3:
                radius = float(np.quantile(np.abs(errors), .9))
                interval_hits.append(abs(error) <= radius)
                interval_widths.append(2 * radius)
            errors.append(error)
        if failure or not errors:
            comparisons.append({"model": name, "status": "unavailable", "reason": failure})
            continue
        comparisons.append({"model": name, "status": "evaluated", "windows": len(errors),
                            "fit_warnings": warning_count,
                            "mae": round(float(np.mean(np.abs(errors))), 4),
                            "rmse": round(sqrt(float(np.mean(np.square(errors)))), 4),
                            "interval_coverage": (round(float(np.mean(interval_hits)), 4)
                                                  if interval_hits else None),
                            "interval_windows": len(interval_hits),
                            "mean_interval_width": (round(float(np.mean(interval_widths)), 4)
                                                    if interval_widths else None),
                            "residuals": [round(e, 4) for e in errors]})
    available = [item for item in comparisons if item["status"] == "evaluated"]
    if not available:
        raise ValueError("No forecast model could be evaluated")
    best = min(available, key=lambda item: (item["mae"], item["model"]))
    naive = next((item for item in available if item["model"] == "naive"), None)
    with warnings.catch_warnings(record=True) as final_warnings:
        warnings.simplefilter("always")
        prediction = max(0.0, _predict(counts, best["model"]))
    residuals = np.sort(np.abs(best["residuals"]))
    conformal_index = min(len(residuals) - 1, int(np.ceil((len(residuals) + 1) * .9)) - 1)
    radius = float(residuals[conformal_index])
    return {"selected_model": best["model"], "estimate": round(prediction, 4),
            "selected_final_fit_warnings": len(final_warnings),
            "lower": round(max(0, prediction - radius), 4), "upper": round(prediction + radius, 4),
            "interval_method": "finite-sample absolute-residual conformal quantile (exploratory under model selection)",
            "calibration_windows": len(residuals),
            "model_comparisons": comparisons,
            "baseline_comparison": ({"baseline": "naive", "baseline_mae": naive["mae"],
                                     "selected_mae": best["mae"],
                                     "measured_mae_reduction": round(naive["mae"] - best["mae"], 4),
                                     "same_windows": best["windows"] == naive["windows"]}
                                    if naive else None),
            "method": "expanding-window one-step validation; intervals calibrated on prior residuals"}


def simulate_scenarios(counts: list[float], *, horizon: int = 3, draws: int = 500,
                       models: tuple[str, ...] = ("naive", "mean", "holt", "holt_winters", "arima",
                                                  "xgboost", "lightgbm")) -> dict:
    """Bootstrap past walk-forward residuals around a selected model path."""
    if not 1 <= horizon <= 6 or not 100 <= draws <= 2000:
        raise ValueError("Scenario horizon or simulation count is out of bounds")
    comparison = compare_models(counts, models=models)
    selected = comparison["selected_model"]
    residuals = next(item["residuals"] for item in comparison["model_comparisons"]
                     if item["model"] == selected)
    rng = np.random.default_rng(42)
    paths = []
    history = list(counts)
    for step in range(horizon):
        baseline = max(0.0, _predict(history, selected))
        history.append(baseline)
        draws_at_step = np.maximum(0, baseline + rng.choice(residuals, size=draws, replace=True))
        paths.append({"step": step + 1, "adverse": round(float(np.quantile(draws_at_step, .1)), 4),
                      "baseline": round(baseline, 4),
                      "favorable": round(float(np.quantile(draws_at_step, .9)), 4),
                      "lower_90": round(float(np.quantile(draws_at_step, .05)), 4),
                      "upper_90": round(float(np.quantile(draws_at_step, .95)), 4)})
    sensitivity = {}
    for direction, factor in (("last_three_minus_10pct", .9), ("last_three_plus_10pct", 1.1)):
        changed = list(counts)
        changed[-3:] = [x * factor for x in changed[-3:]]
        sensitivity[direction] = round(max(0.0, _predict(changed, selected)), 4)
    return {"selected_model": selected, "model_comparison": comparison, "scenarios": paths,
            "sensitivity": sensitivity, "draws": draws, "seed": 42,
            "method": "residual bootstrap around selected model; scenarios are exploratory"}
