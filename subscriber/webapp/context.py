"""订阅端应用上下文：把 MQTT 客户端、数据仓、事件分发、模拟器和演示 Broker 装配在一起。

server.py 只负责 HTTP 协议，所有业务动作都通过 AppContext 完成。
"""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field
from pathlib import Path

from . import __version__
from .hub import EventHub
from .mini_broker import MiniBroker
from .mqtt_client import MQTTClient
from .paths import DEFAULT_DATA_DIR
from .protocol import METRIC_ORDER, ParseError, metric_meta, parse_message
from .simulator import SensorSimulator
from .store import DataStore

DEFAULT_TOPICS = [{"topic": "iot/environment/+", "qos": 1}]


class AppError(ValueError):
    """可以直接展示给界面用户的操作错误。"""


@dataclass
class Settings:
    demo: bool = False
    broker_host: str = "127.0.0.1"
    broker_port: int = 1883
    client_id: str = ""
    topics: list = field(default_factory=lambda: [dict(item) for item in DEFAULT_TOPICS])
    keepalive: int = 30
    username: str | None = None
    password: str | None = None
    http_host: str = "127.0.0.1"
    http_port: int = 8788
    demo_port: int = 18883
    simulator: str = "off"
    sim_speed: float = 900.0
    sim_interval_ms: int = 2000
    data_dir: str = ""
    allow_simulator: bool = False
    open_browser: bool = True
    max_points: int = 2000


class AppContext:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.store = DataStore(max_points=settings.max_points)
        self.hub = EventHub()
        self.mode = "demo" if settings.demo else "broker"
        self.broker: MiniBroker | None = None
        self.client: MQTTClient | None = None
        self.simulator: SensorSimulator | None = None
        self._lock = threading.RLock()
        self._started_at = time.time()
        self._status = {
            "state": "idle",
            "detail": "尚未启动",
            "at": int(time.time() * 1000),
        }

    # ---------- 启停 ----------

    def start(self) -> None:
        if self.settings.demo:
            self._start_demo_broker()
        self._start_client()
        if self.settings.simulator in ("synthetic", "replay"):
            try:
                self.start_simulator(self.settings.simulator)
            except AppError:
                pass

    def _start_demo_broker(self) -> None:
        last_error: Exception | None = None
        for offset in range(0, 5):
            port = self.settings.demo_port + offset
            try:
                broker = MiniBroker(host="127.0.0.1", port=port)
                broker.start()
                self.broker = broker
                self.settings.broker_host = "127.0.0.1"
                self.settings.broker_port = broker.port
                return
            except OSError as exc:
                last_error = exc
        raise AppError(f"演示 Broker 启动失败（端口 {self.settings.demo_port} 起不可用）：{last_error}")

    def _start_client(self) -> None:
        topics = [(item["topic"], int(item.get("qos", 1))) for item in self.settings.topics]
        client = MQTTClient(
            host=self.settings.broker_host,
            port=self.settings.broker_port,
            client_id=self.settings.client_id or None,
            keepalive=self.settings.keepalive,
            username=self.settings.username,
            password=self.settings.password,
            on_message=self._on_message,
            on_status=self._on_status,
        )
        if topics:
            client.set_subscriptions(topics)
        with self._lock:
            self.client = client
        client.start()

    def shutdown(self) -> None:
        if self.simulator:
            self.simulator.stop()
            self.simulator = None
        client = self.client
        if client:
            client.stop()
        broker = self.broker
        if broker:
            broker.stop()

    # ---------- 回调 ----------

    def _on_status(self, state: str, detail: str) -> None:
        self._status = {"state": state, "detail": detail, "at": int(time.time() * 1000)}
        self.hub.publish("status", self.status_payload())

    def _on_message(self, topic: str, payload: bytes, qos: int = 0, retain: bool = False) -> None:
        size = len(payload)
        now = time.time()
        try:
            samples = parse_message(topic, payload, qos=qos, retain=retain, now=now)
        except ParseError as exc:
            entry = self.store.add_message(
                topic=topic,
                payload_size=size,
                samples=[],
                error=str(exc),
                qos=qos,
                retain=retain,
            )
            self._publish_message(entry, [])
            return

        warnings: list[str] = []
        for sample in samples:
            if not sample.missing:
                self.store.add_sample(sample)
            if sample.warnings:
                warnings.extend(w for w in sample.warnings if w not in warnings)
        note = "；".join(warnings[:3]) if warnings else ""
        entry = self.store.add_message(
            topic=topic,
            payload_size=size,
            samples=samples,
            qos=qos,
            retain=retain,
            note=note,
        )
        points = [sample.to_point() for sample in samples if not sample.missing]
        self._publish_message(entry, points)
        for sample in samples:
            if sample.missing:
                self.hub.publish(
                    "missing",
                    {
                        "metric": sample.metric,
                        "t": int(sample.ts * 1000),
                        "ts": sample.ts_text,
                        "topic": sample.topic,
                        "unit": sample.unit,
                        "note": note or "quality_flag=missing",
                    },
                )

    def _publish_message(self, entry: dict, points: list[dict]) -> None:
        if points:
            self.hub.publish("points", {"points": points})
        self.hub.publish("log", entry)
        self.hub.publish("stats", self.stats_payload())

    # ---------- 只读视图 ----------

    def status_payload(self) -> dict:
        client = self.client
        return {
            "mode": self.mode,
            "demo": self.settings.demo,
            "broker": {
                "host": self.settings.broker_host,
                "port": self.settings.broker_port,
                "client_id": client.client_id if client else "",
                "keepalive": self.settings.keepalive,
                "state": self._status.get("state", "idle"),
                "detail": self._status.get("detail", ""),
                "at": self._status.get("at"),
                "reconnects": client.reconnects if client else 0,
                "connected_since": int(client.connected_since * 1000)
                if client and client.connected_since
                else None,
            },
            "subscriptions": client.subscriptions() if client else list(self.settings.topics),
            "allow_simulator": self.settings.allow_simulator,
        }

    def simulator_status(self) -> dict:
        if self.simulator:
            return self.simulator.status()
        return {
            "running": False,
            "mode": "off",
            "speed": self.settings.sim_speed,
            "interval_ms": self.settings.sim_interval_ms,
            "sent": 0,
            "error": "",
            "started_at": None,
        }

    def stats_payload(self) -> dict:
        return {
            "stats": self.store.stats(),
            "simulator": self.simulator_status(),
            "broker": self.status_payload()["broker"],
            "now": int(time.time() * 1000),
        }

    def snapshot(self) -> dict:
        data = self.store.snapshot(limit_per_metric=600)
        data.update(self.status_payload())
        data["simulator"] = self.simulator_status()
        data["metrics"] = [metric_meta(metric) for metric in METRIC_ORDER]
        data["server"] = {
            "version": __version__,
            "started_at": int(self._started_at * 1000),
            "now": int(time.time() * 1000),
        }
        return data

    # ---------- 操作 ----------

    def connect(
        self,
        host: str | None = None,
        port: int | None = None,
        topics: list | None = None,
    ) -> dict:
        with self._lock:
            host = (host or self.settings.broker_host).strip()
            try:
                port = int(port if port is not None else self.settings.broker_port)
            except (TypeError, ValueError):
                raise AppError("Broker 端口必须是数字") from None
            if not host:
                raise AppError("Broker 地址不能为空")
            if not 1 <= port <= 65535:
                raise AppError("Broker 端口必须在 1~65535 之间")
            if self.settings.demo and (host != self.settings.broker_host or port != self.settings.broker_port):
                raise AppError("演示模式使用内置 Broker，不能修改地址/端口；连接真实 Broker 请用 --broker 启动")
            new_topics = self._normalize_topics(topics) if topics is not None else self.settings.topics
            if not new_topics:
                raise AppError("至少需要订阅一个主题")

            old = self.client
            sim_was_running = bool(self.simulator and self.simulator.running)
            sim_mode = self.simulator.mode if self.simulator else "off"
            sim_speed = self.simulator.speed if self.simulator else self.settings.sim_speed
            if self.simulator:
                self.simulator.stop()
                self.simulator = None
            if old:
                old.stop()

            self.settings.broker_host = host
            self.settings.broker_port = port
            self.settings.topics = new_topics
            self._start_client()
            if sim_was_running and sim_mode in ("synthetic", "replay"):
                self.start_simulator(sim_mode, speed=sim_speed)
            return self.status_payload()

    def subscribe(self, topic: str, qos: int = 1) -> dict:
        topic = validate_topic_filter(topic)
        qos = _normalize_qos(qos)
        client = self.client
        if not client:
            raise AppError("客户端尚未启动")
        client.subscribe(topic, qos)
        self.settings.topics = _upsert_topic(self.settings.topics, topic, qos)
        self.hub.publish("subscriptions", {"subscriptions": client.subscriptions()})
        return {"subscriptions": client.subscriptions()}

    def unsubscribe(self, topic: str) -> dict:
        client = self.client
        if not client:
            raise AppError("客户端尚未启动")
        client.unsubscribe(topic)
        self.settings.topics = [item for item in self.settings.topics if item["topic"] != topic]
        self.hub.publish("subscriptions", {"subscriptions": client.subscriptions()})
        return {"subscriptions": client.subscriptions()}

    def start_simulator(self, mode: str, speed: float | None = None, interval_ms: int | None = None) -> dict:
        if not self.settings.demo and not self.settings.allow_simulator:
            raise AppError("当前连接真实 Broker，模拟发布器默认关闭；如需启用请加 --allow-simulator 启动")
        mode = (mode or "off").strip().lower()
        if mode not in ("synthetic", "replay", "off"):
            raise AppError("模拟数据模式只能是 synthetic、replay 或 off")
        if self.simulator:
            self.simulator.stop()
            self.simulator = None
        if mode == "off":
            status = self.simulator_status()
            self.hub.publish("simulator", status)
            return status
        if not self.client:
            raise AppError("MQTT 客户端尚未启动")
        speed = float(speed) if speed is not None else self.settings.sim_speed
        interval = int(interval_ms) if interval_ms is not None else self.settings.sim_interval_ms
        if speed < 10:
            raise AppError("回放倍速不能小于 10")
        if not 200 <= interval <= 60000:
            raise AppError("发布间隔需在 200~60000 毫秒之间")
        simulator = SensorSimulator(
            client=self.client,
            topic_prefix=self._topic_prefix(),
            mode=mode,
            speed=speed,
            interval_ms=interval,
            data_dir=Path(self.settings.data_dir) if self.settings.data_dir else DEFAULT_DATA_DIR,
            on_state=lambda status: self.hub.publish("simulator", status),
        )
        self.simulator = simulator
        simulator.start()
        status = simulator.status()
        self.hub.publish("simulator", status)
        return status

    def clear(self) -> None:
        self.store.clear()
        self.hub.publish("clear", {"at": int(time.time() * 1000)})
        self.hub.publish("stats", self.stats_payload())

    # ---------- 内部工具 ----------

    def _topic_prefix(self) -> str:
        for item in self.settings.topics:
            topic = item.get("topic", "")
            parts: list[str] = []
            for segment in topic.split("/"):
                if segment in ("+", "#"):
                    break
                parts.append(segment)
            prefix = "/".join(parts).strip("/")
            if prefix:
                return prefix
        return "iot/environment"

    def _normalize_topics(self, topics: list) -> list[dict]:
        result: list[dict] = []
        for item in topics:
            if isinstance(item, str):
                topic, qos = item, 1
            elif isinstance(item, dict):
                topic = str(item.get("topic", ""))
                qos = item.get("qos", 1)
            else:
                continue
            topic = validate_topic_filter(topic)
            result = _upsert_topic(result, topic, _normalize_qos(qos))
        return result


def validate_topic_filter(topic: str) -> str:
    topic = (topic or "").strip()
    if not topic:
        raise AppError("主题不能为空")
    if len(topic.encode("utf-8")) > 65535:
        raise AppError("主题过长")
    if "\x00" in topic:
        raise AppError("主题不能包含空字符")
    levels = topic.split("/")
    for index, level in enumerate(levels):
        if "#" in level and (level != "#" or index != len(levels) - 1):
            raise AppError("通配符 # 只能单独位于主题最后一级")
        if "+" in level and level != "+":
            raise AppError("通配符 + 必须独占一级")
    return topic


def _normalize_qos(qos) -> int:
    try:
        value = int(qos)
    except (TypeError, ValueError):
        raise AppError("QoS 必须是 0、1 或 2") from None
    if value not in (0, 1, 2):
        raise AppError("QoS 必须是 0、1 或 2")
    return value


def _upsert_topic(topics: list[dict], topic: str, qos: int) -> list[dict]:
    result = [dict(item) for item in topics]
    for item in result:
        if item.get("topic") == topic:
            item["qos"] = qos
            return result
    result.append({"topic": topic, "qos": qos})
    return result
