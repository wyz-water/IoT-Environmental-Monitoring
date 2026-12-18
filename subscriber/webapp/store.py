"""订阅端内存数据仓：环形历史序列 + 最近消息日志 + 轻量统计。

成员D 负责正式的数据库与离线分析；这里只保留可视化所需的最近窗口，
并提供 CSV 导出，避免与成员D 的存储模块重复。
"""

from __future__ import annotations

import csv
import io
import threading
import time
from collections import deque

from .protocol import METRIC_ORDER, METRICS, Sample


class DataStore:
    def __init__(self, max_points: int = 2000, max_log: int = 300) -> None:
        self._lock = threading.RLock()
        self._series: dict[str, deque[dict]] = {
            metric: deque(maxlen=max_points) for metric in METRIC_ORDER
        }
        self._latest: dict[str, dict] = {}
        self._log: deque[dict] = deque(maxlen=max_log)
        self._started = time.time()
        self._rate_window: deque[float] = deque()
        self._counters = {
            "messages": 0,
            "samples": 0,
            "missing": 0,
            "errors": 0,
            "bytes": 0,
            "dropped": 0,
        }
        self._last_message_ts: float | None = None

    # ---------- 写入 ----------

    def add_sample(self, sample: Sample) -> None:
        if sample.missing or sample.value is None:
            raise ValueError("missing 采样点不能写入历史序列")
        point = {
            "t": int(sample.ts * 1000),
            "v": round(sample.value, 3),
            "ts": sample.ts_text,
            "topic": sample.topic,
            "qos": sample.qos,
            "retain": sample.retain,
            "warn": "；".join(sample.warnings) if sample.warnings else "",
        }
        with self._lock:
            series = self._series[sample.metric]
            if series and series[-1]["t"] == point["t"]:
                series[-1] = point  # 同一时间戳的重发/保留消息，覆盖而非重复
            else:
                series.append(point)
            self._latest[sample.metric] = {
                **point,
                "unit": sample.unit,
            }
            self._counters["samples"] += 1

    def add_message(
        self,
        *,
        topic: str,
        payload_size: int,
        samples: list[Sample],
        error: str = "",
        qos: int = 0,
        retain: bool = False,
        note: str = "",
    ) -> dict:
        now = time.time()
        with self._lock:
            self._counters["messages"] += 1
            self._counters["bytes"] += payload_size
            self._rate_window.append(now)
            self._prune_rate(now)
            self._last_message_ts = now
            if error:
                self._counters["errors"] += 1
            missing_samples = [sample for sample in samples if sample.missing or sample.value is None]
            for sample in missing_samples:
                self._latest[sample.metric] = {
                    "t": int(sample.ts * 1000),
                    "v": None,
                    "ts": sample.ts_text,
                    "topic": sample.topic,
                    "qos": sample.qos,
                    "retain": sample.retain,
                    "warn": "；".join(sample.warnings) if sample.warnings else "",
                    "unit": sample.unit,
                    "missing": True,
                }
            if missing_samples:
                self._counters["missing"] += len(missing_samples)
            sample = samples[-1] if samples else None
            entry = {
                "t": int(now * 1000),
                "time": time.strftime("%H:%M:%S", time.localtime(now)),
                "topic": topic,
                "qos": qos,
                "retain": retain,
                "bytes": payload_size,
                "ok": not error,
                "error": error,
                "note": note,
                "metric": sample.metric if sample else None,
                "value": (
                    round(sample.value, 2)
                    if sample and sample.value is not None
                    else None
                ),
                "unit": sample.unit if sample else "",
                "count": len(samples),
                "missing": bool(missing_samples),
            }
            self._log.appendleft(entry)
            return entry

    def _prune_rate(self, now: float) -> None:
        while self._rate_window and now - self._rate_window[0] > 60:
            self._rate_window.popleft()

    # ---------- 读取 ----------

    def snapshot(self, limit_per_metric: int = 600) -> dict:
        with self._lock:
            series = {
                metric: _decimate(list(points), limit_per_metric)
                for metric, points in self._series.items()
            }
            return {
                "series": series,
                "latest": dict(self._latest),
                "log": list(self._log)[:80],
                "stats": self.stats(),
            }

    def stats(self) -> dict:
        now = time.time()
        with self._lock:
            self._prune_rate(now)
            per_metric: dict[str, dict] = {}
            for metric in METRIC_ORDER:
                values = [p["v"] for p in self._series[metric]]
                if not values:
                    per_metric[metric] = {"count": 0}
                    continue
                per_metric[metric] = {
                    "count": len(values),
                    "min": round(min(values), 2),
                    "max": round(max(values), 2),
                    "avg": round(sum(values) / len(values), 2),
                    "last": values[-1],
                }
            return {
                **self._counters,
                "rate": round(len(self._rate_window) / 60.0, 2),
                "uptime": int(now - self._started),
                "per_metric": per_metric,
                "last_message": int(self._last_message_ts * 1000) if self._last_message_ts else None,
            }

    def csv_text(self) -> str:
        buffer = io.StringIO()
        writer = csv.writer(buffer)
        writer.writerow(["时间", "指标", "数值", "单位", "主题", "QoS", "Retain", "警告"])
        with self._lock:
            rows = [
                (point, metric)
                for metric in METRIC_ORDER
                for point in self._series[metric]
            ]
            rows.sort(key=lambda item: item[0]["t"])
        for point, metric in rows:
            writer.writerow(
                [
                    point["ts"],
                    METRICS[metric]["label"],
                    point["v"],
                    METRICS[metric]["unit"],
                    point.get("topic", ""),
                    point.get("qos", ""),
                    "1" if point.get("retain") else "0",
                    point.get("warn", ""),
                ]
            )
        return "\ufeff" + buffer.getvalue()

    def clear(self) -> None:
        with self._lock:
            for series in self._series.values():
                series.clear()
            self._latest.clear()
            self._log.clear()
            self._rate_window.clear()
            self._last_message_ts = None
            for key in self._counters:
                self._counters[key] = 0
            self._started = time.time()


def _decimate(points: list[dict], limit: int) -> list[dict]:
    """等间隔抽稀，保留首尾点，保证长时间窗口也能画出整体趋势。"""
    if limit <= 0 or len(points) <= limit:
        return points
    if limit == 1:
        return [points[-1]]
    step = (len(points) - 1) / (limit - 1)
    picked: list[dict] = []
    last_index = -1
    for i in range(limit):
        index = round(i * step)
        if index != last_index:
            picked.append(points[index])
            last_index = index
    return picked
