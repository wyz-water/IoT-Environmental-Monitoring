"""数据仓（内存缓存 + CSV 导出）的单元测试。"""

from __future__ import annotations

import unittest

from subscriber.webapp.protocol import Sample
from subscriber.webapp.store import DataStore


def make_sample(metric: str = "temperature", value: float = 20.0, ts: float = 1000.0) -> Sample:
    return Sample(
        metric=metric,
        value=value,
        ts=ts,
        ts_text="2026-12-07 10:00:00",
        topic=f"iot/area1/{metric}",
        unit="℃" if metric == "temperature" else "%RH",
        qos=1,
        retain=False,
    )


class DataStoreTest(unittest.TestCase):
    def setUp(self) -> None:
        self.store = DataStore(max_points=5, max_log=10)

    def test_add_and_snapshot(self) -> None:
        sample = make_sample()
        self.store.add_sample(sample)
        self.store.add_message(
            topic=sample.topic,
            payload_size=32,
            samples=[sample],
            qos=1,
        )
        snap = self.store.snapshot()
        self.assertEqual(len(snap["series"]["temperature"]), 1)
        point = snap["series"]["temperature"][0]
        self.assertEqual(point["topic"], "iot/area1/temperature")
        self.assertEqual(snap["latest"]["temperature"]["v"], 20.0)
        self.assertEqual(snap["stats"]["messages"], 1)
        self.assertEqual(snap["stats"]["samples"], 1)
        self.assertEqual(snap["log"][0]["topic"], "iot/area1/temperature")

    def test_duplicate_timestamp_overwrites(self) -> None:
        self.store.add_sample(make_sample(value=20.0))
        self.store.add_sample(make_sample(value=21.0))
        points = self.store.snapshot()["series"]["temperature"]
        self.assertEqual(len(points), 1)
        self.assertEqual(points[0]["v"], 21.0)

    def test_max_points_pruned(self) -> None:
        for index in range(8):
            self.store.add_sample(make_sample(ts=1000.0 + index))
        points = self.store.snapshot()["series"]["temperature"]
        self.assertEqual(len(points), 5)
        self.assertEqual(points[-1]["v"], 20.0)

    def test_csv_contains_metadata(self) -> None:
        sample = make_sample()
        self.store.add_sample(sample)
        text = self.store.csv_text()
        self.assertTrue(text.startswith("\ufeff"))
        self.assertIn("时间,指标,数值,单位,主题,QoS,Retain,警告", text)
        self.assertIn("iot/area1/temperature", text)
        self.assertIn(",1,0,", text)

    def test_clear(self) -> None:
        self.store.add_sample(make_sample())
        self.store.add_message(topic="iot/area1/temperature", payload_size=1, samples=[])
        self.store.clear()
        snap = self.store.snapshot()
        self.assertEqual(snap["series"]["temperature"], [])
        self.assertEqual(snap["stats"]["messages"], 0)
        self.assertEqual(snap["log"], [])

    def test_error_log(self) -> None:
        entry = self.store.add_message(
            topic="iot/area1/temperature",
            payload_size=9,
            samples=[],
            error="解析失败",
        )
        self.assertFalse(entry["ok"])
        self.assertEqual(self.store.stats()["errors"], 1)


if __name__ == "__main__":
    unittest.main()
