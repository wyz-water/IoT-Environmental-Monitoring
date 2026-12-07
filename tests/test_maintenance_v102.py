"""Boundary and compatibility regressions for source maintenance v1.0.2."""
import unittest
from pathlib import Path
import tempfile
import json
from common.data_reader import read_observations, read_dataset
from common.protocol_v02 import encode, decode

ROOT = Path(__file__).resolve().parents[1]

class ReaderBoundaryTests(unittest.TestCase):
    def read_value(self, payload):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "temperature.txt"
            path.write_text(payload, encoding="utf-8")
            return read_observations(path, "temperature")

    def test_json_booleans_not_measurements(self):
        for value in ("true", "false"):
            with self.subTest(value=value):
                with self.assertRaisesRegex(ValueError, r"temperature\.txt:1: Boolean"):
                    self.read_value('{"2014-01-01T00:00:00":' + value + '}')

    def test_empty_object_rejected(self):
        with self.assertRaisesRegex(ValueError, "nonempty JSON object"):
            self.read_value("{}")

    def test_non_object_rejected(self):
        for value in ("null", "[]", "1", '"text"'):
            with self.subTest(value=value):
                with self.assertRaisesRegex(ValueError, "nonempty JSON object"):
                    self.read_value(value)

    def test_original_numeric_and_missing_formats_retained(self):
        rows = self.read_value(
            '\n{"2014-01-01T00:40:00":null,"2014-01-01T00:20:00":"  "}\n'
            '{"2014-01-01T00:30:00":"-2.5","2014-01-01T00:00:00":0}\n'
        )
        self.assertEqual([row["value"] for row in rows], [0.0, None, -2.5, None])
        self.assertEqual([row["quality_flag"] for row in rows], ["valid", "missing", "valid", "missing"])
        for row in rows:
            self.assertEqual(decode(*encode(row)), row)

    def test_nonfinite_rejected(self):
        for value in ("NaN", '"Infinity"', "1e400"):
            with self.subTest(value=value):
                with self.assertRaisesRegex(ValueError, "Nonfinite"):
                    self.read_value('{"2014-01-01T00:00:00":' + value + '}')

    def test_blank_lines_and_blank_file_policy_unchanged(self):
        self.assertEqual(self.read_value("\n \n"), [])

    def test_existing_two_sample_datasets(self):
        for path, total, missing in (
            ("data/sample/mqtt_v03", 6, 3),
            ("data/sample/release_v10", 18, 2),
        ):
            with self.subTest(path=path):
                rows = read_dataset(ROOT / path)
                self.assertEqual(len(rows), total)
                self.assertEqual(sum(r["value"] is None for r in rows), missing)
                self.assertEqual(rows, sorted(rows, key=lambda r: (r["observed_at"], r["metric"])))
                for row in rows:
                    self.assertEqual(decode(*encode(row)), row)

class HistoricalEntryTests(unittest.TestCase):
    def test_v07_batch_uses_legacy_gui(self):
        text = (ROOT/"run_analysis_v07.bat").read_text(encoding="utf-8")
        commands = [line.strip() for line in text.splitlines() if "-m analysis." in line]
        self.assertEqual(len(commands), 2)
        self.assertTrue(all(line.endswith("-m analysis.gui_v073") for line in commands))

if __name__ == "__main__":
    unittest.main()
