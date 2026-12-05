from __future__ import annotations

import argparse
from datetime import datetime, timezone
from pathlib import Path
import numpy as np

from .diagnostics import load_forecasts, export_outputs
from .plots import generate_figures


def build_report(tests, interval_metrics, frame, output_path, max_lag, alpha,
                 calibration_fraction):
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        "# Forecast v0.6 diagnostic report", "",
        f"- Generated (UTC): {datetime.now(timezone.utc).isoformat()}",
        f"- Observation range: {frame['observed_at'].min()} to {frame['observed_at'].max()}",
        f"- Input rows: {len(frame)}",
        f"- Maximum ACF/Ljung–Box lag: {max_lag}",
        f"- Nominal interval coverage: {1-alpha:.1%}",
        f"- Calibration fraction: {calibration_fraction:.1%}",
        "", "## Residual dependence and distribution", "",
        "Residual convention: `prediction - actual`; positive values indicate overprediction.",
        "", "| Model | N | Ljung–Box Q | p-value | Skewness | Excess kurtosis | JB p-value |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    def fmt(v):
        return "NA" if not np.isfinite(v) else f"{v:.4f}"
    for _, row in tests.iterrows():
        lines.append(
            f"| {row['Model']} | {int(row['N'])} | {fmt(row['Ljung_Box_Q'])} | "
            f"{fmt(row['Ljung_Box_pvalue'])} | {fmt(row['Skewness'])} | "
            f"{fmt(row['Excess_Kurtosis'])} | {fmt(row['JB_pvalue'])} |"
        )
    lines += [
        "", "## Chronological holdout interval evaluation", "",
        "| Model | Calibration N | Evaluation N | Quantile (°C) | Nominal coverage | Empirical coverage | Mean width (°C) |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for _, row in interval_metrics.iterrows():
        lines.append(
            f"| {row['Model']} | {int(row['Calibration_N'])} | {int(row['Evaluation_N'])} | "
            f"{row['Calibration_Quantile']:.4f} | {row['Nominal_Coverage']:.1%} | "
            f"{row['Empirical_Coverage']:.1%} | {row['Mean_Interval_Width']:.4f} |"
        )
    lines += [
        "", "## Interpretation", "",
        "- Ljung–Box tests whether autocorrelations through the selected lag are jointly zero. A small p-value indicates remaining serial dependence under the test assumptions.",
        "- Jarque–Bera assesses skewness and kurtosis departures from normality; interpret it together with the Q-Q plot and sample size.",
        "- Empirical interval coverage is measured only on the later chronological holdout segment. It is not a guarantee of long-run coverage under serial dependence or distribution shift.",
        "- Interval width and coverage must be considered together; a wide interval can attain high coverage while offering limited precision.",
        "- This workflow analyses existing predictions and does not refit or replace any model.",
        "", "## Generated artifacts", "",
        "- `residual_acf.csv` and `residual_acf.png`",
        "- `residual_tests.csv` and `residual_qq.png`",
        "- `prediction_intervals.csv`, `interval_metrics.csv`, and `prediction_intervals.png`",
    ]
    output_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return output_path


def main():
    parser = argparse.ArgumentParser(description="Forecast v0.6 advanced diagnostics")
    parser.add_argument("--input", default="results/forecast_temperature.csv")
    parser.add_argument("--output-dir", default="results/forecast_v06")
    parser.add_argument("--lags", type=int, default=24)
    parser.add_argument("--alpha", type=float, default=0.10)
    parser.add_argument("--calibration-fraction", type=float, default=0.5)
    args = parser.parse_args()

    frame = load_forecasts(args.input)
    tests, acf, residuals, intervals, interval_metrics, paths = export_outputs(
        frame, args.output_dir, max_lag=args.lags, alpha=args.alpha,
        calibration_fraction=args.calibration_fraction
    )
    figures = generate_figures(acf, residuals, intervals, args.output_dir)
    report_path = build_report(
        tests, interval_metrics, frame,
        Path(args.output_dir) / "forecast_v06_report.md",
        args.lags, args.alpha, args.calibration_fraction
    )
    print("\n========== Forecast v0.6 Advanced Diagnostics ==========")
    print(tests[["Model", "N", "Ljung_Box_Q", "Ljung_Box_pvalue",
                 "Skewness", "Excess_Kurtosis", "JB_pvalue"]].to_string(index=False))
    print("\nInterval evaluation:")
    print(interval_metrics.to_string(index=False))
    for name, path in paths.items():
        print(f"{name}: {path}")
    for path in figures:
        print(f"Figure: {path}")
    print(f"Report: {report_path}")


if __name__ == "__main__":
    main()
