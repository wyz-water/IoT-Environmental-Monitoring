import tempfile
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

from models.forecast_v06.diagnostics import (
    autocorrelation, calculate_prediction_intervals,
    calculate_residual_diagnostics, load_forecasts,
)


class ForecastV06Tests(unittest.TestCase):
    def setUp(self):
        n = 80
        times = pd.date_range("2014-05-24", periods=n, freq="h")
        actual = 10 + np.sin(np.arange(n) / 5)
        self.frame = pd.DataFrame({
            "observed_at": times,
            "actual": actual,
            "Persistence": actual + np.sin(np.arange(n)) * 0.4,
            "SeasonalNaive_24h": actual + np.cos(np.arange(n) / 2) * 0.8,
            "LinearAR": actual + np.sin(np.arange(n) / 3) * 0.2,
        })

    def test_acf_zero_lag_is_one(self):
        acf = autocorrelation(np.arange(20, dtype=float), 5)
        self.assertAlmostEqual(acf[0], 1.0)

    def test_diagnostics_have_all_models_and_lags(self):
        tests, acf, residuals = calculate_residual_diagnostics(self.frame, 12)
        self.assertEqual(len(tests), 3)
        self.assertEqual(len(acf), 3 * 13)
        self.assertIn("LinearAR_residual", residuals.columns)

    def test_intervals_use_later_holdout(self):
        intervals, metrics = calculate_prediction_intervals(
            self.frame, alpha=0.10, calibration_fraction=0.5
        )
        self.assertEqual(len(intervals), 3 * 40)
        self.assertTrue((intervals["observed_at"] >= self.frame["observed_at"].iloc[40]).all())
        self.assertEqual(len(metrics), 3)
        self.assertTrue((intervals["lower"] <= intervals["upper"]).all())

    def test_loader(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "predictions.csv"
            self.frame.to_csv(p, index=False)
            loaded = load_forecasts(p)
            self.assertEqual(len(loaded), 80)
            self.assertEqual(list(loaded.columns), [
                "observed_at", "actual", "Persistence",
                "SeasonalNaive_24h", "LinearAR"
            ])

    def test_invalid_lag_rejected(self):
        with self.assertRaises(ValueError):
            autocorrelation(np.arange(10), 10)


if __name__ == "__main__":
    unittest.main()
