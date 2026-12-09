"""AppContext 演示模式集成测试：内置 Broker + 模拟发布器 + 解析入库。"""

from __future__ import annotations

import time
import unittest

from subscriber.webapp.context import AppContext, AppError, Settings


class AppContextDemoTest(unittest.TestCase):
    def setUp(self) -> None:
        self.settings = Settings(
            demo=True,
            demo_port=0,
            simulator="synthetic",
            sim_interval_ms=300,
            sim_speed=900,
            allow_simulator=True,
            open_browser=False,
        )
        self.ctx = AppContext(self.settings)
        self.ctx.start()
        self.addCleanup(self.ctx.shutdown)

    def wait_for(self, predicate, timeout: float = 6.0) -> bool:
        deadline = time.time() + timeout
        while time.time() < deadline:
            if predicate():
                return True
            time.sleep(0.1)
        return False

    def test_samples_flow_into_store(self) -> None:
        self.assertTrue(
            self.wait_for(lambda: self.ctx.store.stats()["samples"] >= 3),
            "模拟发布的数据没有进入数据仓",
        )
        snapshot = self.ctx.snapshot()
        self.assertEqual(snapshot["mode"], "demo")
        self.assertEqual(snapshot["broker"]["state"], "connected")
        for metric in ("temperature", "humidity", "pressure"):
            self.assertGreaterEqual(len(snapshot["series"][metric]), 1)
            self.assertIn("v", snapshot["latest"][metric])
        self.assertGreaterEqual(snapshot["stats"]["messages"], 3)
        self.assertEqual(snapshot["stats"]["errors"], 0)
        self.assertTrue(snapshot["simulator"]["running"])

    def test_subscribe_and_unsubscribe(self) -> None:
        self.assertTrue(self.wait_for(lambda: self.ctx.store.stats()["samples"] >= 1))
        self.ctx.subscribe("iot/area2/temperature", 0)
        topics = [item["topic"] for item in self.ctx.client.subscriptions()]
        self.assertIn("iot/area2/temperature", topics)
        self.ctx.unsubscribe("iot/area2/temperature")
        topics = [item["topic"] for item in self.ctx.client.subscriptions()]
        self.assertNotIn("iot/area2/temperature", topics)

    def test_invalid_filter_rejected(self) -> None:
        with self.assertRaises(AppError):
            self.ctx.subscribe("iot/#/temperature", 1)
        with self.assertRaises(AppError):
            self.ctx.subscribe("iot/area1/temp#", 1)

    def test_demo_mode_rejects_broker_change(self) -> None:
        with self.assertRaises(AppError):
            self.ctx.connect("10.0.0.9", 1883, [])

    def test_clear(self) -> None:
        self.assertTrue(self.wait_for(lambda: self.ctx.store.stats()["samples"] >= 1))
        self.ctx.start_simulator("off")
        time.sleep(0.3)
        self.ctx.clear()
        self.assertEqual(self.ctx.store.stats()["samples"], 0)
        self.assertEqual(self.ctx.store.stats()["messages"], 0)


if __name__ == "__main__":
    unittest.main()
