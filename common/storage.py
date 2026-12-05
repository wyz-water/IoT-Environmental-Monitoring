import sqlite3
from datetime import datetime, timezone

SCHEMA = """
CREATE TABLE IF NOT EXISTS observations (
 id INTEGER PRIMARY KEY,
 metric TEXT NOT NULL CHECK(metric IN ('temperature','humidity','pressure')),
 observed_at TEXT NOT NULL,
 value REAL,
 received_at TEXT NOT NULL,
 quality_flag TEXT NOT NULL CHECK(quality_flag IN ('valid','missing')),
 CHECK((quality_flag='missing' AND value IS NULL) OR
       (quality_flag='valid' AND value IS NOT NULL)),
 UNIQUE(metric, observed_at)
);
"""
def initialize(conn):
    conn.executescript(SCHEMA)

def store(conn, record):
    with conn:
        cursor = conn.execute("""INSERT INTO observations
          (metric, observed_at, value, received_at, quality_flag)
          VALUES (?, ?, ?, ?, ?)
          ON CONFLICT(metric, observed_at) DO NOTHING""",
          (record["metric"], record["observed_at"], record["value"],
           datetime.now(timezone.utc).isoformat(), record["quality_flag"]))
    return cursor.rowcount == 1
