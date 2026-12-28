"""Restricted declarative analytical pipelines with real computed outputs."""
from __future__ import annotations

from typing import Any, Literal

import numpy as np
import polars as pl
from pydantic import BaseModel, Field, model_validator


class Step(BaseModel):
    op: Literal["filter", "aggregate", "feature_ratio", "regression", "classification",
                "clustering", "anomaly", "forecast", "simulation", "optimize"]
    column: str | None = None
    target: str | None = None
    features: list[str] = Field(default_factory=list, max_length=20)
    by: list[str] = Field(default_factory=list, max_length=5)
    comparator: Literal["eq", "ne", "gt", "ge", "lt", "le"] | None = None
    value: float | str | None = None
    numerator: str | None = None
    denominator: str | None = None
    output: str | None = None
    horizon: int = Field(default=1, ge=1, le=12)
    tune: bool = False


class SolutionSpec(BaseModel):
    title: str = Field(min_length=3, max_length=200)
    input_columns: list[str] = Field(min_length=1, max_length=100)
    steps: list[Step] = Field(min_length=1, max_length=20)
    max_rows: int = Field(default=10000, ge=1, le=10000)

    @model_validator(mode="after")
    def validate_steps(self):
        if len(set(self.input_columns)) != len(self.input_columns):
            raise ValueError("Input columns must be unique")
        for step in self.steps:
            if step.op == "filter" and not (step.column and step.comparator and step.value is not None):
                raise ValueError("Filter requires column, comparator, and value")
            if step.op == "aggregate" and not (step.column and step.by):
                raise ValueError("Aggregation requires column and grouping columns")
            if step.op == "feature_ratio" and not (step.numerator and step.denominator and step.output):
                raise ValueError("Ratio feature requires numerator, denominator, and output")
            if step.op in {"regression", "classification"} and not (step.target and step.features):
                raise ValueError("Supervised models require a target and features")
            if step.op in {"clustering", "anomaly", "optimize"} and not step.features:
                raise ValueError("This operation requires features")
            if step.op in {"forecast", "simulation"} and not step.column:
                raise ValueError("This operation requires a numeric column")
        return self


def _matrix(frame: pl.DataFrame, columns: list[str]) -> np.ndarray:
    missing = set(columns) - set(frame.columns)
    if missing:
        raise ValueError(f"Missing columns: {sorted(missing)}")
    matrix = frame.select(columns).to_numpy().astype(float)
    if not np.isfinite(matrix).all():
        raise ValueError("Model inputs must be finite numeric values")
    return matrix


def execute_pipeline(spec: SolutionSpec, rows: list[dict[str, Any]]) -> dict:
    if len(rows) > spec.max_rows:
        raise ValueError("Input exceeds solution row limit")
    if not rows:
        raise ValueError("At least one input row is required")
    frame = pl.DataFrame(rows)
    missing = set(spec.input_columns) - set(frame.columns)
    if missing:
        raise ValueError(f"Missing input columns: {sorted(missing)}")
    outputs: list[dict] = []
    for step in spec.steps:
        if step.op == "filter":
            if step.column not in frame.columns:
                raise ValueError(f"Missing column: {step.column}")
            left, right = pl.col(step.column), pl.lit(step.value)
            predicate = {"eq": left == right, "ne": left != right, "gt": left > right,
                         "ge": left >= right, "lt": left < right, "le": left <= right}[step.comparator]
            frame = frame.filter(predicate)
            outputs.append({"op": "filter", "rows": frame.height})
        elif step.op == "aggregate":
            _matrix(frame, [step.column])
            if set(step.by) - set(frame.columns):
                raise ValueError("Missing grouping column")
            frame = frame.group_by(step.by).agg(pl.col(step.column).mean().alias(f"mean_{step.column}"))
            outputs.append({"op": "aggregate", "rows": frame.height})
        elif step.op == "feature_ratio":
            _matrix(frame, [step.numerator, step.denominator])
            frame = frame.with_columns(pl.when(pl.col(step.denominator) != 0)
                                       .then(pl.col(step.numerator) / pl.col(step.denominator))
                                       .otherwise(None).alias(step.output))
            outputs.append({"op": "feature_ratio", "column": step.output})
        elif step.op in {"regression", "classification"}:
            from sklearn.linear_model import LinearRegression, LogisticRegression, Ridge
            from sklearn.metrics import accuracy_score, mean_absolute_error
            from sklearn.model_selection import train_test_split

            x, y = _matrix(frame, step.features), _matrix(frame, [step.target]).ravel()
            if len(y) < 6:
                raise ValueError("Supervised evaluation requires at least six rows")
            x_train, x_test, y_train, y_test = train_test_split(x, y, test_size=.3, random_state=42)
            tuning = None
            can_tune = len(y_train) >= 8 and (step.op == "regression" or
                        min(np.unique(y_train, return_counts=True)[1]) >= 3)
            if step.tune and can_tune:
                import optuna
                from sklearn.model_selection import cross_val_score

                optuna.logging.set_verbosity(optuna.logging.WARNING)

                def objective(trial, *, operation=step.op, features=x_train, targets=y_train):
                    strength = trial.suggest_float("strength", 1e-3, 1e2, log=True)
                    candidate = (Ridge(alpha=strength) if operation == "regression" else
                                 LogisticRegression(C=strength, max_iter=200))
                    metric_name = "neg_mean_absolute_error" if operation == "regression" else "accuracy"
                    return float(cross_val_score(candidate, features, targets, cv=3,
                                                 scoring=metric_name, n_jobs=1).mean())

                study = optuna.create_study(direction="maximize", sampler=optuna.samplers.TPESampler(seed=42))
                study.optimize(objective, n_trials=8, show_progress_bar=False)
                strength = study.best_params["strength"]
                model = (Ridge(alpha=strength) if step.op == "regression" else
                         LogisticRegression(C=strength, max_iter=200))
                tuning = {"trials": 8, "selected_strength": round(strength, 5),
                          "cross_validation_score": round(study.best_value, 5)}
            else:
                model = LinearRegression() if step.op == "regression" else LogisticRegression(max_iter=200)
            model.fit(x_train, y_train)
            predicted = model.predict(x_test)
            metric = mean_absolute_error(y_test, predicted) if step.op == "regression" else accuracy_score(y_test, predicted)
            outputs.append({"op": step.op, "metric": "mae" if step.op == "regression" else "accuracy",
                            "value": round(float(metric), 5), "test_rows": len(y_test),
                            "predictions": predicted.tolist(), "tuning": tuning})
        elif step.op == "clustering":
            from sklearn.cluster import KMeans

            x = _matrix(frame, step.features)
            if len(x) < 3:
                raise ValueError("Clustering requires at least three rows")
            labels = KMeans(n_clusters=min(3, len(x) - 1), random_state=42, n_init=10).fit_predict(x)
            frame = frame.with_columns(pl.Series("cluster", labels))
            outputs.append({"op": "clustering", "clusters": len(set(labels))})
        elif step.op == "anomaly":
            from sklearn.ensemble import IsolationForest

            x = _matrix(frame, step.features)
            labels = IsolationForest(contamination="auto", random_state=42).fit_predict(x)
            frame = frame.with_columns(pl.Series("is_anomaly", labels == -1))
            outputs.append({"op": "anomaly", "flagged": int(sum(labels == -1))})
        elif step.op == "forecast":
            from .forecast_lab import compare_models

            values = _matrix(frame, [step.column]).ravel().tolist()
            outputs.append({"op": "forecast", **compare_models(values, min_train=min(6, len(values) - 1))})
        elif step.op == "simulation":
            values = _matrix(frame, [step.column]).ravel()
            rng = np.random.default_rng(42)
            draws = rng.choice(values, size=(1000, step.horizon), replace=True).sum(axis=1)
            outputs.append({"op": "simulation", "draws": 1000, "horizon": step.horizon,
                            "mean": round(float(draws.mean()), 5),
                            "p05": round(float(np.quantile(draws, .05)), 5),
                            "p95": round(float(np.quantile(draws, .95)), 5)})
        elif step.op == "optimize":
            x = _matrix(frame, step.features)
            best = int(np.argmax(x.sum(axis=1)))
            outputs.append({"op": "optimize", "selected_row": best,
                            "objective": round(float(x[best].sum()), 5)})
    return {"title": spec.title, "status": "executed", "input_rows": len(rows),
            "output_rows": frame.height, "steps": outputs, "table": frame.head(100).to_dicts()}
