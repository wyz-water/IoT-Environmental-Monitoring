"""仅用于开发自测与答辩兜底的本机 MQTT Broker（标准库实现）。

真实评阅环境使用成员A 在局域网部署的 Mosquitto；本模块无第三方依赖，
支持 CONNECT/PUBLISH(QoS0/1/2)/SUBSCRIBE/PING 与保留消息，足够驱动
订阅端演示。它是演示工具，不作为课程要求的 Broker 交付物。
"""

from __future__ import annotations

import socket
import threading
import time

from . import mqtt_codec as codec


class _Client:
    def __init__(self, broker: "MiniBroker", sock: socket.socket, addr) -> None:
        self.broker = broker
        self.sock = sock
        self.addr = addr
        self.client_id = ""
        self.subs: dict[str, int] = {}
        self.qos2_inflight: dict[int, tuple[str, bytes, int, bool]] = {}
        self.send_lock = threading.Lock()
        self.packet_id = 0
        self.last_seen = time.time()
        self.alive = True

    def next_packet_id(self) -> int:
        self.packet_id = self.packet_id % 65535 + 1
        return self.packet_id

    def send(self, data: bytes) -> None:
        if not self.alive:
            return
        try:
            with self.send_lock:
                self.sock.sendall(data)
        except OSError:
            self.alive = False


class MiniBroker:
    def __init__(self, host: str = "127.0.0.1", port: int = 0, verbose: bool = False) -> None:
        self.host = host
        self.port = port
        self.verbose = verbose
        self._server: socket.socket | None = None
        self._clients: dict[str, _Client] = {}
        self._retained: dict[str, tuple[bytes, int]] = {}
        self._lock = threading.RLock()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        server.bind((self.host, self.port))
        server.listen(16)
        server.settimeout(0.5)
        self._server = server
        self.port = server.getsockname()[1]
        self._thread = threading.Thread(target=self._accept_loop, name="mini-broker", daemon=True)
        self._thread.start()
        self._log(f"listening on {self.host}:{self.port}")

    def stop(self) -> None:
        self._stop.set()
        if self._server is not None:
            try:
                self._server.close()
            except OSError:
                pass
        with self._lock:
            clients = list(self._clients.values())
        for client in clients:
            client.alive = False
            try:
                client.sock.close()
            except OSError:
                pass
        if self._thread:
            self._thread.join(2)

    # ---------- 连接处理 ----------

    def _accept_loop(self) -> None:
        while not self._stop.is_set():
            try:
                conn, addr = self._server.accept()  # type: ignore[union-attr]
            except socket.timeout:
                continue
            except OSError:
                break
            conn.settimeout(1.0)
            threading.Thread(target=self._handle_client, args=(conn, addr), daemon=True).start()

    def _handle_client(self, conn: socket.socket, addr) -> None:
        client = _Client(self, conn, addr)
        buffer = bytearray()
        try:
            connect_packet = codec.read_packet(conn)
            if connect_packet.packet_type != codec.CONNECT:
                conn.close()
                return
            info = codec.parse_connect(connect_packet.body)
            client.client_id = info["client_id"] or f"anon-{addr[1]}"
            keepalive = max(5, info["keepalive"])
            with self._lock:
                old = self._clients.pop(client.client_id, None)
                if old is not None:
                    old.alive = False
                    try:
                        old.sock.close()
                    except OSError:
                        pass
                self._clients[client.client_id] = client
            client.send(codec.build_packet(codec.CONNACK, 0, b"\x00\x00"))
            self._log(f"client connected: {client.client_id} from {addr}")
            while not self._stop.is_set() and client.alive:
                if time.time() - client.last_seen > keepalive * 1.5 + 5:
                    break
                try:
                    chunk = conn.recv(65536)
                except socket.timeout:
                    continue
                except OSError:
                    break
                if not chunk:
                    break
                client.last_seen = time.time()
                buffer.extend(chunk)
                while True:
                    packet = codec.extract_packet(buffer)
                    if packet is None:
                        break
                    self._dispatch(client, packet)
        except (EOFError, OSError, ValueError):
            pass
        finally:
            with self._lock:
                if self._clients.get(client.client_id) is client:
                    self._clients.pop(client.client_id, None)
            client.alive = False
            try:
                conn.close()
            except OSError:
                pass

    def _dispatch(self, client: _Client, packet: codec.Packet) -> None:
        if packet.packet_type == codec.PUBLISH:
            info = codec.parse_publish(packet.flags, packet.body)
            self._on_publish(client, info)
        elif packet.packet_type == codec.SUBSCRIBE:
            packet_id, topics = codec.parse_subscribe(packet.body)
            codes = []
            with self._lock:
                for topic_filter, qos in topics:
                    client.subs[topic_filter] = qos
                    codes.append(min(qos, 1))
            client.send(codec.build_packet(codec.SUBACK, 0, packet_id.to_bytes(2, "big") + bytes(codes)))
            for topic_filter, _ in topics:
                self._send_retained(client, topic_filter)
        elif packet.packet_type == codec.UNSUBSCRIBE:
            packet_id, topics = codec.parse_unsubscribe(packet.body)
            with self._lock:
                for topic in topics:
                    client.subs.pop(topic, None)
            client.send(codec.build_packet(codec.UNSUBACK, 0, packet_id.to_bytes(2, "big")))
        elif packet.packet_type == codec.PUBREL:
            packet_id = int.from_bytes(packet.body[:2], "big")
            published = client.qos2_inflight.pop(packet_id, None)
            if published:
                topic, payload, qos, retain = published
                self._route(topic, payload, qos, retain)
            client.send(codec.ack_packet(codec.PUBCOMP, packet_id))
        elif packet.packet_type == codec.PINGREQ:
            client.send(codec.build_packet(codec.PINGRESP, 0, b""))
        elif packet.packet_type == codec.DISCONNECT:
            client.alive = False
        else:
            return

    def _on_publish(self, client: _Client, info: dict) -> None:
        topic = info["topic"]
        payload = info["payload"]
        qos = info["qos"]
        retain = info["retain"]
        if len(payload) > 1024 * 1024:
            return
        if retain:
            with self._lock:
                if payload:
                    self._retained[topic] = (payload, qos)
                else:
                    self._retained.pop(topic, None)
        if qos == 2:
            packet_id = info["packet_id"]
            client.qos2_inflight[packet_id] = (topic, payload, qos, retain)
            client.send(codec.ack_packet(codec.PUBREC, packet_id))
            return
        self._route(topic, payload, qos, retain)
        if qos == 1:
            client.send(codec.ack_packet(codec.PUBACK, info["packet_id"]))

    def _route(self, topic: str, payload: bytes, qos: int, retain: bool) -> None:
        with self._lock:
            clients = list(self._clients.values())
        for client in clients:
            matched_qos = None
            for topic_filter, sub_qos in list(client.subs.items()):
                if codec.topic_matches(topic_filter, topic):
                    matched_qos = max(matched_qos or 0, min(qos, sub_qos))
            if matched_qos is None:
                continue
            packet_id = client.next_packet_id() if matched_qos else None
            try:
                client.send(codec.publish_packet(
                    topic, payload, qos=matched_qos, retain=False, packet_id=packet_id
                ))
            except OSError:
                client.alive = False

    def _send_retained(self, client: _Client, topic_filter: str) -> None:
        with self._lock:
            retained = list(self._retained.items())
        for topic, (payload, qos) in retained:
            if not codec.topic_matches(topic_filter, topic):
                continue
            matched_qos = min(qos, client.subs.get(topic_filter, qos))
            packet_id = client.next_packet_id() if matched_qos else None
            client.send(codec.publish_packet(
                topic, payload, qos=matched_qos, retain=True, packet_id=packet_id
            ))

    def _log(self, message: str) -> None:
        if self.verbose:
            print(f"[mini-broker] {message}")
