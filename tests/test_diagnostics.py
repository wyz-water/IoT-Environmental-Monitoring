"""Small offline tests for forecast_v05 diagnostics."""

import tempfile
import unittest
from pathlib import Path

import pandas as pd

from models.forecast_v05.diagnostics import (
    calculate_metrics,
    calculate_residuals,
    load_forecasts,
)


class ForecastDiagnosticsTests(unittest.TestCase):
    def setUp(self):
        self.frame = pd.DataFrame({
            "observed_at": pd.to_datetime([
                "2014-05-24 00:00:00",
                "2014-05-24 01:00:00",
                "2014-05-24 02:00:00",
            ]),
            "actual": [10.0, 12.0, 14.0],
            "Persistence": [11.0, 11.0, 15.0],
            "SeasonalNaive_24h": [12.0, 10.0, 16.0],
            "LinearAR": [10.5, 12.5, 13.5],
        })

    def test_residual_sign_convention(self):
        result = calculate_residuals(self.frame)
        self.assertEqual(
            result["Persistence_residual"].tolist(),
            [1.0, -1.0, 1.0],
        )

    def test_metrics_have_expected_sample_size(self):
        metrics = calculate_metrics(self.frame)
        self.assertEqual(metrics["N"].tolist(), [3, 3, 3])

    def test_load_csv(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "predictions.csv"
            self.frame.to_csv(path, index=False)
            loaded = load_forecasts(path)
            self.assertEqual(len(loaded), 3)
            self.assertIn("LinearAR", loaded.columns)


if __name__ == "__main__":
    unittest.main()
