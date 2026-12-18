"""测试用数据发布器：合成实时数据，或回放课程压缩包里的历史数据。

它替代成员B 的发布端做联调；答辩现场应优先演示成员B 的真实发布端，
只有在 Broker/发布端不可用时才启用本模拟器，并在界面标注“模拟数据”。
"""

from __future__ import annotations

import json
import math
import random
import threading
import time
from datetime import datetime
from pathlib import Path

from .paths import DEFAULT_DATA_DIR
from .protocol import METRICS

TOPIC_UNITS = {metric: meta["unit"] for metric, meta in METRICS.items()}
METRIC_ORDER = ("temperature", "humidity", "pressure")


class SensorSimulator:
    def __init__(
        self,
        client,
        topic_prefix: str = "iot/environment",
        mode: str = "synthetic",
        speed: float = 900.0,
        interval_ms: int = 2000,
        data_dir: Path | None = None,
        payload_style: str = "v02",
        retain: bool = False,
        on_state=None,
    ) -> None:
        self.client = client
        self.topic_prefix = topic_prefix.rstrip("/")
        self.mode = mode
        self.speed = max(10.0, float(speed))
        self.interval = max(0.2, interval_ms / 1000.0)
        self.data_dir = data_dir or DEFAULT_DATA_DIR
        self.payload_style = payload_style
        self.retain = retain
        self.on_state = on_state
        self.sent = 0
        self.error = ""
        self.started_at: float | None = None
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self.started_at = time.time()
        self._thread = threading.Thread(target=self._run, name="sensor-simulator", daemon=True)
        self._thread.start()
        self._notify()

    def stop(self, timeout: float = 2.0) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout)
        self._notify()

    @property
    def running(self) -> bool:
        return bool(self._thread and self._thread.is_alive())

    def status(self) -> dict:
        return {
            "running": self.running,
            "mode": self.mode,
            "speed": self.speed,
            "interval_ms": int(self.interval * 1000),
            "sent": self.sent,
            "error": self.error,
            "topic_prefix": self.topic_prefix,
            "payload_style": self.payload_style,
            "data_dir": str(self.data_dir),
            "started_at": int(self.started_at * 1000) if self.started_at else None,
        }

    def _notify(self) -> None:
        if self.on_state:
            try:
                self.on_state(self.status())
            except Exception:  # noqa: BLE001
                pass

    def _run(self) -> None:
        try:
            if self.mode == "replay":
                self._replay_loop()
            else:
                self._synthetic_loop()
        except Exception as exc:  # noqa: BLE001
            self.error = str(exc)
        finally:
            self._notify()

    # ---------- 合成数据 ----------

    def _synthetic_loop(self) -> None:
        values = {"temperature": 22.0, "humidity": 62.0, "pressure": 1012.0}
        while not self._stop.is_set():
            self._wait_connected()
            if self._stop.is_set():
                break
            now = time.time()
            moment = datetime.fromtimestamp(now)
            hour = moment.hour + moment.minute / 60.0
            targets = {
                "temperature": 23.0 + 5.0 * math.sin((hour - 9.0) / 24.0 * 2 * math.pi),
                "humidity": 62.0 - 14.0 * math.sin((hour - 9.0) / 24.0 * 2 * math.pi),
                "pressure": 1012.0 + 2.5 * math.sin((moment.timetuple().tm_yday - 40) / 365.0 * 2 * math.pi),
            }
            values["temperature"] += (targets["temperature"] - values["temperature"]) * 0.08 + random.gauss(0, 0.06)
            values["humidity"] += (targets["humidity"] - values["humidity"]) * 0.08 + random.gauss(0, 0.35)
            values["pressure"] += (targets["pressure"] - values["pressure"]) * 0.05 + random.gauss(0, 0.08)
            values["temperature"] = min(45.0, max(-10.0, values["temperature"]))
            values["humidity"] = min(100.0, max(5.0, values["humidity"]))
            values["pressure"] = min(1080.0, max(950.0, values["pressure"]))
            self._publish_point(now, values)
            self._stop.wait(self.interval)

    # ---------- 历史回放 ----------

    def _replay_loop(self) -> None:
        points = self._load_replay_points()
        if not points:
            raise RuntimeError("没有可回放的历史数据")
        while not self._stop.is_set():
            self._wait_connected()
            start_ts = points[0][0]
            start_real = time.time()
            start_display = start_real
            for ts, values in points:
                if self._stop.is_set():
                    return
                target = start_real + (ts - start_ts) / self.speed
                delay = target - time.time()
                if delay > 0:
                    if self._stop.wait(min(delay, 0.5)):
                        return
                    while time.time() < target and not self._stop.is_set():
                        self._stop.wait(min(0.2, max(0.01, target - time.time())))
                display = start_display + (ts - start_ts)
                self._publish_point(display, values)

    def _load_replay_points(self) -> list[tuple[float, dict[str, float]]]:
        merged: dict[str, dict[str, float]] = {}
        for metric in METRIC_ORDER:
            path = self.data_dir / f"{metric}.txt"
            if not path.exists():
                continue
            for line in path.read_text(encoding="utf-8").splitlines():
                line = line.strip()
                if not line:
                    continue
                try:
                    obj = json.loads(line)
                except json.JSONDecodeError:
                    continue
                for ts, raw in obj.items():
                    value = _to_float(raw)
                    if value is None:
                        continue
                    merged.setdefault(ts, {})[metric] = value
        points: list[tuple[float, dict[str, float]]] = []
        for ts, values in merged.items():
            try:
                epoch = datetime.fromisoformat(ts.replace("/", "-")).timestamp()
            except ValueError:
                continue
            points.append((epoch, values))
        points.sort(key=lambda item: item[0])
        return points

    # ---------- 发布 ----------

    def _publish_point(self, display_epoch: float, values: dict[str, float]) -> None:
        ts_text = datetime.fromtimestamp(display_epoch).strftime("%Y-%m-%dT%H:%M:%S")
        for metric in METRIC_ORDER:
            value = values.get(metric)
            if value is None:
                continue
            if self.payload_style == "v02":
                payload = json.dumps(
                    {
                        "metric": metric,
                        "observed_at": ts_text,
                        "value": round(value, 2),
                        "quality_flag": "valid",
                    },
                    ensure_ascii=False,
                )
            elif self.payload_style == "envelope":
                payload = json.dumps(
                    {"timestamp": ts_text, "value": round(value, 2), "unit": TOPIC_UNITS[metric]},
                    ensure_ascii=False,
                )
            else:
                payload = json.dumps({ts_text: f"{value:.2f}"}, ensure_ascii=False)
            topic = f"{self.topic_prefix}/{metric}"
            if self.client and self.client.publish(topic, payload, qos=1, retain=self.retain, timeout=1.0):
                self.sent += 1
            else:
                self.error = "发布失败（连接已断开）"

    def _wait_connected(self, timeout: float = 30.0) -> None:
        deadline = time.time() + timeout
        while not self._stop.is_set() and self.client is not None and not self.client.connected:
            if time.time() > deadline:
                return
            self._stop.wait(0.3)


def _to_float(raw) -> float | None:
    if raw is None or raw == "":
        return None
    try:
        return float(str(raw).strip())
    except (TypeError, ValueError):
        return None
