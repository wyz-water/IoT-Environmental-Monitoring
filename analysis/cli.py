import sqlite3
from pathlib import Path
from common.mqtt_client import arguments, receive
from common.protocol_v02 import decode
from common.storage import initialize, store

def main():
    p = arguments("Independent MQTT storage client")
    p.add_argument("--db", default="runtime/observations.db")
    a = p.parse_args()
    Path(a.db).parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(a.db) as conn:
        initialize(conn)
    def handler(topic, payload):
        row = decode(topic, payload)
        # Connection is created in the MQTT callback thread.
        conn = sqlite3.connect(a.db, timeout=10)
        try:
            inserted = store(conn, row)
        finally:
            conn.close()
        print("INSERTED" if inserted else "DUPLICATE", row, flush=True)
    receive(a, "analysis", handler)
if __name__ == "__main__":
    main()
