# Forecast v0.5 — Residual Diagnostics

> Historical diagnostic package. The current GUI uses `models/forecast_v07.py`; see [the current analysis design](../../docs/analysis_v07.md).

This package adds a complete diagnostic stage after the existing temperature
forecast experiment. It does not replace or modify `models/forecast.py`.

## 1. Prerequisites

Run from the repository root with the project's virtual environment active.
The project already uses pandas and NumPy; Matplotlib is required for figures.

```cmd
python -m pip install pandas numpy matplotlib
```

## 2. Run

The default input is the prediction file created by the existing forecast
module:

```cmd
python -m models.forecast_v05.report
```

Equivalent explicit command:

```cmd
python -m models.forecast_v05.report --input results/forecast_temperature.csv --output-dir results/forecast_diagnostics --window 24
```

`--window 24` means 24 rows, not automatically 24 clock hours. It represents
24 hours only when the input rows are hourly and regular.

## 3. Input CSV

The loader recognises the existing model names:

- `Persistence`
- `SeasonalNaive_24h`
- `LinearAR`

It also accepts common aliases for the timestamp and actual-value columns.
The standardised internal schema is:

```text
observed_at, actual, Persistence, SeasonalNaive_24h, LinearAR
```

If the prediction CSV uses different headers, the program reports the
available headers rather than silently guessing.

## 4. Output directory

```text
results/
└── forecast_diagnostics/
    ├── standardised_predictions.csv
    ├── forecast_residuals.csv
    ├── residual_statistics.csv
    ├── rolling_mae.csv
    ├── residuals_over_time.png
    ├── residual_distributions.png
    ├── predicted_vs_actual.png
    ├── rolling_mae.png
    └── diagnostic_report.md
```

## 5. Definitions

Residual convention:

```text
residual = prediction - actual
```

- Positive bias: overprediction on average.
- Negative bias: underprediction on average.
- MAE: mean absolute error.
- RMSE: root mean squared error; larger errors receive greater weight.
- Residual SD: sample standard deviation of residuals.
- Q05/Q95: 5th and 95th residual quantiles.

Each model is evaluated on its own valid actual-prediction pairs. Missing
predictions are not imputed.

## 6. Reproduction and version control

This package is already integrated into the repository. Generate the original rolling prediction CSV with `python -m models.forecast` if it is not available. Run the diagnostic entry above without replacing current analysis modules.

Suggested commands:

```cmd
git status
git add models/forecast_v05 docs/forecast_v05.md
git diff --cached --check
git diff --cached --stat
```

Do not commit real course observations, generated result CSV files, or figures derived from private course data to the public repository. Store those artifacts locally or in the authorized course submission.
