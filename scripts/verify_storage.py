import argparse
import sqlite3
from pathlib import Path

def main():
    p = argparse.ArgumentParser()
    p.add_argument("--db", default="runtime/observations.db")
    p.add_argument("--expect", type=int)
    a = p.parse_args()
    if not Path(a.db).is_file():
        p.error("Database not found")
    conn = sqlite3.connect(a.db)
    try:
        integrity = conn.execute("PRAGMA integrity_check").fetchone()[0]
        total = conn.execute("SELECT COUNT(*) FROM observations").fetchone()[0]
        print("Integrity:", integrity, "Total:", total)
        for row in conn.execute("SELECT metric, COUNT(*), COUNT(*)-COUNT(value) FROM observations GROUP BY metric"):
            print(row[0], "records:", row[1], "missing:", row[2])
        if integrity != "ok" or (a.expect is not None and total != a.expect):
            raise SystemExit(1)
    finally:
        conn.close()
if __name__ == "__main__":
    main()
