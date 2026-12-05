"""Load forecast predictions and calculate residual diagnostics."""

from __future__ import annotations

from pathlib import Path
import re

import numpy as np
import pandas as pd


MODEL_ALIASES = {
    "Persistence": (
        "Persistence", "persistence", "persistence_prediction",
        "prediction_persistence", "pred_persistence",
    ),
    "SeasonalNaive_24h": (
        "SeasonalNaive_24h", "seasonalnaive_24h", "seasonal_naive_24h",
        "seasonal naive 24h", "prediction_seasonalnaive_24h",
        "pred_seasonalnaive_24h",
    ),
    "LinearAR": (
        "LinearAR", "linear_ar", "linear ar", "prediction_linearar",
        "pred_linearar",
    ),
}

TIME_ALIASES = (
    "observed_at", "timestamp", "time", "datetime", "date",
    "observation_time",
)
ACTUAL_ALIASES = (
    "actual", "observed", "observed_value", "y_true", "truth",
    "actual_temperature", "temperature_actual",
)


def _normalise(name: str) -> str:
    """Normalise a CSV header for tolerant matching."""
    return re.sub(r"[^a-z0-9]+", "", str(name).strip().lower())


def _find_column(columns, aliases, description):
    lookup = {_normalise(column): column for column in columns}
    for alias in aliases:
        found = lookup.get(_normalise(alias))
        if found is not None:
            return found
    raise ValueError(
        f"Cannot identify the {description} column. "
        f"Available columns: {list(columns)}"
    )


def _find_model_column(columns, model, aliases):
    lookup = {_normalise(column): column for column in columns}
    for alias in aliases:
        found = lookup.get(_normalise(alias))
        if found is not None:
            return found
    raise ValueError(
        f"Cannot identify prediction column for {model}. "
        f"Available columns: {list(columns)}"
    )


def load_forecasts(csv_path):
    """Read and standardise a prediction CSV.

    Standard output columns:
        observed_at, actual, Persistence, SeasonalNaive_24h, LinearAR

    Missing predictions remain NaN and are excluded from that model's
    metrics. The actual observation is not imputed.
    """
    path = Path(csv_path)
    if not path.is_file():
        raise FileNotFoundError(f"Prediction CSV not found: {path}")

    raw = pd.read_csv(path)
    if raw.empty:
        raise ValueError(f"Prediction CSV is empty: {path}")

    time_col = _find_column(raw.columns, TIME_ALIASES, "observation time")
    actual_col = _find_column(raw.columns, ACTUAL_ALIASES, "actual value")

    standard = pd.DataFrame()
    standard["observed_at"] = pd.to_datetime(
        raw[time_col], errors="coerce"
    )
    standard["actual"] = pd.to_numeric(raw[actual_col], errors="coerce")

    if standard["observed_at"].isna().any():
        bad_count = int(standard["observed_at"].isna().sum())
        raise ValueError(
            f"{bad_count} rows contain invalid observation timestamps."
        )
    if standard["actual"].notna().sum() == 0:
        raise ValueError("The actual-value column contains no numeric values.")

    for model, aliases in MODEL_ALIASES.items():
        source_col = _find_model_column(raw.columns, model, aliases)
        standard[model] = pd.to_numeric(raw[source_col], errors="coerce")

    standard = standard.sort_values("observed_at").reset_index(drop=True)
    if standard["observed_at"].duplicated().any():
        duplicates = int(standard["observed_at"].duplicated().sum())
        raise ValueError(
            f"Found {duplicates} duplicated timestamps in prediction CSV."
        )

    return standard


def calculate_residuals(frame):
    """Return a copy with one residual column per model.

    Residual convention: prediction - actual.
    Positive residual means overprediction; negative means underprediction.
    """
    result = frame.copy()
    for model in MODEL_ALIASES:
        result[f"{model}_residual"] = result[model] - result["actual"]
    return result


def calculate_metrics(frame):
    """Calculate error and residual-distribution statistics per model."""
    rows = []
    for model in MODEL_ALIASES:
        valid = frame[["actual", model]].dropna()
        residual = valid[model] - valid["actual"]

        if residual.empty:
            rows.append({
                "Model": model, "N": 0, "MAE": np.nan, "RMSE": np.nan,
                "Bias": np.nan, "Residual_SD": np.nan,
                "Residual_Median": np.nan, "Residual_Q05": np.nan,
                "Residual_Q95": np.nan, "Max_Absolute_Error": np.nan,
            })
            continue

        rows.append({
            "Model": model,
            "N": int(residual.size),
            "MAE": float(residual.abs().mean()),
            "RMSE": float(np.sqrt(np.mean(np.square(residual)))),
            "Bias": float(residual.mean()),
            "Residual_SD": (
                float(residual.std(ddof=1))
                if residual.size > 1 else np.nan
            ),
            "Residual_Median": float(residual.median()),
            "Residual_Q05": float(residual.quantile(0.05)),
            "Residual_Q95": float(residual.quantile(0.95)),
            "Max_Absolute_Error": float(residual.abs().max()),
        })

    return pd.DataFrame(rows)


def calculate_rolling_mae(frame, window=24):
    """Calculate trailing rolling MAE for each model.

    The window is expressed in rows, not inferred clock hours. The input
    is expected to be sorted by observation time.
    """
    if window < 1:
        raise ValueError("window must be at least 1")

    result = pd.DataFrame({"observed_at": frame["observed_at"]})
    for model in MODEL_ALIASES:
        error = (frame[model] - frame["actual"]).abs()
        result[f"{model}_rolling_mae"] = error.rolling(
            window=window, min_periods=window
        ).mean()
    return result


def export_tables(frame, output_dir, rolling_window=24):
    """Write standardised predictions, residuals, metrics and rolling MAE."""
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    residuals = calculate_residuals(frame)
    metrics = calculate_metrics(frame)
    rolling = calculate_rolling_mae(frame, window=rolling_window)

    paths = {
        "residuals": output_dir / "forecast_residuals.csv",
        "metrics": output_dir / "residual_statistics.csv",
        "rolling": output_dir / "rolling_mae.csv",
        "standardised": output_dir / "standardised_predictions.csv",
    }

    residuals.to_csv(paths["residuals"], index=False, encoding="utf-8-sig")
    metrics.to_csv(paths["metrics"], index=False, encoding="utf-8-sig")
    rolling.to_csv(paths["rolling"], index=False, encoding="utf-8-sig")
    frame.to_csv(paths["standardised"], index=False, encoding="utf-8-sig")

    return metrics, residuals, rolling, paths
