"""把 MQTT 报文解析成统一的采样点。

优先支持组内 v0.2 协议（``docs/interface_v02.md``）::

    {"metric": "temperature", "observed_at": "2026-12-07T19:00:00",
     "value": 21.5, "quality_flag": "valid"}

同时兼容课程样例数据的两种常见形态：

1. 时间戳映射（样例数据集与发布端最常用的格式）::

       {"2014-02-13T06:20:00": "3.0"}
       {"2014-02-13T06:20:00": {"temperature": 3.0, "humidity": 93}}

2. 单条信封（早期联调格式）::

       {"timestamp": "2014-02-13 06:20:00", "value": 3.0, "unit": "℃"}

另外兼容纯数值、数组批量、``values`` 子对象等情况。指标（temperature /
humidity / pressure）优先从报文里取，取不到时从主题最后一段推断。
``quality_flag="missing"`` 会生成 ``Sample(missing=True)``，供界面显示缺失，
而不是当作解析失败。
"""

from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass, field
from datetime import datetime

MAX_SAMPLES_PER_MESSAGE = 2000

METRICS: dict[str, dict] = {
    "temperature": {
        "label": "温度",
        "unit": "℃",
        "color": "#e8590c",
        "aliases": ("temperature", "temp", "t", "温度", "气温"),
        "range": (-60.0, 80.0),
    },
    "humidity": {
        "label": "湿度",
        "unit": "%RH",
        "color": "#1c7ed6",
        "aliases": ("humidity", "hum", "rh", "h", "湿度", "相对湿度"),
        "range": (0.0, 100.0),
    },
    "pressure": {
        "label": "气压",
        "unit": "hPa",
        "color": "#0ca678",
        "aliases": ("pressure", "press", "barometer", "baro", "p", "气压", "压强"),
        "range": (300.0, 1100.0),
    },
}

METRIC_ORDER = ("temperature", "humidity", "pressure")

TIMESTAMP_FIELDS = (
    "observed_at",
    "timestamp",
    "time",
    "ts",
    "datetime",
    "datetime_utc",
    "date_time",
    "记录时间",
    "时间",
)
VALUE_FIELDS = ("value", "val", "reading", "数值", "值")
METRIC_FIELDS = ("metric", "data_type", "type", "kind", "指标")
QUALITY_FIELDS = ("quality_flag", "quality", "quality_status", "数据质量")

_TS_RE = re.compile(r"^\d{4}[-/]\d{1,2}[-/]\d{1,2}([T ]\d{1,2}:\d{2}(:\d{2})?(\.\d+)?(Z|[+-]\d{2}:?\d{2})?)?$")
_NUMBER_RE = re.compile(r"[-+]?\d+(?:\.\d+)?")
_UNIT_HINTS = (
    ("temperature", ("℃", "°c", "摄氏度")),
    ("humidity", ("%rh", "%", "相对湿度", "rh")),
    ("pressure", ("hpa", "百帕", "mbar", "kpa")),
)


class ParseError(ValueError):
    """报文无法解析，或解析后没有任何有效采样点。"""


@dataclass
class Sample:
    metric: str
    value: float | None
    ts: float
    ts_text: str
    topic: str
    unit: str
    qos: int = 0
    retain: bool = False
    received: float = 0.0
    warnings: list[str] = field(default_factory=list)
    missing: bool = False

    def to_point(self) -> dict:
        point = {
            "metric": self.metric,
            "v": round(self.value, 3) if self.value is not None else None,
            "t": int(self.ts * 1000),
            "ts": self.ts_text,
            "topic": self.topic,
        }
        if self.warnings:
            point["warn"] = "；".join(self.warnings)
        return point


def metric_meta(metric: str) -> dict:
    meta = METRICS[metric]
    return {
        "key": metric,
        "label": meta["label"],
        "unit": meta["unit"],
        "color": meta["color"],
    }


def normalize_metric(raw: object) -> str | None:
    if raw is None:
        return None
    text = str(raw).strip().lower().replace("-", "_")
    if not text:
        return None
    for metric, meta in METRICS.items():
        if text == metric or text in meta["aliases"]:
            return metric
    # 允许 "temperature_c" / "湿度值" 这类带后缀的字段名
    for metric, meta in METRICS.items():
        for alias in meta["aliases"]:
            if text.startswith(alias) and len(text) <= len(alias) + 6:
                return metric
    return None


def infer_metric(topic: str, explicit: object = None) -> str | None:
    metric = normalize_metric(explicit)
    if metric:
        return metric
    for segment in reversed(topic.split("/")):
        metric = normalize_metric(segment)
        if metric:
            return metric
        for token in re.split(r"[^0-9a-zA-Z\u4e00-\u9fff]+", segment):
            metric = normalize_metric(token.rstrip("0123456789"))
            if metric:
                return metric
    return None


def normalize_unit(raw: object, metric: str) -> str:
    if raw is None:
        return METRICS[metric]["unit"]
    text = str(raw).strip()
    lowered = text.lower().replace(" ", "")
    if not lowered:
        return METRICS[metric]["unit"]
    for hint_metric, hints in _UNIT_HINTS:
        if hint_metric != metric:
            continue
        if any(lowered == hint or lowered.endswith(hint) for hint in hints):
            return METRICS[metric]["unit"]
    return text


def to_float(raw: object) -> float | None:
    """把值转换为有限浮点数；空串/无效内容返回 None。"""
    if isinstance(raw, bool):
        return None
    if isinstance(raw, (int, float)):
        value = float(raw)
        return value if math.isfinite(value) else None
    if not isinstance(raw, str):
        return None
    text = raw.strip()
    if not text or len(text) > 64:
        return None
    try:
        value = float(text)
    except ValueError:
        match = _NUMBER_RE.search(text)
        if not match:
            return None
        value = float(match.group(0))
    return value if math.isfinite(value) else None


def parse_timestamp(raw: object, fallback: float) -> tuple[float, str] | None:
    """解析时间戳，返回 (epoch 秒, 本地时间文本)；无法识别返回 None。"""
    if isinstance(raw, bool):
        return None
    if isinstance(raw, (int, float)):
        epoch = float(raw)
        if epoch > 1e11:  # 毫秒
            epoch /= 1000.0
        if epoch < 1e8 or epoch > 4e9:
            return None
        return epoch, datetime.fromtimestamp(epoch).strftime("%Y-%m-%d %H:%M:%S")
    if not isinstance(raw, str):
        return None
    text = raw.strip()
    if not text:
        return None
    if len(text) >= 9 and text.isdigit():
        epoch = float(text)
        if epoch > 1e11:
            epoch /= 1000.0
        if 1e8 < epoch < 4e9:
            return epoch, datetime.fromtimestamp(epoch).strftime("%Y-%m-%d %H:%M:%S")
        return None
    if not _TS_RE.match(text):
        return None
    candidate = text.replace("/", "-")
    if candidate.endswith("Z"):
        candidate = candidate[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(candidate)
    except ValueError:
        return None
    if parsed.tzinfo is not None:
        parsed = parsed.astimezone().replace(tzinfo=None)
    return parsed.timestamp(), parsed.strftime("%Y-%m-%d %H:%M:%S")


def _first_field(obj: dict, names: tuple[str, ...]):
    lowered = {str(k).strip().lower(): k for k in obj}
    for name in names:
        key = lowered.get(name)
        if key is not None:
            return obj[key]
    return None


def _field_key(obj: dict, names: tuple[str, ...]) -> str | None:
    lowered = {str(k).strip().lower(): k for k in obj}
    for name in names:
        key = lowered.get(name)
        if key is not None:
            return key
    return None


def _timestamp_map(obj: dict) -> bool:
    if not obj:
        return False
    for key in obj:
        if not isinstance(key, str):
            return False
        if parse_timestamp(key, 0.0) is None:
            return False
    return True


def _sample(
    metric: str,
    value: float,
    ts: float,
    ts_text: str,
    topic: str,
    unit: object,
    qos: int,
    retain: bool,
    warnings: list[str],
) -> Sample | None:
    if not math.isfinite(value):
        return None
    warnings = list(warnings)
    if metric == "pressure" and 0 < abs(value) < 10:
        # 组内桌面端统一以 hPa 显示；部分历史数据把气压存成 kPa。
        value *= 1000.0
        warnings.append("气压疑似 kPa，已换算为 hPa")
    final_unit = normalize_unit(unit, metric)
    low, high = METRICS[metric]["range"]
    if value < low or value > high:
        warnings = [*warnings, f"超量程（{value:g} 不在 {low:g}~{high:g}）"]
    if ts <= 0:
        ts = datetime.now().timestamp()
        ts_text = datetime.fromtimestamp(ts).strftime("%Y-%m-%d %H:%M:%S")
    return Sample(metric, value, ts, ts_text, topic, final_unit, qos, retain, datetime.now().timestamp(), warnings)


def _missing_sample(
    metric: str,
    ts: float,
    ts_text: str,
    topic: str,
    unit: object,
    qos: int,
    retain: bool,
    warnings: list[str],
) -> Sample:
    final_unit = normalize_unit(unit, metric)
    return Sample(
        metric,
        None,
        ts,
        ts_text,
        topic,
        final_unit,
        qos,
        retain,
        datetime.now().timestamp(),
        list(warnings),
        missing=True,
    )


def parse_message(
    topic: str,
    payload: bytes | str,
    qos: int = 0,
    retain: bool = False,
    now: float | None = None,
) -> list[Sample]:
    """解析一条 MQTT PUBLISH 报文，返回采样点列表。"""
    now = now or datetime.now().timestamp()
    if isinstance(payload, bytes):
        text = payload.decode("utf-8", "replace").lstrip("\ufeff").strip()
    else:
        text = str(payload).lstrip("\ufeff").strip()
    if not text:
        raise ParseError("空报文")
    if len(text) > 512 * 1024:
        raise ParseError("报文超过 512KB 限制")

    try:
        obj = json.loads(text)
    except json.JSONDecodeError:
        value = to_float(text)
        if value is None:
            raise ParseError("既不是 JSON，也不是数值") from None
        metric = infer_metric(topic)
        if not metric:
            raise ParseError("纯数值报文无法从主题识别指标")
        sample = _sample(metric, value, now, datetime.fromtimestamp(now).strftime("%Y-%m-%d %H:%M:%S"),
                         topic, None, qos, retain, ["纯数值报文，使用接收时间"])
        return [sample] if sample else []

    samples = _walk(obj, topic, qos, retain, now, [])
    if not samples:
        raise ParseError("报文里没有可用的指标值")
    if len(samples) > MAX_SAMPLES_PER_MESSAGE:
        samples = samples[-MAX_SAMPLES_PER_MESSAGE:]
        samples[-1].warnings.append("单条报文采样点过多，仅保留最近 2000 条")
    return samples


def _walk(obj: object, topic: str, qos: int, retain: bool, now: float, path: list[str]) -> list[Sample]:
    if isinstance(obj, list):
        out: list[Sample] = []
        for item in obj:
            out.extend(_walk(item, topic, qos, retain, now, path))
        return out
    if isinstance(obj, (int, float)) and not isinstance(obj, bool):
        metric = path[-1] if path and path[-1] in METRICS else infer_metric(topic)
        if not metric:
            return []
        sample = _sample(metric, float(obj), now, _fmt(now), topic, None, qos, retain, ["数组数值，使用接收时间"])
        return [sample] if sample else []
    if not isinstance(obj, dict) or not obj:
        return []

    if _timestamp_map(obj):
        return _from_timestamp_map(obj, topic, qos, retain, now)

    ts_raw = _first_field(obj, TIMESTAMP_FIELDS)
    if ts_raw is not None:
        parsed_ts = parse_timestamp(ts_raw, now)
        if parsed_ts is None:
            raise ParseError(f"时间戳格式无法识别：{str(ts_raw)[:40]}")
        ts, ts_text = parsed_ts
    else:
        ts, ts_text = now, _fmt(now)

    unit = _first_field(obj, ("unit", "单位"))
    explicit_metric = _first_field(obj, METRIC_FIELDS)
    if explicit_metric is not None:
        declared = normalize_metric(explicit_metric)
        topic_metric = normalize_metric(topic.rsplit("/", 1)[-1])
        if declared and topic_metric and declared != topic_metric:
            raise ParseError(f"主题与报文指标不一致：{topic_metric} != {declared}")
    quality_key = _field_key(obj, QUALITY_FIELDS)
    quality = str(obj[quality_key]).strip().lower() if quality_key is not None else ""
    missing_flag = quality == "missing"
    warnings: list[str] = [] if ts_raw is not None else ["报文无时间戳，使用接收时间"]
    samples: list[Sample] = []

    values_obj = _first_field(obj, ("values", "measurements", "data"))
    if isinstance(values_obj, dict):
        for key, raw in values_obj.items():
            metric = normalize_metric(key)
            value = to_float(raw)
            if metric and value is not None:
                sample = _sample(metric, value, ts, ts_text, topic, unit, qos, retain, warnings)
                if sample:
                    samples.append(sample)
            elif metric and missing_flag:
                samples.append(_missing_sample(metric, ts, ts_text, topic, unit, qos, retain, warnings))
        if samples:
            return samples
    if isinstance(values_obj, list):
        for raw in values_obj:
            metric = normalize_metric(explicit_metric) or infer_metric(topic)
            value = to_float(raw)
            if metric and value is not None:
                sample = _sample(metric, value, ts, ts_text, topic, unit, qos, retain, warnings)
                if sample:
                    samples.append(sample)
            elif metric and missing_flag:
                samples.append(_missing_sample(metric, ts, ts_text, topic, unit, qos, retain, warnings))
        if samples:
            return samples

    value_key = _field_key(obj, VALUE_FIELDS)
    if value_key is not None:
        metric = infer_metric(topic, explicit_metric)
        value = to_float(obj[value_key])
        if metric and value is not None:
            sample = _sample(metric, value, ts, ts_text, topic, unit, qos, retain, warnings)
            if sample:
                samples.append(sample)
        elif metric and missing_flag:
            samples.append(_missing_sample(metric, ts, ts_text, topic, unit, qos, retain, warnings))
        elif metric and obj[value_key] is None:
            raise ParseError("指标值为空，但 quality_flag 不是 missing")
        if samples:
            return samples

    # 直接以指标名为字段：{"timestamp": ..., "temperature": 21.5, "humidity": 60}
    for key, raw in obj.items():
        metric = normalize_metric(key)
        value = to_float(raw)
        if metric and value is not None:
            sample = _sample(metric, value, ts, ts_text, topic, unit, qos, retain, warnings)
            if sample:
                samples.append(sample)
        elif metric and missing_flag and raw is None:
            samples.append(_missing_sample(metric, ts, ts_text, topic, unit, qos, retain, warnings))
    if samples:
        return samples

    # 兜底：取唯一的数值字段，指标从主题推断（排除时间戳、指标名、质量标记等元数据）
    meta_keys = {key.lower() for key in (*TIMESTAMP_FIELDS, *METRIC_FIELDS, *QUALITY_FIELDS)}
    numeric = [
        (key, to_float(value))
        for key, value in obj.items()
        if str(key).strip().lower() not in meta_keys and to_float(value) is not None
    ]
    metric = infer_metric(topic, explicit_metric)
    if metric and len(numeric) == 1:
        sample = _sample(metric, numeric[0][1], ts, ts_text, topic, unit, qos, retain, warnings)
        if sample:
            return [sample]
    if metric and missing_flag:
        return [_missing_sample(metric, ts, ts_text, topic, unit, qos, retain, warnings)]
    raise ParseError("无法识别指标（主题需包含 temperature/humidity/pressure）")


def _from_timestamp_map(obj: dict, topic: str, qos: int, retain: bool, now: float) -> list[Sample]:
    samples: list[Sample] = []
    for raw_ts, raw_value in obj.items():
        parsed = parse_timestamp(raw_ts, now)
        if parsed is None:
            continue
        ts, ts_text = parsed
        if isinstance(raw_value, dict):
            for key, raw in raw_value.items():
                metric = normalize_metric(key)
                value = to_float(raw)
                if metric and value is not None:
                    sample = _sample(metric, value, ts, ts_text, topic, raw_value.get("unit"), qos, retain, [])
                    if sample:
                        samples.append(sample)
            continue
        if raw_value == "" or raw_value is None:
            continue
        metric = infer_metric(topic)
        value = to_float(raw_value)
        if not metric or value is None:
            continue
        warnings = ["空值已跳过"] if raw_value == "" else []
        sample = _sample(metric, value, ts, ts_text, topic, None, qos, retain, warnings)
        if sample:
            samples.append(sample)
    return samples


def _fmt(epoch: float) -> str:
    return datetime.fromtimestamp(epoch).strftime("%Y-%m-%d %H:%M:%S")
