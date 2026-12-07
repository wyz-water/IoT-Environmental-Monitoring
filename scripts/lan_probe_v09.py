"""Test authenticated MQTT 3.1.1 on the isolated LAN broker with synthetic messages."""
import argparse
from getpass import getpass
from contextlib import ExitStack
import socket
import threading
import uuid

from scripts.lan_v09 import ROLES, private_ip, valid_port


class ProbeClient:
    def __init__(self, host, port, username=None, password=None, timeout=8):
        import paho.mqtt.client as mqtt
        self.host, self.port, self.timeout = host, port, timeout
        self.conn_event = threading.Event()
        self.sub_event = threading.Event()
        self.msg_event = threading.Event()
        self.reason = None
        self.sub_ok = False
        self.expected = None
        self.mqtt = mqtt
        self.client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2,
                                  client_id="probe-" + uuid.uuid4().hex[:16],
                                  protocol=mqtt.MQTTv311, reconnect_on_failure=False)
        if username is not None:
            self.client.username_pw_set(username, password)

        def connected(client, userdata, flags, reason_code, properties):
            self.reason = reason_code
            self.conn_event.set()

        def subscribed(client, userdata, mid, reason_codes, properties):
            self.sub_ok = bool(reason_codes) and not any(c.is_failure for c in reason_codes)
            self.sub_event.set()

        def received(client, userdata, message):
            if self.expected == (message.topic, message.payload):
                self.msg_event.set()

        self.client.on_connect = connected
        self.client.on_subscribe = subscribed
        self.client.on_message = received

    def connect(self):
        rc = self.client.connect(self.host, self.port, keepalive=30)
        if rc != self.mqtt.MQTT_ERR_SUCCESS:
            raise RuntimeError(f"TCP/MQTT connection setup failed: rc={rc}")
        self.client.loop_start()
        if not self.conn_event.wait(self.timeout) or self.reason is None:
            raise TimeoutError("No CONNACK; rejection not established")
        return not self.reason.is_failure

    def subscribe(self, topic, payload):
        self.expected = (topic, payload)
        rc, _ = self.client.subscribe(topic, qos=1)
        if rc != self.mqtt.MQTT_ERR_SUCCESS or not self.sub_event.wait(self.timeout) or not self.sub_ok:
            raise RuntimeError("Subscription not confirmed")

    def publish(self, topic, payload):
        info = self.client.publish(topic, payload, qos=1, retain=False)
        if info.rc != self.mqtt.MQTT_ERR_SUCCESS:
            raise RuntimeError(f"Publish failed: rc={info.rc}")
        info.wait_for_publish(timeout=self.timeout)
        if not info.is_published():
            raise TimeoutError("No PUBACK")

    def close(self):
        try:
            self.client.disconnect()
        finally:
            self.client.loop_stop()


def check(host, port, passwords, factory=ProbeClient):
    """Each connection closes even if a check fails; no course observations are published."""
    def report(name, ok):
        print(f"{name}: {'PASS' if ok else 'FAIL'}", flush=True)
        return bool(ok)

    outcomes = []
    # Refused CONNACK is required; a network error or timeout cannot count as rejection.
    for label, role, password in (
        ("anonymous rejected", None, None),
        ("wrong password rejected", "publisher", uuid.uuid4().hex),
    ):
        with ExitStack() as stack:
            c = factory(host, port, role, password)
            stack.callback(c.close)
            allowed = c.connect()
            outcomes.append(report(label, not allowed and getattr(c.reason, "value", None) in (134, 135)))
    with ExitStack() as stack:
        clients = {}
        for role in ROLES:
            c = factory(host, port, role, passwords[role])
            stack.callback(c.close)
            allowed = c.connect()
            outcomes.append(report(f"{role} authenticated", allowed))
            if not allowed:
                raise RuntimeError(f"{role} denied; check credentials")
            clients[role] = c
        token = uuid.uuid4().hex
        topic = "iot/diagnostics/v09/" + token
        payload = ("synthetic-probe:" + token).encode("ascii")
        for role in ("subscriber", "analysis"):
            clients[role].subscribe(topic, payload)
            outcomes.append(report(f"{role} SUBACK", True))
        clients["publisher"].publish(topic, payload)
        outcomes.append(report("publisher PUBACK", True))
        for role in ("subscriber", "analysis"):
            outcomes.append(report(f"{role} exact synthetic payload", clients[role].msg_event.wait(clients[role].timeout)))
    return all(outcomes)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--host", required=True)
    p.add_argument("--port", type=int, default=1884)
    a = p.parse_args()
    try:
        host, port = private_ip(a.host), valid_port(a.port)
        with socket.create_connection((host, port), timeout=5):
            print("TCP reachable: PASS")
        passwords = {role: getpass(f"{role} password: ") for role in ROLES}
        if not all(passwords.values()):
            raise ValueError("All three test passwords are required")
        passed = check(host, port, passwords)
        print("LAN_PROBE_OK" if passed else "LAN_PROBE_FAILED")
        return 0 if passed else 1
    except (Exception, KeyboardInterrupt) as exc:
        print("LAN_PROBE_FAILED:", exc)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
