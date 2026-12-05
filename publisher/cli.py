import threading
import time
from common.data_reader import read_dataset
from common.protocol_v02 import encode
from common.mqtt_client import arguments, client_for, start

def main():
    p = arguments("Historical MQTT publisher")
    p.add_argument("--data", default="data/raw")
    p.add_argument("--limit", type=int, default=30, help="Number of records; 0 means all")
    p.add_argument("--interval", type=float, default=.1, help="Seconds between messages")
    a = p.parse_args()
    if a.limit < 0 or a.interval < 0:
        p.error("Nonnegative limit and interval required")
    rows = read_dataset(a.data)
    if a.limit:
        rows = rows[:a.limit]
    c = client_for(a, "publisher")
    ready = threading.Event()
    def connected(c, u, flags, reason, props):
        if not reason.is_failure:
            ready.set()
        else:
            print(f"Connection refused: {reason}")
    c.on_connect = connected
    count = 0
    try:
        start(c, a, ready)
        for row in rows:
            topic, payload = encode(row)
            info = c.publish(topic, payload, qos=1, retain=False)
            info.wait_for_publish(timeout=10)
            if not info.is_published():
                raise RuntimeError("Publish acknowledgement timed out")
            count += 1
            print(f"{topic} {payload}", flush=True)
            time.sleep(a.interval)
    except KeyboardInterrupt:
        print("Replay interrupted")
    finally:
        c.disconnect()
        c.loop_stop()
        print(f"Acknowledged: {count}/{len(rows)}")
if __name__ == "__main__":
    main()
