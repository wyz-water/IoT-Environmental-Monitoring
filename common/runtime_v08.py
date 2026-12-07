"""Non-Qt state, MQTT transport and interruptible QoS 1 playback."""
from collections import OrderedDict, deque
from dataclasses import dataclass
from datetime import datetime
import threading
import time
import uuid

METRICS = ("temperature", "humidity", "pressure")
NAMES = {"temperature": "温度", "humidity": "相对湿度", "pressure": "气压"}
UNITS = {"temperature": "°C", "humidity": "% RH", "pressure": "hPa"}
COLORS = {"temperature": "#C96A26", "humidity": "#2874B8", "pressure": "#16877B"}


@dataclass(frozen=True)
class ConnectionState:
    phase: str
    detail: str
    received: int
    duplicates: int
    errors: int


class BrokerSession:
    """Paho callbacks never access Qt. The UI polls an immutable state snapshot."""
    def __init__(self):
        self._lock = threading.RLock()
        self._client = None
        self._phase = "offline"
        self._detail = "未连接"
        self._received = self._duplicates = self._errors = 0

    def state(self):
        with self._lock:
            return ConnectionState(self._phase, self._detail, self._received,
                                   self._duplicates, self._errors)

    def client(self):
        with self._lock:
            return self._client

    def ready(self):
        return self.state().phase == "ready"

    def _update(self, client, phase, text):
        with self._lock:
            if client is self._client:
                self._phase, self._detail = phase, text

    def start(self, host, port, username="", password="", subscribe=False, receiver=None):
        import paho.mqtt.client as mqtt
        from common.protocol_v02 import decode
        if not host.strip():
            raise ValueError("Broker 地址不能为空")
        if self.client() is not None:
            raise RuntimeError("请先断开已有连接")
        c = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2,
                        client_id="iot08-" + uuid.uuid4().hex[:16],
                        protocol=mqtt.MQTTv311)
        if username:
            c.username_pw_set(username, password)
        c.reconnect_delay_set(min_delay=1, max_delay=15)

        def connected(client, userdata, flags, reason_code, properties):
            if reason_code.is_failure:
                self._update(client, "error", f"连接被拒绝：{reason_code}")
                return
            if subscribe:
                self._update(client, "connecting", "等待订阅确认")
                rc, _ = client.subscribe("iot/environment/#", qos=1)
                if rc != mqtt.MQTT_ERR_SUCCESS:
                    self._update(client, "error", f"订阅请求失败：{rc}")
            else:
                self._update(client, "ready", "已连接 · MQTT 3.1.1")

        def subscribed(client, userdata, mid, reason_codes, properties):
            ok = bool(reason_codes) and not any(code.is_failure for code in reason_codes)
            self._update(client, "ready" if ok else "error",
                         "订阅就绪 · QoS 1" if ok else "订阅被拒绝")

        def disconnected(client, userdata, flags, reason_code, properties):
            self._update(client, "connecting", "连接断开 · 等待重连")

        def connect_failed(client, userdata):
            self._update(client, "connecting", "连接失败 · 自动重试")

        def incoming(client, userdata, message):
            with self._lock:
                if client is not self._client:
                    return
            try:
                row = decode(message.topic, message.payload)
                result = receiver(row) if receiver is not None else None
                with self._lock:
                    if client is self._client:
                        self._received += 1
                        self._duplicates += int(result is False)
            except Exception as exc:
                with self._lock:
                    if client is self._client:
                        self._errors += 1
                        self._detail = "消息处理失败：" + str(exc)

        c.on_connect = connected
        c.on_subscribe = subscribed
        c.on_disconnect = disconnected
        c.on_connect_fail = connect_failed
        c.on_message = incoming
        with self._lock:
            self._client = c
            self._phase, self._detail = "connecting", "正在连接 Broker"
        try:
            c.connect_async(host.strip(), int(port), keepalive=60)
            c.loop_start()
        except Exception:
            self.stop()
            raise

    def stop(self):
        # Detach before waiting for callbacks. Never hold a lock across loop_stop.
        with self._lock:
            client, self._client = self._client, None
            self._phase, self._detail = "offline", "未连接"
        if client is not None:
            try:
                client.disconnect()
            finally:
                client.loop_stop()


class RecentBuffer:
    """Bounded per-metric observation cache, independent of redraw frequency."""
    def __init__(self, capacity=2000, log_limit=120):
        if capacity < 1 or log_limit < 1:
            raise ValueError("capacity must be positive")
        self.capacity = capacity
        self._lock = threading.Lock()
        self._series = {m: OrderedDict() for m in METRICS}
        self._logs = deque(maxlen=log_limit)
        self._total = self._duplicates = self._missing = self._revision = 0

    def receive(self, record):
        m = record["metric"]
        stamp = record["observed_at"]
        val = record["value"]
        with self._lock:
            self._total += 1
            series = self._series[m]
            if stamp in series:
                self._duplicates += 1
                self._revision += 1
                return False
            series[stamp] = val
            if len(series) > self.capacity:
                series.popitem(last=False)
            self._missing += int(val is None)
            shown = "缺失" if val is None else f"{val:g} {UNITS[m]}"
            self._logs.append(f"{stamp.replace('T', ' ')}  {NAMES[m]}  {shown}")
            self._revision += 1
            return True

    def clear(self):
        with self._lock:
            for series in self._series.values():
                series.clear()
            self._logs.clear()
            self._total = self._duplicates = self._missing = 0
            self._revision += 1

    def snapshot(self, since=-1):
        with self._lock:
            if since == self._revision:
                return None
            return {
                "revision": self._revision, "total": self._total,
                "duplicates": self._duplicates, "missing": self._missing,
                "series": {m: sorted(v.items()) for m, v in self._series.items()},
                "logs": list(self._logs),
            }


class Playback:
    """Worker state shared with UI through a lock, not a QObject signal."""
    def __init__(self):
        self.stop_flag = threading.Event()
        self.pause_flag = threading.Event()
        self._lock = threading.Lock()
        self._ack = self._total = 0

    def begin(self, total):
        self.stop_flag.clear()
        self.pause_flag.clear()
        with self._lock:
            self._ack, self._total = 0, total

    def progress(self):
        with self._lock:
            return self._ack, self._total

    def stop(self):
        self.stop_flag.set()
        self.pause_flag.clear()

    def run(self, rows, client, encoder, delay, timeout=10):
        ack = 0
        try:
            for row in rows:
                while self.pause_flag.is_set() and not self.stop_flag.wait(.05):
                    pass
                if self.stop_flag.is_set():
                    break
                if not client.is_connected():
                    raise RuntimeError("MQTT 连接已断开，请重新开始回放")
                topic, payload = encoder(row)
                info = client.publish(topic, payload, qos=1, retain=False)
                if int(info.rc) != 0:
                    raise RuntimeError(f"发布失败：MQTT rc={info.rc}")
                deadline = time.monotonic() + timeout
                while not info.is_published():
                    if self.stop_flag.is_set():
                        break
                    remain = deadline-time.monotonic()
                    if remain <= 0:
                        raise TimeoutError("Broker 确认超时")
                    info.wait_for_publish(timeout=min(.1, remain))
                if info.is_published():
                    ack += 1
                    with self._lock:
                        self._ack = ack
                if self.stop_flag.wait(delay):
                    break
            return {"ack": ack, "total": len(rows), "stopped": self.stop_flag.is_set(),
                    "error": ""}
        except Exception as exc:
            return {"ack": ack, "total": len(rows), "stopped": self.stop_flag.is_set(),
                    "error": str(exc)}


def epoch_seconds(stamp):
    return (datetime.fromisoformat(str(stamp)) - datetime(1970, 1, 1)).total_seconds()
