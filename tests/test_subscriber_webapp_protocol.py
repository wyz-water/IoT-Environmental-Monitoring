"""报文解析的单元测试（课程样例格式 + 推荐信封格式）。"""

from __future__ import annotations

import json
import unittest

from subscriber.webapp.protocol import ParseError, infer_metric, parse_message, parse_timestamp


class CourseFormatTest(unittest.TestCase):
    def test_timestamp_map(self) -> None:
        payload = json.dumps({"2014-02-13T00:00:00": "8.5"}).encode()
        samples = parse_message("iot/area1/temperature", payload, qos=1, retain=False)
        self.assertEqual(len(samples), 1)
        sample = samples[0]
        self.assertEqual(sample.metric, "temperature")
        self.assertAlmostEqual(sample.value, 8.5)
        self.assertEqual(sample.topic, "iot/area1/temperature")
        self.assertEqual(sample.unit, "℃")
        self.assertEqual(sample.qos, 1)
        self.assertAlmostEqual(sample.ts, parse_timestamp("2014-02-13T00:00:00", 0)[0])

    def test_timestamp_map_multiple_entries(self) -> None:
        payload = json.dumps(
            {
                "2014-02-13T00:00:00": "8.5",
                "2014-02-13T00:10:00": "8.7",
                "2014-02-13T00:20:00": "",
            }
        ).encode()
        samples = parse_message("iot/area1/temperature", payload)
        self.assertEqual(len(samples), 2)
        self.assertEqual([round(s.value, 1) for s in samples], [8.5, 8.7])

    def test_value_must_be_numeric(self) -> None:
        payload = json.dumps({"2014-02-13T00:00:00": "not-a-number"}).encode()
        with self.assertRaises(ParseError):
            parse_message("iot/area1/temperature", payload)


class EnvelopeFormatTest(unittest.TestCase):
    def test_single_value_envelope(self) -> None:
        payload = json.dumps(
            {"timestamp": "2026-12-07 10:00:00", "value": 21.5, "unit": "℃"}
        ).encode()
        samples = parse_message("iot/area1/temperature", payload)
        self.assertEqual(len(samples), 1)
        self.assertAlmostEqual(samples[0].value, 21.5)
        self.assertEqual(samples[0].metric, "temperature")

    def test_multi_metric_object(self) -> None:
        payload = json.dumps(
            {
                "timestamp": "2026-12-07T10:00:00",
                "temperature": 21.5,
                "humidity": 55,
                "pressure": 1013.2,
            }
        ).encode()
        samples = parse_message("iot/area1/environment", payload)
        metrics = sorted(s.metric for s in samples)
        self.assertEqual(metrics, ["humidity", "pressure", "temperature"])
        self.assertEqual({s.topic for s in samples}, {"iot/area1/environment"})


class ToleranceTest(unittest.TestCase):
    def test_out_of_range_only_warns(self) -> None:
        payload = json.dumps({"2014-02-13T00:00:00": "999"}).encode()
        samples = parse_message("iot/area1/temperature", payload)
        self.assertEqual(len(samples), 1)
        self.assertTrue(samples[0].warnings)

    def test_invalid_json_raises(self) -> None:
        with self.assertRaises(ParseError):
            parse_message("iot/area1/temperature", b"{not json")

    def test_empty_payload_raises(self) -> None:
        with self.assertRaises(ParseError):
            parse_message("iot/area1/temperature", b"")

    def test_infer_from_topic_segments(self) -> None:
        self.assertEqual(infer_metric("home/room/temp"), "temperature")
        self.assertEqual(infer_metric("iot/area1/humidity"), "humidity")
        self.assertEqual(infer_metric("iot/area1/pressure"), "pressure")
        self.assertIsNone(infer_metric("iot/area1/data"))


if __name__ == "__main__":
    unittest.main()
