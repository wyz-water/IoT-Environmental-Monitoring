import json
import math
from datetime import datetime
from pathlib import Path

METRICS = ("temperature", "humidity", "pressure")

def read_observations(path, metric):
    if metric not in METRICS:
        raise ValueError("Unknown metric")
    records = {}
    def unique_pairs(pairs):
        result = {}
        for k, v in pairs:
            if k in result:
                raise ValueError(f"Duplicate timestamp: {k}")
            result[k] = v
        return result
    with Path(path).open(encoding="utf-8-sig") as f:
        for line_no, line in enumerate(f, 1):
            if not line.strip():
                continue
            try:
                obj = json.loads(line, object_pairs_hook=unique_pairs)
                if not isinstance(obj, dict) or not obj:
                    raise ValueError("Expected nonempty JSON object")
                for key, raw in obj.items():
                    dt = datetime.strptime(key, "%Y-%m-%dT%H:%M:%S")
                    key = dt.isoformat()
                    if key in records:
                        raise ValueError(f"Duplicate timestamp: {key}")
                    if isinstance(raw, bool):
                        raise ValueError("Boolean is not a measurement")
                    value = None if raw is None or str(raw).strip() == "" else float(raw)
                    if value is not None and not math.isfinite(value):
                        raise ValueError("Nonfinite value")
                    records[key] = {"metric": metric, "observed_at": key,
                                    "value": value, "quality_flag": "missing" if value is None else "valid"}
            except (ValueError, TypeError, AttributeError, OverflowError) as exc:
                raise ValueError(f"{path}:{line_no}: {exc}") from exc
    return [records[k] for k in sorted(records)]

def read_dataset(directory):
    return sorted((r for m in METRICS for r in read_observations(Path(directory)/f"{m}.txt", m)),
                  key=lambda r: (r["observed_at"], r["metric"]))
