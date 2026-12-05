from __future__ import annotations

from pathlib import Path
import re
import math

import numpy as np
import pandas as pd

MODEL_ALIASES = {
    "Persistence": ("Persistence", "persistence", "persistence_prediction",
                    "prediction_persistence", "pred_persistence"),
    "SeasonalNaive_24h": ("SeasonalNaive_24h", "seasonalnaive_24h",
                          "seasonal_naive_24h", "seasonal naive 24h",
                          "prediction_seasonalnaive_24h", "pred_seasonalnaive_24h"),
    "LinearAR": ("LinearAR", "linear_ar", "linear ar",
                 "prediction_linearar", "pred_linearar"),
}
TIME_ALIASES = ("observed_at", "timestamp", "time", "datetime", "date", "observation_time")
ACTUAL_ALIASES = ("actual", "observed", "observed_value", "y_true", "truth",
                  "actual_temperature", "temperature_actual")


def _norm(value):
    return re.sub(r"[^a-z0-9]+", "", str(value).strip().lower())


def _resolve(columns, aliases, description):
    lookup = {_norm(c): c for c in columns}
    for alias in aliases:
        if _norm(alias) in lookup:
            return lookup[_norm(alias)]
    raise ValueError(f"Cannot identify {description}. Available columns: {list(columns)}")


def load_forecasts(path):
    path = Path(path)
    if not path.is_file():
        raise FileNotFoundError(f"Prediction CSV not found: {path}")
    raw = pd.read_csv(path)
    if raw.empty:
        raise ValueError(f"Prediction CSV is empty: {path}")
    time_col = _resolve(raw.columns, TIME_ALIASES, "observation-time column")
    actual_col = _resolve(raw.columns, ACTUAL_ALIASES, "actual-value column")
    frame = pd.DataFrame()
    frame["observed_at"] = pd.to_datetime(raw[time_col], errors="coerce")
    frame["actual"] = pd.to_numeric(raw[actual_col], errors="coerce")
    if frame["observed_at"].isna().any():
        raise ValueError("Input contains invalid observation timestamps.")
    if frame["actual"].notna().sum() == 0:
        raise ValueError("Actual-value column contains no numeric values.")
    for model, aliases in MODEL_ALIASES.items():
        col = _resolve(raw.columns, aliases, f"{model} prediction column")
        frame[model] = pd.to_numeric(raw[col], errors="coerce")
    frame = frame.sort_values("observed_at").reset_index(drop=True)
    if frame["observed_at"].duplicated().any():
        raise ValueError("Input contains duplicated observation timestamps.")
    return frame


def calculate_residuals(frame):
    result = frame.copy()
    for model in MODEL_ALIASES:
        result[f"{model}_residual"] = result[model] - result["actual"]
    return result


def autocorrelation(values, max_lag):
    x = np.asarray(values, dtype=float)
    x = x[np.isfinite(x)]
    if len(x) < 3:
        raise ValueError("At least three finite residuals are required for ACF.")
    if max_lag < 1 or max_lag >= len(x):
        raise ValueError(f"max_lag must be in [1, {len(x)-1}].")
    centered = x - x.mean()
    denom = float(np.dot(centered, centered))
    if denom == 0:
        return np.r_[1.0, np.zeros(max_lag)]
    return np.asarray([
        float(np.dot(centered[:len(x)-lag], centered[lag:]) / denom)
        for lag in range(max_lag + 1)
    ])


def _ljung_box(acf, n, lags):
    k = np.arange(1, lags + 1, dtype=float)
    rho = acf[1:lags + 1]
    q = float(n * (n + 2) * np.sum((rho ** 2) / (n - k)))
    p = np.nan
    try:
        from scipy.stats import chi2
        p = float(chi2.sf(q, df=lags))
    except ImportError:
        pass
    return q, p


def _distribution_stats(values):
    x = np.asarray(values, dtype=float)
    x = x[np.isfinite(x)]
    n = len(x)
    mean = float(np.mean(x)) if n else np.nan
    sd = float(np.std(x, ddof=1)) if n > 1 else np.nan
    if n < 3 or not np.isfinite(sd) or sd == 0:
        return {"N": n, "Mean": mean, "SD": sd, "Skewness": np.nan,
                "Excess_Kurtosis": np.nan, "JB": np.nan, "JB_pvalue": np.nan}
    z = (x - np.mean(x)) / np.std(x, ddof=0)
    skew = float(np.mean(z ** 3))
    kurt_excess = float(np.mean(z ** 4) - 3.0)
    jb = float(n / 6.0 * (skew ** 2 + (kurt_excess ** 2) / 4.0))
    p = np.nan
    try:
        from scipy.stats import chi2
        p = float(chi2.sf(jb, df=2))
    except ImportError:
        pass
    return {"N": n, "Mean": mean, "SD": sd, "Skewness": skew,
            "Excess_Kurtosis": kurt_excess, "JB": jb, "JB_pvalue": p}


def calculate_residual_diagnostics(frame, max_lag=24):
    rows, acf_rows = [], []
    residual_frame = calculate_residuals(frame)
    for model in MODEL_ALIASES:
        values = residual_frame[f"{model}_residual"].dropna().to_numpy(dtype=float)
        if len(values) <= max_lag:
            raise ValueError(
                f"{model} has {len(values)} valid residuals; max_lag={max_lag} "
                "must be smaller than the sample size."
            )
        acf = autocorrelation(values, max_lag)
        q, p = _ljung_box(acf, len(values), max_lag)
        row = {"Model": model, **_distribution_stats(values),
               "Ljung_Box_Q": q, "Ljung_Box_df": max_lag,
               "Ljung_Box_pvalue": p}
        rows.append(row)
        for lag, rho in enumerate(acf):
            acf_rows.append({"Model": model, "Lag": lag, "ACF": float(rho),
                             "Reference_Bound": 1.96 / math.sqrt(len(values))})
    return pd.DataFrame(rows), pd.DataFrame(acf_rows), residual_frame


def calculate_prediction_intervals(frame, alpha=0.10, calibration_fraction=0.5):
    if not 0 < alpha < 1:
        raise ValueError("alpha must be between 0 and 1.")
    if not 0 < calibration_fraction < 1:
        raise ValueError("calibration_fraction must be between 0 and 1.")
    interval_frames, metric_rows = [], []
    for model in MODEL_ALIASES:
        valid = frame[["observed_at", "actual", model]].dropna().copy()
        valid = valid.sort_values("observed_at").reset_index(drop=True)
        n = len(valid)
        split = int(math.floor(n * calibration_fraction))
        if split < 2 or n - split < 1:
            raise ValueError(
                f"{model} needs at least 3 valid pairs and non-empty calibration/evaluation sets."
            )
        calibration = valid.iloc[:split]
        evaluation = valid.iloc[split:].copy()
        abs_errors = np.abs(
            calibration[model].to_numpy(dtype=float) -
            calibration["actual"].to_numpy(dtype=float)
        )
        # Finite-sample order statistic: ceil((n_cal + 1) * (1-alpha)).
        rank = int(math.ceil((len(abs_errors) + 1) * (1 - alpha)))
        q = float(np.sort(abs_errors)[min(max(rank - 1, 0), len(abs_errors) - 1)])
        evaluation["model"] = model
        evaluation["prediction"] = evaluation[model]
        evaluation["lower"] = evaluation["prediction"] - q
        evaluation["upper"] = evaluation["prediction"] + q
        evaluation["calibration_n"] = len(calibration)
        evaluation["calibration_quantile"] = q
        evaluation["covered"] = (
            (evaluation["actual"] >= evaluation["lower"]) &
            (evaluation["actual"] <= evaluation["upper"])
        )
        interval_frames.append(evaluation[[
            "observed_at", "model", "actual", "prediction", "lower", "upper",
            "covered", "calibration_n", "calibration_quantile"
        ]])
        metric_rows.append({
            "Model": model,
            "Nominal_Coverage": 1 - alpha,
            "Calibration_N": len(calibration),
            "Evaluation_N": len(evaluation),
            "Calibration_Quantile": q,
            "Empirical_Coverage": float(evaluation["covered"].mean()),
            "Mean_Interval_Width": float((evaluation["upper"] - evaluation["lower"]).mean()),
            "Coverage_Gap": float(evaluation["covered"].mean() - (1 - alpha)),
        })
    return pd.concat(interval_frames, ignore_index=True), pd.DataFrame(metric_rows)


def export_outputs(frame, output_dir, max_lag=24, alpha=0.10, calibration_fraction=0.5):
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    residuals = calculate_residuals(frame)
    tests, acf, _ = calculate_residual_diagnostics(frame, max_lag=max_lag)
    intervals, interval_metrics = calculate_prediction_intervals(
        frame, alpha=alpha, calibration_fraction=calibration_fraction
    )
    paths = {
        "standardised": output_dir / "standardised_predictions.csv",
        "residuals": output_dir / "forecast_residuals.csv",
        "acf": output_dir / "residual_acf.csv",
        "tests": output_dir / "residual_tests.csv",
        "intervals": output_dir / "prediction_intervals.csv",
        "interval_metrics": output_dir / "interval_metrics.csv",
    }
    for key, data in [
        ("standardised", frame), ("residuals", residuals), ("acf", acf),
        ("tests", tests), ("intervals", intervals),
        ("interval_metrics", interval_metrics),
    ]:
        data.to_csv(paths[key], index=False, encoding="utf-8-sig")
    return tests, acf, residuals, intervals, interval_metrics, paths
