"""Command-line entry point for the complete v0.5 diagnostic workflow."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from .diagnostics import (
    MODEL_ALIASES,
    export_tables,
    load_forecasts,
)
from .plots import generate_all_figures


def build_markdown_report(frame, metrics, output_path, rolling_window):
    """Write a concise, reproducible Markdown report."""
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    start = frame["observed_at"].min()
    end = frame["observed_at"].max()
    rows = [
        "# Forecast v0.5 residual diagnostic report",
        "",
        f"- Generated (UTC): {datetime.now(timezone.utc).isoformat()}",
        f"- Observation range: {start} to {end}",
        f"- Prediction rows: {len(frame)}",
        f"- Rolling window: {rolling_window} observations",
        "",
        "## Method",
        "",
        "Residual is defined as `prediction - actual`. Positive bias indicates "
        "overprediction on average; negative bias indicates underprediction.",
        "Metrics are calculated separately using rows where both the actual "
        "value and the corresponding model prediction are present.",
        "",
        "## Summary statistics",
        "",
        "| Model | N | MAE (°C) | RMSE (°C) | Bias (°C) | Residual SD (°C) |",
        "|---|---:|---:|---:|---:|---:|",
    ]

    for _, row in metrics.iterrows():
        def fmt(value):
            return "—" if not np.isfinite(value) else f"{value:.4f}"

        rows.append(
            f"| {row['Model']} | {int(row['N'])} | {fmt(row['MAE'])} | "
            f"{fmt(row['RMSE'])} | {fmt(row['Bias'])} | "
            f"{fmt(row['Residual_SD'])} |"
        )

    valid = metrics.dropna(subset=["MAE"])
    rows.extend(["", "## Metric-based comparison", ""])
    if not valid.empty:
        best_mae = valid.loc[valid["MAE"].idxmin()]
        best_rmse = valid.loc[valid["RMSE"].idxmin()]
        rows.append(
            f"- Lowest MAE: **{best_mae['Model']}** "
            f"({best_mae['MAE']:.4f} °C)."
        )
        rows.append(
            f"- Lowest RMSE: **{best_rmse['Model']}** "
            f"({best_rmse['RMSE']:.4f} °C)."
        )
    else:
        rows.append("- No model has enough valid pairs for metric comparison.")

    rows.extend([
        "",
        "## Interpretation notes",
        "",
        "- Bias describes the average direction of error; a value near zero "
        "does not by itself imply small errors.",
        "- MAE describes typical absolute error, while RMSE gives greater "
        "weight to large errors.",
        "- Residual quantiles and the residual time-series plot can reveal "
        "asymmetry, outliers, and time-dependent patterns.",
        "- A histogram alone cannot establish that residuals are normally "
        "distributed.",
        "- The rolling MAE uses a fixed number of rows. Interpret it as a "
        "24-hour window only if the input observations are hourly and regular.",
        "",
        "## Generated files",
        "",
        "- `residual_statistics.csv`",
        "- `forecast_residuals.csv`",
        "- `rolling_mae.csv`",
        "- `standardised_predictions.csv`",
        "- `residuals_over_time.png`",
        "- `residual_distributions.png`",
        "- `predicted_vs_actual.png`",
        "- `rolling_mae.png`",
        "",
    ])

    output_path.write_text("\n".join(rows), encoding="utf-8")
    return output_path


def main():
    parser = argparse.ArgumentParser(
        description="Run the complete forecast v0.5 residual diagnostics."
    )
    parser.add_argument(
        "--input",
        default="results/forecast_temperature.csv",
        help="CSV created by the existing models.forecast module",
    )
    parser.add_argument(
        "--output-dir",
        default="results/forecast_diagnostics",
        help="Directory for tables, figures and report",
    )
    parser.add_argument(
        "--window",
        type=int,
        default=24,
        help="Rolling MAE window in number of rows (default: 24)",
    )
    args = parser.parse_args()

    if args.window < 1:
        parser.error("--window must be at least 1")

    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    frame = load_forecasts(args.input)
    metrics, residuals, rolling, table_paths = export_tables(
        frame, output_dir, rolling_window=args.window
    )
    figure_paths = generate_all_figures(
        frame, residuals, rolling, output_dir, window=args.window
    )
    report_path = build_markdown_report(
        frame, metrics, output_dir / "diagnostic_report.md", args.window
    )

    print("\n========== Forecast v0.5 Diagnostics ==========")
    print("Residual convention: prediction - actual")
    print(metrics.to_string(
        index=False, float_format=lambda value: f"{value:.4f}"
    ))
    for name, path in table_paths.items():
        print(f"{name} table: {path}")
    for path in figure_paths:
        print(f"Figure: {path}")
    print(f"Report: {report_path}")


if __name__ == "__main__":
    main()
