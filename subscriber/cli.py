from common.mqtt_client import arguments, receive
from common.protocol_v02 import decode

def main():
    a = arguments("MQTT subscriber").parse_args()
    def handler(topic, payload):
        row = decode(topic, payload)
        print(row["observed_at"], row["metric"],
              row["value"] if row["value"] is not None else "MISSING", flush=True)
    receive(a, "subscriber", handler)
if __name__ == "__main__":
    main()
