import numpy as np
import pandas as pd


def calculate_metrics(actual, predicted):
    """Calculate MAE, RMSE, bias, and valid sample count."""
    data = pd.concat(
        [pd.Series(actual, name="actual"),
         pd.Series(predicted, name="predicted")],
        axis=1,
    ).dropna()

    if data.empty:
        return {"N": 0, "MAE": np.nan, "RMSE": np.nan, "Bias": np.nan}

    error = data["predicted"] - data["actual"]
    return {
        "N": int(len(data)),
        "MAE": float(error.abs().mean()),
        "RMSE": float(np.sqrt((error ** 2).mean())),
        "Bias": float(error.mean()),
    }


def evaluate_predictions(predictions):
    """Evaluate each prediction column against the actual column."""
    if "actual" not in predictions.columns:
        raise ValueError("Missing required column: actual")

    rows = []
    for model in predictions.columns:
        if model == "actual":
            continue
        rows.append({
            "Model": model,
            **calculate_metrics(predictions["actual"], predictions[model]),
        })

    return pd.DataFrame(rows, columns=["Model", "N", "MAE", "RMSE", "Bias"])
