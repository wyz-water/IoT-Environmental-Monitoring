"""Offline regression tests. All data are synthetic; no course files are used."""
from contextlib import closing
import hashlib
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

import numpy as np
import pandas as pd

from analysis.v07_data import (
    snapshot, history_bundle, correlation_bundle, filter_rows, hourly, METRICS,
)
from models.forecast_v07 import (
    DEFAULT_SPLITS, BASELINES, experiment, one_step_experiment, fit, seed_at,
    block_predictions, daily_blocks, prepare,
)


def synthetic_series():
    idx = pd.date_range("2014-02-13", "2014-06-08 23:00", freq="h")
    rng = np.random.default_rng(77)
    x = np.arange(len(idx))
    values = 8 + .002*x + 4*np.sin(2*np.pi*(x-8)/24) + 1.5*np.sin(x/67) + rng.normal(0,.25,len(x))
    return pd.Series(values, index=idx, name="temperature")


def make_db(path, series=None):
    series = synthetic_series() if series is None else series
    with closing(sqlite3.connect(path)) as conn, conn:
        conn.execute("""CREATE TABLE observations(
            id INTEGER PRIMARY KEY,
            metric TEXT NOT NULL, observed_at TEXT NOT NULL, value REAL,
            received_at TEXT NOT NULL, quality_flag TEXT NOT NULL,
            UNIQUE(metric,observed_at))""")
        records = []
        for timestamp, v in series.items():
            for metric, value in [
                ("temperature", v), ("humidity", 80-2*v), ("pressure", 1010+.2*v)
            ]:
                value = None if pd.isna(value) else float(value)
                records.append((metric, timestamp.isoformat(), value, "synthetic",
                                "valid" if value is not None else "missing"))
        conn.executemany(
            "INSERT INTO observations(metric,observed_at,value,received_at,quality_flag) VALUES(?,?,?,?,?)",
            records,
        )


class AnalysisDataTests(unittest.TestCase):

    def test_fixture_closes_sqlite_connection(self):
        with tempfile.TemporaryDirectory() as directory:
            db = Path(directory) / "closed.db"
            conn = sqlite3.connect(db)
            try:
                with patch("sqlite3.connect", return_value=conn):
                    make_db(db, synthetic_series().iloc[:24])
                with self.assertRaises(sqlite3.ProgrammingError):
                    conn.execute("SELECT 1")
                db.unlink()
                self.assertFalse(db.exists())
            finally:
                conn.close()

    def test_read_only_and_full_calendar_day(self):
        with tempfile.TemporaryDirectory() as directory:
            db = Path(directory)/"test.db"
            s = synthetic_series().iloc[:72].copy()
            s.iloc[0] = np.nan
            make_db(db, s)
            before = hashlib.sha256(db.read_bytes()).hexdigest()
            frame = snapshot(db)
            result = history_bundle(frame, "2014-02-13", "2014-02-13", "temperature")
            self.assertEqual(len(result["rows"]), 24)
            self.assertEqual(result["stats"].iloc[0]["missing"], 1)
            self.assertTrue(pd.isna(result["hourly"].iloc[0]["temperature"]))
            self.assertEqual(before, hashlib.sha256(db.read_bytes()).hexdigest())

    def test_complete_case_correlation(self):
        with tempfile.TemporaryDirectory() as directory:
            db = Path(directory)/"test.db"
            s = synthetic_series().iloc[:72].copy()
            s.iloc[3] = np.nan
            make_db(db, s)
            corr = correlation_bundle(snapshot(db))
            self.assertEqual(corr["n"], 71)
            self.assertAlmostEqual(corr["corr"].loc["temperature", "humidity"], -1)
            self.assertAlmostEqual(corr["corr"].loc["temperature", "pressure"], 1)

    def test_empty_selection_and_invalid_dates(self):
        with tempfile.TemporaryDirectory() as directory:
            db = Path(directory)/"test.db"
            make_db(db, synthetic_series().iloc[:72])
            f = snapshot(db)
            b = history_bundle(f, "2010-01-01", "2010-01-02")
            self.assertTrue(b["rows"].empty)
            self.assertTrue(b["hourly"].empty)
            self.assertTrue(correlation_bundle(f, "2010-01-01", "2010-01-02")["corr"].isna().all().all())
            with self.assertRaises(ValueError):
                filter_rows(f, "2014-02-15", "2014-02-13")

    def test_empty_db_and_missing_database(self):
        with tempfile.TemporaryDirectory() as directory:
            db = Path(directory)/"empty.db"
            make_db(db, synthetic_series().iloc[:0])
            f = snapshot(db)
            self.assertEqual(len(f), 0)
            self.assertTrue(history_bundle(f)["hourly"].empty)
            with self.assertRaises(FileNotFoundError):
                snapshot(Path(directory)/"missing.db")


class ForecastV07Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.series = synthetic_series()
        cls.result = experiment(cls.series)
        cls.single = one_step_experiment(cls.series)

    def test_fixed_origin_has_24_hours_and_equal_scoring_support(self):
        r = self.result
        self.assertEqual(len(r["test"]), 384)
        self.assertEqual(set(r["test"]["horizon"]), set(range(1,25)))
        self.assertTrue((r["test"].groupby("origin").size() == 24).all())
        self.assertEqual(r["test_metrics"]["N"].tolist(), [384,384,384])
        self.assertEqual(len(r["future"]), 24)
        self.assertEqual(r["future"].observed_at.iloc[0], pd.Timestamp("2014-06-09"))
        self.assertEqual(r["interval"]["calibration_n"], 168)
        self.assertEqual(r["interval"]["evaluation_n"], 384)
        self.assertTrue(0 <= r["interval"]["coverage"] <= 1)

    def test_no_same_day_truth_enters_recursive_forecast(self):
        origin = pd.Timestamp("2014-05-24")
        model = fit(self.series, "LinearAR", pd.Timestamp("2014-05-17"))
        a, _ = daily_blocks(self.series, origin, origin+pd.Timedelta(days=1), {"LinearAR":model})
        changed = self.series.copy()
        changed.loc["2014-05-24"] += 500
        b, _ = daily_blocks(changed, origin, origin+pd.Timedelta(days=1), {"LinearAR":model})
        np.testing.assert_allclose(a["LinearAR"], b["LinearAR"])
        np.testing.assert_allclose(a["Persistence"], b["Persistence"])
        np.testing.assert_allclose(a["SeasonalNaive_24h"], b["SeasonalNaive_24h"])
        self.assertFalse(np.allclose(a["actual"], b["actual"]))

    def test_test_period_cannot_change_selection_or_calibration(self):
        changed = self.series.copy()
        changed.loc["2014-05-24":] += 10
        b = experiment(changed)
        self.assertEqual(self.result["meta"]["selected"], b["meta"]["selected"])
        pd.testing.assert_frame_equal(self.result["validation"], b["validation"])
        self.assertEqual(self.result["interval"]["radius"], b["interval"]["radius"])

    def test_missing_seed_skips_day_not_fills_it(self):
        s = self.series.copy()
        s.loc["2014-05-23 12:00"] = np.nan
        r = experiment(s)
        self.assertNotIn(pd.Timestamp("2014-05-24"), set(r["test"]["origin"]))
        self.assertEqual(r["test_metrics"]["N"].nunique(), 1)
        self.assertLess(len(r["test"]), 384)

    def test_future_unavailable_with_missing_seed(self):
        s = self.series.copy()
        s.iloc[-1] = np.nan
        r = experiment(s)
        self.assertTrue(r["future"].empty)
        self.assertFalse(r["meta"]["future_available"])

    def test_one_step_has_common_points_and_train_only_fit(self):
        self.assertEqual(self.single["metrics"]["N"].tolist(), [384,384,384])
        modified = self.series.copy()
        modified.loc["2014-05-24":] += 10
        cutoff = pd.Timestamp("2014-05-24")
        a = fit(self.series, "LinearAR", cutoff)
        b = fit(modified, "LinearAR", cutoff)
        np.testing.assert_allclose(a.coefficients,b.coefficients)
        np.testing.assert_allclose(a.center,b.center)

    def test_exports(self):
        from analysis.v07_export import export_history, export_correlation, export_forecast
        with tempfile.TemporaryDirectory() as directory:
            d = Path(directory)
            db = d/"test.db"
            make_db(db, self.series)
            before = hashlib.sha256(db.read_bytes()).hexdigest()
            frame = snapshot(db)
            export_history(history_bundle(frame), d/"history")
            export_correlation(correlation_bundle(frame), d/"correlation")
            export_forecast(self.result, self.single, d/"forecast")
            for path in [d/"history/history_hourly.png", d/"correlation/pearson_heatmap.png",
                         d/"forecast/test_24h.png", d/"forecast/future_24h.csv",
                         d/"forecast/analysis_report.md", d/"forecast/horizon_metrics.csv"]:
                self.assertGreater(path.stat().st_size, 0)
            self.assertEqual(before, hashlib.sha256(db.read_bytes()).hexdigest())



class ChartRenderingTests(unittest.TestCase):
    def test_png_rendering(self):
        from analysis.v07_charts import history_png, scatter_png, forecast_png, horizon_png
        from io import BytesIO
        from PIL import Image
        with tempfile.TemporaryDirectory() as directory:
            db = Path(directory) / "charts.db"
            series = synthetic_series()
            make_db(db, series)
            frame = snapshot(db)
            corr = correlation_bundle(frame)
            r = experiment(series)
            names = BASELINES + (r["meta"]["selected"],)
            pictures = [
                history_png(hourly(frame)),
                history_png(history_bundle(frame, "2010-01-01", "2010-01-02")["hourly"]),
                scatter_png(corr, "temperature", "humidity"),
                scatter_png(correlation_bundle(frame, "2010-01-01", "2010-01-02"),
                            "temperature", "pressure"),
                forecast_png(r["test"], names, "Test", True),
                forecast_png(r["future"], names, "Future", True),
                forecast_png(r["future"].iloc[:0], names, "No forecast", True),
                horizon_png(r["horizon_metrics"], names),
            ]
            for raw in pictures:
                with Image.open(BytesIO(raw)) as image:
                    self.assertEqual(image.format, "PNG")
                    self.assertGreater(image.width, 800)
                    self.assertGreater(image.height, 200)
                    image.verify()


class GuiNamingRegressionTests(unittest.TestCase):
    def test_analysis_does_not_shadow_qt_virtual_methods(self):
        """A static regression check that works without importing Qt."""
        import ast
        source = Path(__file__).resolve().parents[1] / "analysis" / "gui.py"
        tree = ast.parse(source.read_text(encoding="utf-8"))
        window = next(node for node in tree.body
                      if isinstance(node, ast.ClassDef) and node.name == "Analysis")
        attributes = {
            node.attr for node in ast.walk(window)
            if isinstance(node, ast.Attribute)
            and isinstance(node.value, ast.Name) and node.value.id == "self"
            and isinstance(node.ctx, ast.Store)
        }
        reserved = {
            "metric", "paintEngine", "event", "eventFilter",
            "paintEvent", "closeEvent", "showEvent", "hideEvent",
            "resizeEvent", "sizeHint", "minimumSizeHint",
            "focusInEvent", "focusOutEvent", "keyPressEvent",
            "mousePressEvent", "mouseReleaseEvent",
        }
        self.assertFalse(attributes & reserved, attributes & reserved)
        self.assertIn("metric_combo", attributes)


if __name__ == "__main__":
    unittest.main()

