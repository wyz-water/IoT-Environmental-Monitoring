import json
from datetime import datetime
import math
from .data_reader import METRICS

PREFIX = "iot/environment/"
QOS = 1

def encode(record):
    topic = PREFIX + record["metric"]
    payload = json.dumps(record, allow_nan=False)
    decode(topic, payload)
    return topic, payload

def decode(topic, payload):
    r = json.loads(payload)
    if not isinstance(r, dict) or set(r) != {"metric","observed_at","value","quality_flag"}:
        raise ValueError("Invalid fields")
    if r["metric"] not in METRICS or topic != PREFIX + r["metric"]:
        raise ValueError("Topic mismatch")
    dt = datetime.strptime(r["observed_at"], "%Y-%m-%dT%H:%M:%S")
    if dt.isoformat() != r["observed_at"]:
        raise ValueError("Invalid timestamp")
    v = r["value"]
    if v is None:
        if r["quality_flag"] != "missing":
            raise ValueError("Invalid missing flag")
    elif type(v) not in (int,float) or not math.isfinite(v) or r["quality_flag"] != "valid":
        raise ValueError("Invalid value")
    return r
