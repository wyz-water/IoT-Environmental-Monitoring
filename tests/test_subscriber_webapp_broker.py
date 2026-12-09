"""内置 Broker + MQTT 客户端的端到端单元测试（不依赖外部 Mosquitto）。"""

from __future__ import annotations

import threading
import time
import unittest

from subscriber.webapp.mini_broker import MiniBroker
from subscriber.webapp.mqtt_client import MQTTClient


def collector(store: list[dict], done: threading.Event | None = None):
    def on_message(topic: str, payload: bytes, qos: int = 0, retain: bool = False) -> None:
        store.append({"topic": topic, "payload": payload, "qos": qos, "retain": retain})
        if done is not None:
            done.set()

    return on_message


class BrokerE2ETest(unittest.TestCase):
    def setUp(self) -> None:
        self.broker = MiniBroker(host="127.0.0.1", port=0)
        self.broker.start()
        self.clients: list[MQTTClient] = []

    def tearDown(self) -> None:
        for client in self.clients:
            client.stop(timeout=1.5)
        self.broker.stop()

    def make_client(self, **kwargs) -> MQTTClient:
        client = MQTTClient(host="127.0.0.1", port=self.broker.port, **kwargs)
        self.clients.append(client)
        return client

    def test_publish_subscribe_qos1(self) -> None:
        received: list[dict] = []
        done = threading.Event()
        sub = self.make_client(client_id="sub-1", on_message=collector(received, done))
        sub.set_subscriptions([("iot/area1/+", 1)])
        sub.start()
        self.assertTrue(sub.wait_connected(3.0), sub.detail)

        pub = self.make_client(client_id="pub-1")
        pub.start()
        self.assertTrue(pub.wait_connected(3.0))
        self.assertTrue(pub.publish("iot/area1/temperature", '{"timestamp":"2026-12-07T10:00:00","value":21.5}', qos=1))

        self.assertTrue(done.wait(3.0), "订阅端未在 3 秒内收到消息")
        self.assertEqual(received[0]["topic"], "iot/area1/temperature")
        self.assertEqual(received[0]["qos"], 1)

    def test_retained_message_on_subscribe(self) -> None:
        pub = self.make_client(client_id="pub-retain")
        pub.start()
        self.assertTrue(pub.wait_connected(3.0))
        self.assertTrue(pub.publish("iot/area1/humidity", "55.0", qos=1, retain=True))

        received: list[dict] = []
        done = threading.Event()
        sub = self.make_client(client_id="sub-retain", on_message=collector(received, done))
        sub.set_subscriptions([("iot/area1/humidity", 1)])
        sub.start()
        self.assertTrue(sub.wait_connected(3.0))
        self.assertTrue(done.wait(3.0), "订阅后未收到保留消息")
        self.assertTrue(received[0]["retain"])
        self.assertEqual(received[0]["payload"], b"55.0")

    def test_unsubscribe(self) -> None:
        received: list[dict] = []
        sub = self.make_client(client_id="sub-unsub", on_message=collector(received))
        sub.set_subscriptions([("iot/area1/pressure", 1)])
        sub.start()
        self.assertTrue(sub.wait_connected(3.0))
        sub.unsubscribe("iot/area1/pressure")
        time.sleep(0.3)

        pub = self.make_client(client_id="pub-unsub")
        pub.start()
        self.assertTrue(pub.wait_connected(3.0))
        pub.publish("iot/area1/pressure", "1013.2", qos=1)
        time.sleep(0.6)
        self.assertEqual(received, [])

    def test_wildcard_only_matches_topic(self) -> None:
        received: list[dict] = []
        sub = self.make_client(client_id="sub-wild", on_message=collector(received))
        sub.set_subscriptions([("iot/+/temperature", 1)])
        sub.start()
        self.assertTrue(sub.wait_connected(3.0))

        pub = self.make_client(client_id="pub-wild")
        pub.start()
        self.assertTrue(pub.wait_connected(3.0))
        pub.publish("iot/area1/humidity", "60", qos=1)
        pub.publish("iot/area2/temperature", "22", qos=1)
        time.sleep(0.7)
        self.assertEqual(len(received), 1)
        self.assertEqual(received[0]["topic"], "iot/area2/temperature")


if __name__ == "__main__":
    unittest.main()
