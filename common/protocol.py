"""Provisional application message contract (MQTT 3.1.1)."""
import json
import math
from datetime import datetime

TOPICS = {
    "temperature": "iot/environment/temperature",
    "humidity": "iot/environment/humidity",
    "pressure": "iot/environment/pressure",
}
UNITS = {"temperature": "°C", "humidity": "% RH", "pressure": "hPa"}
SUBSCRIBE_ALL = "iot/environment/#"
QOS = 1

def encode_message(timestamp: str, value: float) -> str:
    """Encode one historical observation in the course-specified mapping."""
    if datetime.strptime(timestamp, "%Y-%m-%dT%H:%M:%S").strftime("%Y-%m-%dT%H:%M:%S") != timestamp:
        raise ValueError("Invalid timestamp format")
    value = float(value)
    if not math.isfinite(value):
        raise ValueError("Non-finite observation")
    return json.dumps({timestamp: str(value)}, ensure_ascii=False)

def decode_message(payload: str | bytes) -> list[tuple[str, float]]:
    data = json.loads(payload)
    if not isinstance(data, dict) or not data:
        raise ValueError("Expected a non-empty timestamp/value mapping")
    records = []
    for timestamp, value in data.items():
        if isinstance(value, bool):
            raise ValueError("Boolean observation")
        encode_message(timestamp, value)
        records.append((timestamp, float(value)))
    return records
