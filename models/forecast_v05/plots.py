"""Generate figures for forecast residual diagnostics."""

from pathlib import Path

import matplotlib
matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np

from .diagnostics import MODEL_ALIASES


def _save(fig, path):
    fig.tight_layout()
    fig.savefig(path, dpi=180, bbox_inches="tight")
    plt.close(fig)
    return path


def plot_residuals_over_time(residuals, output_dir):
    fig, ax = plt.subplots(figsize=(12, 5))
    for model in MODEL_ALIASES:
        column = f"{model}_residual"
        valid = residuals[["observed_at", column]].dropna()
        ax.plot(
            valid["observed_at"], valid[column],
            linewidth=1.0, label=model,
        )
    ax.axhline(0, color="black", linestyle="--", linewidth=0.9)
    ax.set_title("Forecast residuals over time")
    ax.set_xlabel("Observation time")
    ax.set_ylabel("Residual (prediction - actual, °C)")
    ax.grid(True, alpha=0.25)
    ax.legend()
    fig.autofmt_xdate()
    return _save(fig, Path(output_dir) / "residuals_over_time.png")


def plot_residual_distributions(residuals, output_dir):
    fig, ax = plt.subplots(figsize=(10, 5))
    for model in MODEL_ALIASES:
        values = residuals[f"{model}_residual"].dropna()
        if not values.empty:
            ax.hist(
                values, bins=35, density=True, alpha=0.38,
                label=model,
            )
    ax.axvline(0, color="black", linestyle="--", linewidth=0.9)
    ax.set_title("Forecast residual distributions")
    ax.set_xlabel("Residual (prediction - actual, °C)")
    ax.set_ylabel("Density")
    ax.grid(True, alpha=0.25)
    ax.legend()
    return _save(fig, Path(output_dir) / "residual_distributions.png")


def plot_predicted_vs_actual(frame, output_dir):
    fig, ax = plt.subplots(figsize=(7, 7))
    value_sets = [frame["actual"].dropna()]

    for model in MODEL_ALIASES:
        valid = frame[["actual", model]].dropna()
        if valid.empty:
            continue
        ax.scatter(
            valid["actual"], valid[model], s=14, alpha=0.42,
            label=model,
        )
        value_sets.append(valid[model])

    combined = np.concatenate(
        [values.to_numpy(dtype=float) for values in value_sets if len(values)]
    )
    low, high = float(np.nanmin(combined)), float(np.nanmax(combined))
    padding = max((high - low) * 0.04, 0.1)
    low -= padding
    high += padding

    ax.plot([low, high], [low, high], "k--", linewidth=0.9, label="Ideal")
    ax.set_xlim(low, high)
    ax.set_ylim(low, high)
    ax.set_aspect("equal", adjustable="box")
    ax.set_title("Predicted versus observed temperature")
    ax.set_xlabel("Observed temperature (°C)")
    ax.set_ylabel("Predicted temperature (°C)")
    ax.grid(True, alpha=0.25)
    ax.legend()
    return _save(fig, Path(output_dir) / "predicted_vs_actual.png")


def plot_rolling_mae(rolling, output_dir, window):
    fig, ax = plt.subplots(figsize=(12, 5))
    for model in MODEL_ALIASES:
        column = f"{model}_rolling_mae"
        valid = rolling[["observed_at", column]].dropna()
        ax.plot(
            valid["observed_at"], valid[column],
            linewidth=1.1, label=model,
        )
    ax.set_title(f"Rolling MAE (window = {window} observations)")
    ax.set_xlabel("Observation time")
    ax.set_ylabel("Rolling MAE (°C)")
    ax.grid(True, alpha=0.25)
    ax.legend()
    fig.autofmt_xdate()
    return _save(fig, Path(output_dir) / "rolling_mae.png")


def generate_all_figures(frame, residuals, rolling, output_dir, window=24):
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    return [
        plot_residuals_over_time(residuals, output_dir),
        plot_residual_distributions(residuals, output_dir),
        plot_predicted_vs_actual(frame, output_dir),
        plot_rolling_mae(rolling, output_dir, window),
    ]
