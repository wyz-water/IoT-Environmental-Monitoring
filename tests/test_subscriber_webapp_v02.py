"""组内 v0.2 协议兼容性测试：四字段信封、缺失值、主题一致性与 kPa 兼容。"""

from __future__ import annotations

import json
import unittest

from subscriber.webapp.protocol import ParseError, parse_message


class V02EnvelopeTest(unittest.TestCase):
    def test_valid_envelope(self):
        payload = json.dumps(
            {
                "metric": "temperature",
                "observed_at": "2026-12-07T19:00:00",
                "value": 21.5,
                "quality_flag": "valid",
            }
        )
        samples = parse_message("iot/environment/temperature", payload)
        self.assertEqual(len(samples), 1)
        sample = samples[0]
        self.assertEqual(sample.metric, "temperature")
        self.assertEqual(sample.value, 21.5)
        self.assertFalse(sample.missing)
        self.assertEqual(sample.ts_text, "2026-12-07 19:00:00")
        self.assertEqual(sample.unit, "℃")

    def test_missing_envelope(self):
        payload = json.dumps(
            {
                "metric": "humidity",
                "observed_at": "2026-12-07T19:00:00",
                "value": None,
                "quality_flag": "missing",
            }
        )
        samples = parse_message("iot/environment/humidity", payload)
        self.assertEqual(len(samples), 1)
        self.assertTrue(samples[0].missing)
        self.assertIsNone(samples[0].value)
        self.assertEqual(samples[0].unit, "%RH")

    def test_missing_without_flag_is_rejected(self):
        payload = json.dumps(
            {
                "metric": "pressure",
                "observed_at": "2026-12-07T19:00:00",
                "value": None,
                "quality_flag": "valid",
            }
        )
        with self.assertRaises(ParseError):
            parse_message("iot/environment/pressure", payload)

    def test_topic_metric_mismatch(self):
        payload = json.dumps(
            {
                "metric": "temperature",
                "observed_at": "2026-12-07T19:00:00",
                "value": 21.5,
                "quality_flag": "valid",
            }
        )
        with self.assertRaises(ParseError):
            parse_message("iot/environment/humidity", payload)

    def test_kpa_pressure_is_converted(self):
        payload = json.dumps(
            {
                "metric": "pressure",
                "observed_at": "2026-12-07T19:00:00",
                "value": 1.013,
                "quality_flag": "valid",
            }
        )
        samples = parse_message("iot/environment/pressure", payload)
        self.assertAlmostEqual(samples[0].value, 1013.0)
        self.assertEqual(samples[0].unit, "hPa")
        self.assertTrue(samples[0].warnings)


if __name__ == "__main__":
    unittest.main()
