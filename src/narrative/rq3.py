"""Event-level priced-in regression.

Narrative momentum does not vary inside an event, so the regression is one row per event.
HC1 standard errors. With fewer than the frozen minimum, the fit is descriptive.
"""

from __future__ import annotations

import numpy as np


def ols_hc1(y: np.ndarray, x: np.ndarray) -> dict:
    """OLS with HC1 covariance. x includes a column of ones."""
    y = np.asarray(y, dtype=np.float64).reshape(-1)
    x = np.asarray(x, dtype=np.float64)
    n, k = x.shape
    if n <= k:
        raise ValueError("need more events than regressors to fit RQ3")
    beta = np.linalg.lstsq(x, y, rcond=None)[0]
    fitted = x @ beta
    resid = y - fitted
    xtx_inv = np.linalg.pinv(x.T @ x)
    leverage = np.sum((x @ xtx_inv) * x, axis=1)
    adjustment = n / (n - k)
    weights = adjustment * (resid**2) / np.maximum(1.0 - leverage, 1e-8)
    meat = x.T @ (x * weights[:, None])
    covariance = xtx_inv @ meat @ xtx_inv
    se = np.sqrt(np.clip(np.diag(covariance), 0, None))
    with np.errstate(divide="ignore", invalid="ignore"):
        t_stats = np.where(se > 0, beta / se, np.nan)
    return {
        "beta": beta,
        "se": se,
        "t": t_stats,
        "n": int(n),
        "fitted": fitted,
        "resid": resid,
    }


def priced_in_design(frame_rows: list[dict]) -> tuple[np.ndarray, np.ndarray, list[str]]:
    """Columns: intercept, attention_z, novelty, source_entropy, leader_return, btc_forward."""
    names = ["intercept", "attention_z", "novelty", "source_entropy", "leader_return_t0_td", "btc_forward"]
    y = []
    x = []
    for row in frame_rows:
        y.append(row["laggard_basket_forward"])
        x.append(
            [
                1.0,
                row["attention_z"],
                row["novelty"],
                row["source_entropy"],
                row["leader_return_t0_td"],
                row["btc_forward"],
            ]
        )
    return np.asarray(y), np.asarray(x), names


def fit_priced_in(rows: list[dict], min_events_for_claim: int = 30) -> dict:
    y, x, names = priced_in_design(rows)
    fit = ols_hc1(y, x)
    # Restricted model drops attention and novelty so the writeup can see whether they shrink.
    keep = [0, 3, 4, 5]
    restricted = ols_hc1(y, x[:, keep])
    claimed = len(rows) >= min_events_for_claim
    return {
        "names": names,
        "beta": fit["beta"].tolist(),
        "se": fit["se"].tolist(),
        "t": fit["t"].tolist(),
        "restricted_names": [names[i] for i in keep],
        "restricted_beta": restricted["beta"].tolist(),
        "n": fit["n"],
        "significance_claimed": claimed,
        "label": "claim" if claimed else "descriptive_only",
        "attention_coef": float(fit["beta"][1]),
        "novelty_coef": float(fit["beta"][2]),
        "leader_coef": float(fit["beta"][4]),
    }
