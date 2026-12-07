import argparse
from pathlib import Path

import numpy as np
import pandas as pd

from common.data_reader import read_dataset
from models.evaluation import evaluate_predictions


FEATURES = ["lag_1", "lag_2", "lag_24", "lag_48", "rolling_mean_24"]


def load_hourly_series(directory, metric):
    """Read one metric and aggregate observations to hourly means."""
    records = read_dataset(directory)
    selected = [row for row in records if row["metric"] == metric]
    if not selected:
        raise ValueError(f"No observations found for metric: {metric}")

    frame = pd.DataFrame(selected)
    frame["observed_at"] = pd.to_datetime(frame["observed_at"], errors="raise")
    frame["value"] = pd.to_numeric(frame["value"], errors="coerce")

    series = (
        frame.set_index("observed_at")["value"]
        .sort_index()
        .resample("1h")
        .mean()
    )
    series.name = "actual"
    return series


def build_features(series):
    """Build predictors using past observations only."""
    data = pd.DataFrame(index=series.index)
    data["actual"] = series
    data["lag_1"] = series.shift(1)
    data["lag_2"] = series.shift(2)
    data["lag_24"] = series.shift(24)
    data["lag_48"] = series.shift(48)
    data["rolling_mean_24"] = (
        series.shift(1).rolling(window=24, min_periods=24).mean()
    )
    return data


def fit_linear_ar(training):
    """Fit an ordinary least-squares multiple linear autoregression."""
    if len(training) < 100:
        raise ValueError(
            f"Insufficient training samples for LinearAR: {len(training)}; "
            "at least 100 are required."
        )

    x = training[FEATURES].to_numpy(dtype=float)
    y = training["actual"].to_numpy(dtype=float)
    x = np.column_stack([np.ones(len(x)), x])
    coefficients, _, _, _ = np.linalg.lstsq(x, y, rcond=None)
    return coefficients


def predict_linear_ar(data, coefficients):
    """Produce rolling one-step-ahead predictions."""
    valid = data[FEATURES].notna().all(axis=1)
    result = pd.Series(np.nan, index=data.index, name="LinearAR")

    if valid.any():
        x = data.loc[valid, FEATURES].to_numpy(dtype=float)
        x = np.column_stack([np.ones(len(x)), x])
        result.loc[valid] = x @ coefficients

    return result


def run_forecast(directory="data/raw", metric="temperature",
                 test_start="2014-05-24"):
    """Train before test_start and evaluate on the subsequent period."""
    series = load_hourly_series(directory, metric)
    cutoff = pd.Timestamp(test_start)

    if cutoff <= series.index.min():
        raise ValueError("Test start must be later than the first observation.")
    if cutoff > series.index.max():
        raise ValueError("Test start is later than the last observation.")

    data = build_features(series)
    training = data.loc[data.index < cutoff].dropna(
        subset=["actual"] + FEATURES
    )
    testing = data.loc[data.index >= cutoff]

    if training.empty or testing.empty:
        raise ValueError("Training or testing period is empty.")

    data["Persistence"] = series.shift(1)
    data["SeasonalNaive_24h"] = series.shift(24)

    coefficients = fit_linear_ar(training)
    data["LinearAR"] = predict_linear_ar(data, coefficients)

    predictions = data.loc[
        data.index >= cutoff,
        ["actual", "Persistence", "SeasonalNaive_24h", "LinearAR"],
    ].copy()

    results = evaluate_predictions(predictions)
    metadata = {
        "metric": metric,
        "test_start": cutoff,
        "training_samples": int(len(training)),
        "test_hours": int(len(testing)),
        "first_timestamp": series.index.min(),
        "last_timestamp": series.index.max(),
    }
    return predictions, results, coefficients, metadata


def main():
    parser = argparse.ArgumentParser(
        description="Forecast evaluation for environmental observations"
    )
    parser.add_argument("--data", default="data/raw")
    parser.add_argument(
        "--metric",
        choices=["temperature", "humidity", "pressure"],
        default="temperature",
    )
    parser.add_argument("--test-start", default="2014-05-24")
    parser.add_argument("--output", default="results/forecast_temperature.csv")
    args = parser.parse_args()

    predictions, results, coefficients, metadata = run_forecast(
        directory=args.data,
        metric=args.metric,
        test_start=args.test_start,
    )

    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    predictions.to_csv(output, encoding="utf-8-sig", index_label="observed_at")

    print("\n========== Forecast Evaluation ==========")
    print(f"Metric: {metadata['metric']}")
    print(f"Observation range: {metadata['first_timestamp']} -> {metadata['last_timestamp']}")
    print(f"Test starts: {metadata['test_start']}")
    print(f"Training samples: {metadata['training_samples']}")
    print(f"Test hours: {metadata['test_hours']}")
    print("\nEvaluation results:")
    print(results.to_string(index=False, float_format=lambda value: f"{value:.4f}"))

    print("\nLinear AR coefficients:")
    for name, value in zip(["Intercept"] + FEATURES, coefficients):
        print(f"{name}: {value:.6f}")

    print(f"\nPredictions saved to: {output}")


if __name__ == "__main__":
    main()
