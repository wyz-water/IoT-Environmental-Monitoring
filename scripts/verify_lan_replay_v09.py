"""Verify every observation against the source dataset using a read-only database snapshot."""
import argparse
from contextlib import closing
from pathlib import Path
import sqlite3


def expected_map(rows):
    out = {}
    for row in rows:
        key = (row["metric"], row["observed_at"])
        if key in out:
            raise ValueError("Duplicate key in source records")
        out[key] = (row["value"], row["quality_flag"])
    if not out:
        raise ValueError("Source data is empty")
    return out


def inspect(db, expected):
    db = Path(db).resolve()
    if not db.is_file():
        raise FileNotFoundError(db)
    with closing(sqlite3.connect(db.as_uri() + "?mode=ro", uri=True, timeout=10)) as conn:
        conn.execute("BEGIN")
        integrity = conn.execute("PRAGMA integrity_check").fetchall()
        rows = conn.execute("SELECT metric, observed_at, value, quality_flag FROM observations").fetchall()
    actual = {(m, t): (v, q) for m, t, v, q in rows}
    missing = expected.keys() - actual.keys()
    extra = actual.keys() - expected.keys()
    different = {k for k in expected.keys() & actual.keys() if expected[k] != actual[k]}
    duplicate_count = len(rows) - len(actual)
    valid = sum(v is not None for v, q in actual.values())
    missing_values = sum(v is None for v, q in actual.values())
    result = {
        "integrity_ok": integrity == [("ok",)],
        "expected": len(expected), "stored": len(rows),
        "missing_keys": len(missing), "unexpected_keys": len(extra),
        "mismatched_value_or_quality": len(different), "duplicate_keys": duplicate_count,
        "valid": valid, "missing_values": missing_values,
    }
    result["passed"] = result["integrity_ok"] and not any((missing, extra, different, duplicate_count))
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--db", required=True)
    p.add_argument("--data", default="data/raw")
    a = p.parse_args()
    try:
        from common.data_reader import read_dataset
        result = inspect(a.db, expected_map(read_dataset(a.data)))
        for key, value in result.items():
            print(f"{key}: {value}")
        print("REPLAY_EXACT_OK" if result["passed"] else "REPLAY_EXACT_FAILED")
        return 0 if result["passed"] else 1
    except Exception as exc:
        print("REPLAY_EXACT_FAILED:", exc)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
