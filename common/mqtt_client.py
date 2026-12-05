import argparse
import os
import threading
import uuid
import paho.mqtt.client as mqtt

def arguments(description):
    p = argparse.ArgumentParser(description=description)
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=1883)
    p.add_argument("--username")
    return p

def client_for(args, role):
    c = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2,
                    client_id=f"{role}-{uuid.uuid4().hex[:12]}",
                    protocol=mqtt.MQTTv311)
    if args.username:
        c.username_pw_set(args.username, os.environ.get("MQTT_PASSWORD"))
    c.reconnect_delay_set(1, 15)
    return c

def start(c, args, ready):
    c.connect(args.host, args.port, 60)
    c.loop_start()
    if not ready.wait(10):
        c.disconnect()
        c.loop_stop()
        raise RuntimeError("Connection or subscription not acknowledged")

def receive(args, role, handler):
    ready = threading.Event()
    failed = threading.Event()
    c = client_for(args, role)
    def on_connect(c, u, flags, reason, props):
        if reason.is_failure:
            print(f"Connection refused: {reason}", flush=True)
            return
        c.subscribe("iot/environment/#", qos=1)
    def on_subscribe(c, u, mid, reasons, props):
        if any(x.is_failure for x in reasons):
            print("Subscription refused", flush=True)
            failed.set()
        else:
            print(f"{role}: READY", flush=True)
        ready.set()
    def on_message(c, u, msg):
        try:
            handler(msg.topic, msg.payload)
        except (ValueError, TypeError, KeyError) as exc:
            print(f"Rejected message: {exc}", flush=True)
        except Exception as exc:
            print(f"Processing failed: {exc}", flush=True)
            failed.set()
    c.on_connect = on_connect
    c.on_subscribe = on_subscribe
    c.on_message = on_message
    try:
        start(c, args, ready)
        while not failed.wait(.2):
            pass
        raise RuntimeError("Receiver failed")
    except KeyboardInterrupt:
        print("Stopped")
    finally:
        c.disconnect()
        c.loop_stop()
