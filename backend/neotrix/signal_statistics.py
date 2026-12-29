"""Statistical event-stream diagnostics for RADAR, with explicit sample gates."""
from __future__ import annotations

from math import exp, lgamma, log

import numpy as np
from scipy.optimize import minimize
from sklearn.ensemble import IsolationForest
from sklearn.neighbors import LocalOutlierFactor


def bayesian_change_probability(counts: list[int], *, hazard: float = .05) -> float | None:
    """Gamma-Poisson Bayesian online change point probability at the last count."""
    if len(counts) < 3 or any(x < 0 for x in counts) or not 0 < hazard < 1:
        return None
    probabilities = np.array([1.0])
    alpha, beta = np.array([1.0]), np.array([1.0])
    prior_alpha, prior_beta = 1.0, 1.0
    change = 0.0
    for count in counts:
        predictive = np.exp(np.array([lgamma(count + a) - lgamma(a) - lgamma(count + 1)
                            + a * log(b / (b + 1)) + count * log(1 / (b + 1))
                            for a, b in zip(alpha, beta)]))
        prior = exp(lgamma(count + prior_alpha) - lgamma(prior_alpha) - lgamma(count + 1)
                    + prior_alpha * log(prior_beta / (prior_beta + 1))
                    + count * log(1 / (prior_beta + 1)))
        next_probabilities = np.concatenate(([hazard * prior], probabilities * (1 - hazard) * predictive))
        total = next_probabilities.sum()
        probabilities = next_probabilities / total if total else np.full_like(next_probabilities, 1 / len(next_probabilities))
        change = float(probabilities[0])
        alpha = np.concatenate(([prior_alpha + count], alpha + count))
        beta = np.concatenate(([prior_beta + 1], beta + 1))
    return round(change, 5)


def kleinberg_burst(counts: list[int], volumes: list[int]) -> dict | None:
    """Two-state Poisson burst Viterbi path with a transition penalty."""
    if len(counts) < 3 or len(counts) != len(volumes) or any(v <= 0 for v in volumes):
        return None
    baseline = max(sum(counts) / sum(volumes), 1e-6)
    rates = [baseline, min(1.0, baseline * 2)]
    penalty = log(len(counts) + 1)
    costs = [0.0, penalty]
    paths = [[], []]
    for count, volume in zip(counts, volumes):
        next_costs, next_paths = [], []
        for state, rate in enumerate(rates):
            likelihood = rate * volume - count * log(max(rate * volume, 1e-12)) + lgamma(count + 1)
            previous = min(range(2), key=lambda old: costs[old] + (penalty if old != state else 0))
            next_costs.append(costs[previous] + (penalty if previous != state else 0) + likelihood)
            next_paths.append(paths[previous] + [state])
        costs, paths = next_costs, next_paths
    best = min(range(2), key=lambda state: costs[state])
    return {"active": bool(paths[best][-1]), "burst_periods": sum(paths[best]),
            "state_path": paths[best]}


def cusum_upward(rates: list[float]) -> dict | None:
    if len(rates) < 4:
        return None
    baseline = np.asarray(rates[:max(3, len(rates) // 2)], dtype=float)
    mean, deviation = float(baseline.mean()), max(float(baseline.std()), .01)
    allowance = .5 * deviation
    cumulative = 0.0
    for value in rates:
        cumulative = max(0.0, cumulative + value - mean - allowance)
    return {"statistic": round(cumulative, 5), "threshold": round(3 * deviation, 5),
            "triggered": cumulative > 3 * deviation}


def density_anomalies(rates: list[float]) -> dict | None:
    if len(rates) < 6:
        return None
    values = np.asarray(rates).reshape(-1, 1)
    isolation = IsolationForest(random_state=42, contamination="auto").fit_predict(values)
    lof = (LocalOutlierFactor(n_neighbors=min(5, len(rates) - 1)).fit_predict(values)
           if len(np.unique(values)) >= 3 else None)
    return {"latest_isolation_forest": bool(isolation[-1] == -1),
            "latest_lof": bool(lof[-1] == -1) if lof is not None else None}


def hawkes_fit(event_times: list[float]) -> dict | None:
    """Fit a stationary exponential Hawkes process by bounded likelihood."""
    if len(event_times) < 6:
        return None
    times = np.sort(np.asarray(event_times, dtype=float))
    if np.any(np.diff(times) <= 0):
        return None
    duration = float(times[-1] - times[0])
    if duration <= 0:
        return None
    times -= times[0]

    def loss(params):
        mu, alpha, beta = params
        if mu <= 0 or alpha < 0 or beta <= alpha:
            return 1e12
        # Recursive exponential-kernel update is algebraically equivalent to
        # summing every previous event, while reducing each objective pass from
        # quadratic to linear time. Optimizers evaluate this hundreds of times
        # for each RADAR term on larger datasets.
        log_intensity = 0.0
        excitation = 0.0
        previous = float(times[0])
        for index, stamp in enumerate(times):
            stamp = float(stamp)
            if index:
                excitation *= exp(-beta * (stamp - previous))
            log_intensity += log(mu + excitation)
            excitation += alpha
            previous = stamp
        compensator = mu * duration + (alpha / beta) * sum(1 - exp(-beta * (duration - stamp)) for stamp in times[:-1])
        return compensator - log_intensity

    rate = len(times) / duration
    result = minimize(loss, [rate * .5, rate * .25, rate], method="Nelder-Mead",
                      options={"maxiter": 300})
    mu, alpha, beta = map(float, result.x)
    if not result.success or mu <= 0 or alpha < 0 or beta <= alpha:
        return None
    return {"baseline_intensity": round(mu, 5), "excitation": round(alpha, 5),
            "decay": round(beta, 5), "branching_ratio": round(alpha / beta, 5),
            "negative_log_likelihood": round(float(result.fun), 5)}


def diagnostics(counts: list[int], volumes: list[int]) -> dict:
    if len(counts) != len(volumes):
        raise ValueError("Counts and volumes must align")
    rates = [count / max(1, volume) for count, volume in zip(counts, volumes)]
    pelt = None
    if len(rates) >= 4:
        import ruptures as rpt

        pelt = rpt.Pelt(model="l2", min_size=2).fit(np.asarray(rates).reshape(-1, 1)).predict(pen=.01)
    return {"bocpd_probability": bayesian_change_probability(counts),
            "kleinberg": kleinberg_burst(counts, volumes),
            "cusum": cusum_upward(rates), "pelt_breakpoints": pelt,
            "outliers": density_anomalies(rates)}
