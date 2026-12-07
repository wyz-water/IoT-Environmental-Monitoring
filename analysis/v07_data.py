"""Read-only analysis of an observations database (no interpolation or writes)."""
from contextlib import closing
from pathlib import Path
import sqlite3

import numpy as np
import pandas as pd

METRICS = ("temperature", "humidity", "pressure")
UNITS = {"temperature": "°C", "humidity": "% RH", "pressure": "hPa"}
NAMES = {"temperature": "温度", "humidity": "湿度", "pressure": "气压"}


def midnight(text):
    """Parse a calendar day without inventing a time zone."""
    t = pd.to_datetime(str(text), format="%Y-%m-%d", errors="raise")
    if t.tzinfo is not None or t != t.normalize():
        raise ValueError("日期必须为 YYYY-MM-DD")
    return t


def snapshot(db):
    path = Path(db).resolve()
    if not path.is_file():
        raise FileNotFoundError(f"数据库不存在：{path}")
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=10)) as conn:
        frame = pd.read_sql_query(
            "SELECT observed_at, metric, value, quality_flag "
            "FROM observations ORDER BY observed_at, metric", conn
        )
    frame["observed_at"] = pd.to_datetime(frame["observed_at"], errors="raise")
    frame["value"] = pd.to_numeric(frame["value"], errors="raise")
    if frame["observed_at"].dt.tz is not None:
        raise ValueError("原始观测时间应为无时区时间戳")
    if frame.duplicated(["metric", "observed_at"]).any():
        raise ValueError("存在重复参数—时间记录")
    if not frame["metric"].isin(METRICS).all():
        raise ValueError("存在未知参数")
    flags = frame["quality_flag"]
    values = frame["value"]
    if not flags.isin(["valid", "missing"]).all():
        raise ValueError("存在未知数据质量标记")
    if ((flags == "valid") != values.notna()).any():
        raise ValueError("观测值与质量标记不一致")
    if not np.isfinite(values.dropna().to_numpy(dtype=float)).all():
        raise ValueError("存在非有限观测值")
    return frame


def filter_rows(frame, start="", end="", metric="all"):
    """Inclusive calendar-day endpoints, internally half-open."""
    lo = midnight(start) if start else None
    hi = midnight(end) + pd.Timedelta(days=1) if end else None
    if lo is not None and hi is not None and lo >= hi:
        raise ValueError("开始日期不能晚于结束日期")
    if metric != "all" and metric not in METRICS:
        raise ValueError("未知参数")
    mask = pd.Series(True, index=frame.index)
    if lo is not None:
        mask &= frame["observed_at"] >= lo
    if hi is not None:
        mask &= frame["observed_at"] < hi
    if metric != "all":
        mask &= frame["metric"] == metric
    return frame.loc[mask].copy()


def wide(frame):
    if frame.empty:
        return pd.DataFrame(columns=list(METRICS), index=pd.DatetimeIndex([], name="observed_at"), dtype=float)
    w = frame.pivot(index="observed_at", columns="metric", values="value")
    return w.reindex(columns=METRICS).sort_index()


def hourly(frame):
    return wide(frame).resample("1h").mean()


def summarize(frame):
    rows = []
    for m in METRICS:
        v = frame.loc[frame["metric"] == m, "value"]
        if v.empty:
            continue
        rows.append({
            "metric": m, "records": len(v), "missing": int(v.isna().sum()),
            "valid": int(v.count()), "mean": v.mean(), "std": v.std(),
            "min": v.min(), "max": v.max(), "median": v.median(),
        })
    return pd.DataFrame(rows, columns=["metric", "records", "missing", "valid",
                                       "mean", "std", "min", "max", "median"])


def history_bundle(frame, start="", end="", metric="all"):
    rows = filter_rows(frame, start, end, metric)
    return {"rows": rows, "stats": summarize(rows), "hourly": hourly(rows),
            "total": len(frame)}


def correlation_bundle(frame, start="", end=""):
    """Complete-case Pearson on the three raw observations at identical times."""
    rows = filter_rows(frame, start, end)
    aligned = wide(rows).dropna(how="any")
    corr = aligned.corr(method="pearson", min_periods=2).reindex(index=METRICS, columns=METRICS)
    return {"aligned": aligned, "corr": corr, "n": len(aligned)}
