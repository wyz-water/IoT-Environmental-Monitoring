"""Reproduce v0.7 locally using the SQLite observations snapshot."""
import argparse
from pathlib import Path
from analysis.v07_data import snapshot, history_bundle, correlation_bundle, hourly
from models.forecast_v07 import DEFAULT_SPLITS, experiment, one_step_experiment
from analysis.v07_export import export_history, export_correlation, export_forecast


def main():
    p = argparse.ArgumentParser(description="Analysis v0.7 offline experiment")
    p.add_argument("--db", default="runtime/observations.db")
    p.add_argument("--output-dir", default="results/analysis_v07")
    p.add_argument("--validation-start", default=DEFAULT_SPLITS[0])
    p.add_argument("--calibration-start", default=DEFAULT_SPLITS[1])
    p.add_argument("--test-start", default=DEFAULT_SPLITS[2])
    p.add_argument("--test-stop", default=DEFAULT_SPLITS[3], help="exclusive date")
    a = p.parse_args()
    frame = snapshot(a.db)
    print(f"Database records: {len(frame)}")
    h = history_bundle(frame)
    corr = correlation_bundle(frame)
    print(h["stats"].to_string(index=False))
    print(f"\nComplete-case Pearson N: {corr['n']}")
    print(corr["corr"].round(4).to_string())
    splits = (a.validation_start, a.calibration_start, a.test_start, a.test_stop)
    t = hourly(frame)["temperature"]
    result = experiment(t, splits)
    single = one_step_experiment(t, splits)
    print("\nRolling one-hour comparison:")
    print(single["metrics"].to_string(index=False, float_format=lambda x: f"{x:.4f}"))
    print(f"One-hour LinearAR training N: {single['fit_n']}")
    print("\nValidation: 24-hour fixed-origin:")
    print(result["validation"].to_string(index=False, float_format=lambda x: f"{x:.4f}"))
    print("\nTest: 24-hour fixed-origin:")
    print(result["test_metrics"].to_string(index=False, float_format=lambda x: f"{x:.4f}"))
    print("Selected:", result["meta"]["selected"])
    print("Eligible origins:", {k:v for k,v in result["meta"].items() if k.endswith("_origins")})
    print("Empirical interval:", result["interval"])
    print("Future available:", result["meta"]["future_available"])
    out = Path(a.output_dir)
    export_history(h, out/"history")
    export_correlation(corr, out/"correlation")
    export_forecast(result, single, out/"forecast")
    print("Local exports:", out)


if __name__ == "__main__":
    main()
