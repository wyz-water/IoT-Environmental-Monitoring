"""Opt-in live test: set MQTT_INTEGRATION=1 before running unittest."""
import os
import threading
import unittest
from types import SimpleNamespace
from common.protocol_v02 import encode, decode

@unittest.skipUnless(os.getenv("MQTT_INTEGRATION") == "1", "Requires running local broker")
class LiveTest(unittest.TestCase):
    def test_roundtrip(self):
        from common.mqtt_client import client_for, start
        a = SimpleNamespace(host="127.0.0.1", port=1883, username=None)
        sub, pub = client_for(a, "test-sub"), client_for(a, "test-pub")
        ready, connected, received = threading.Event(), threading.Event(), threading.Event()
        record = dict(metric="temperature", observed_at="2000-01-01T00:00:00",
                      value=None, quality_flag="missing")
        topic, payload = encode(record)
        def message(c,u,m):
            if decode(m.topic,m.payload) == record:
                received.set()
        sub.on_connect = lambda c,u,f,r,p: c.subscribe(topic,1) if not r.is_failure else None
        sub.on_subscribe = lambda c,u,m,r,p: ready.set() if not any(x.is_failure for x in r) else None
        sub.on_message = message
        pub.on_connect = lambda c,u,f,r,p: connected.set() if not r.is_failure else None
        try:
            start(sub,a,ready)
            start(pub,a,connected)
            info=pub.publish(topic,payload,qos=1)
            info.wait_for_publish(10)
            self.assertTrue(info.is_published())
            self.assertTrue(received.wait(10))
        finally:
            for c in (sub,pub):
                c.disconnect()
                c.loop_stop()
