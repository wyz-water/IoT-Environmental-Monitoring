"""线程化 MQTT 3.1.1 订阅客户端（仅标准库）。

职责：
* 连接 / 断线自动重连（指数退避）；
* 订阅与退订、QoS 0/1 发布与接收确认；
* Keepalive 心跳与死连接检测；
* 通过回调把消息与连接状态交给上层。
"""

from __future__ import annotations

import socket
import threading
import time
import uuid

from . import mqtt_codec as codec

CONNACK_REASONS = {
    1: "协议版本不被支持",
    2: "Client ID 被拒绝",
    3: "服务端不可用",
    4: "用户名或密码错误",
    5: "未授权",
}


class MQTTClient:
    def __init__(
        self,
        host: str,
        port: int,
        client_id: str | None = None,
        keepalive: int = 30,
        username: str | None = None,
        password: str | None = None,
        on_message=None,
        on_status=None,
        reconnect_min: float = 1.0,
        reconnect_max: float = 30.0,
    ) -> None:
        self.host = host
        self.port = int(port)
        self.client_id = client_id or f"iot-sub-{uuid.uuid4().hex[:8]}"
        self.keepalive = max(5, int(keepalive))
        self.username = username
        self.password = password
        self.on_message = on_message
        self.on_status = on_status
        self.reconnect_min = reconnect_min
        self.reconnect_max = reconnect_max

        self._lock = threading.RLock()
        self._send_lock = threading.Lock()
        self._subs: dict[str, int] = {}
        self._sock: socket.socket | None = None
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self._connected = threading.Event()
        self._state = "idle"
        self._detail = "未连接"

        self._packet_id = 0
        self._packet_id_lock = threading.Lock()
        self._pending_acks: dict[int, threading.Event] = {}
        self._pending_lock = threading.Lock()

        self.reconnects = 0
        self.connected_since: float | None = None
        self.last_error = ""
        self.started_at = time.time()

    # ---------- 生命周期 ----------

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, name="mqtt-client", daemon=True)
        self._thread.start()

    def stop(self, timeout: float = 3.0) -> None:
        self._stop.set()
        sock = self._sock
        if sock is not None:
            try:
                with self._send_lock:
                    sock.sendall(codec.disconnect_packet())
            except OSError:
                pass
            try:
                sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            try:
                sock.close()
            except OSError:
                pass
        self._connected.clear()
        self._set_state("stopped", "已停止")
        if self._thread:
            self._thread.join(timeout)

    def wait_connected(self, timeout: float = 8.0) -> bool:
        return self._connected.wait(timeout)

    @property
    def state(self) -> str:
        return self._state

    @property
    def connected(self) -> bool:
        return self._connected.is_set()

    def set_status_callback(self, callback) -> None:
        self.on_status = callback

    # ---------- 订阅 ----------

    def set_subscriptions(self, topics: list[tuple[str, int]]) -> None:
        with self._lock:
            self._subs = {topic: int(qos) for topic, qos in topics}
        if self.connected:
            self._send_subscribe(self._subs)

    def subscriptions(self) -> list[dict]:
        with self._lock:
            return [{"topic": topic, "qos": qos} for topic, qos in self._subs.items()]

    def subscribe(self, topic: str, qos: int = 1) -> None:
        topic = topic.strip()
        if not topic:
            return
        with self._lock:
            self._subs[topic] = int(qos)
        if self.connected:
            self._send_subscribe({topic: int(qos)})

    def unsubscribe(self, topic: str) -> None:
        with self._lock:
            self._subs.pop(topic, None)
        if self.connected:
            packet_id = self._next_packet_id()
            try:
                self._send(codec.unsubscribe_packet(packet_id, [topic]))
            except OSError as exc:
                self.last_error = str(exc)

    # ---------- 发布 ----------

    def publish(
        self,
        topic: str,
        payload: bytes | str,
        qos: int = 1,
        retain: bool = False,
        timeout: float = 3.0,
    ) -> bool:
        if not self.connected:
            return False
        data = payload.encode("utf-8") if isinstance(payload, str) else payload
        packet_id = self._next_packet_id() if qos else None
        packet = codec.publish_packet(topic, data, qos=qos, retain=retain, packet_id=packet_id)
        event = None
        if qos:
            event = threading.Event()
            with self._pending_lock:
                self._pending_acks[packet_id] = event  # type: ignore[index]
        try:
            self._send(packet)
        except OSError:
            return False
        if qos == 0 or event is None or packet_id is None:
            return True
        acknowledged = event.wait(timeout)
        with self._pending_lock:
            self._pending_acks.pop(packet_id, None)
        return acknowledged

    # ---------- 内部：连接与重连 ----------

    def _run(self) -> None:
        attempt = 0
        while not self._stop.is_set():
            attempt += 1
            try:
                if attempt > 1:
                    self.reconnects += 1
                self._connect_once(attempt)
                self._read_loop()
                raise ConnectionError("连接被关闭")
            except Exception as exc:  # noqa: BLE001 - 任何连接异常都走重连
                self.last_error = str(exc) or exc.__class__.__name__
                self._close_socket()
                self._connected.clear()
                if self._stop.is_set():
                    break
                delay = min(self.reconnect_max, self.reconnect_min * (2 ** min(attempt - 1, 5)))
                self._connected.clear()
                self._set_state("disconnected", f"连接断开：{self.last_error}；{delay:.0f} 秒后重连")
                attempt = max(attempt, 1)
                self._stop.wait(delay)

    def _connect_once(self, attempt: int) -> None:
        self._set_state("connecting", f"正在连接 {self.host}:{self.port}…")
        sock = socket.create_connection((self.host, self.port), timeout=6.0)
        sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        sock.settimeout(1.0)
        self._sock = sock
        self._send(codec.connect_packet(
            self.client_id,
            keepalive=self.keepalive,
            username=self.username,
            password=self.password,
        ))
        packet = codec.read_packet(sock)
        if packet.packet_type != codec.CONNACK:
            raise ConnectionError(f"期望 CONNACK，收到 {packet.name}")
        session_present, reason = codec.parse_connack(packet.body)
        if reason != 0:
            raise ConnectionError(CONNACK_REASONS.get(reason, f"CONNACK 返回码 {reason}"))
        self._connected.set()
        self.connected_since = time.time()
        self._set_state("connected", f"已连接 {self.host}:{self.port}")
        if attempt == 1:
            self.reconnects = 0
        with self._lock:
            subs = dict(self._subs)
        if subs:
            self._send_subscribe(subs)

    def _read_loop(self) -> None:
        sock = self._sock
        if sock is None:
            raise ConnectionError("socket 未建立")
        buffer = bytearray()
        last_received = time.time()
        last_ping = time.time()
        while not self._stop.is_set():
            try:
                chunk = sock.recv(65536)
                if not chunk:
                    raise ConnectionError("Broker 关闭了连接")
                buffer.extend(chunk)
                last_received = time.time()
            except socket.timeout:
                pass
            except OSError as exc:
                raise ConnectionError(f"读取失败：{exc}") from exc
            while True:
                packet = codec.extract_packet(buffer)
                if packet is None:
                    break
                self._handle_packet(packet)
            now = time.time()
            if now - last_ping >= max(5.0, self.keepalive * 0.75):
                self._send(codec.pingreq_packet())
                last_ping = now
            if now - last_received > self.keepalive * 2 + 5:
                raise ConnectionError("心跳超时，未收到 Broker 数据")

    def _handle_packet(self, packet: codec.Packet) -> None:
        if packet.packet_type == codec.PUBLISH:
            info = codec.parse_publish(packet.flags, packet.body)
            qos = info["qos"]
            if qos == 1 and info["packet_id"] is not None:
                self._send(codec.ack_packet(codec.PUBACK, info["packet_id"]))
            elif qos == 2 and info["packet_id"] is not None:
                self._send(codec.ack_packet(codec.PUBREC, info["packet_id"]))
            if self.on_message:
                try:
                    self.on_message(
                        info["topic"],
                        info["payload"],
                        qos=qos,
                        retain=info["retain"],
                    )
                except Exception:  # noqa: BLE001 - 回调异常不能拖垮读取线程
                    pass
        elif packet.packet_type == codec.PUBACK:
            self._resolve_ack(packet.body)
        elif packet.packet_type == codec.PUBREC:
            packet_id = int.from_bytes(packet.body[:2], "big")
            self._send(codec.ack_packet(codec.PUBREL, packet_id))
        elif packet.packet_type == codec.PUBREL:
            packet_id = int.from_bytes(packet.body[:2], "big")
            self._send(codec.ack_packet(codec.PUBCOMP, packet_id))
        elif packet.packet_type == codec.PUBCOMP:
            self._resolve_ack(packet.body)
        elif packet.packet_type == codec.PINGRESP:
            return
        elif packet.packet_type == codec.SUBACK:
            packet_id, codes = codec.parse_suback(packet.body)
            if any(code == 0x80 for code in codes):
                self.last_error = "部分主题订阅被 Broker 拒绝"
        elif packet.packet_type == codec.UNSUBACK:
            return
        else:
            return

    def _resolve_ack(self, body: bytes) -> None:
        if len(body) < 2:
            return
        packet_id = int.from_bytes(body[:2], "big")
        with self._pending_lock:
            event = self._pending_acks.get(packet_id)
        if event:
            event.set()

    def _close_socket(self) -> None:
        sock = self._sock
        self._sock = None
        if sock is not None:
            try:
                sock.close()
            except OSError:
                pass

    def _send_subscribe(self, topics: dict[str, int]) -> None:
        packet_id = self._next_packet_id()
        try:
            self._send(codec.subscribe_packet(packet_id, list(topics.items())))
        except OSError as exc:
            self.last_error = str(exc)

    # ---------- 内部：工具 ----------

    def _send(self, data: bytes) -> None:
        sock = self._sock
        if sock is None:
            raise ConnectionError("socket 未建立")
        with self._send_lock:
            sock.sendall(data)

    def _next_packet_id(self) -> int:
        with self._packet_id_lock:
            self._packet_id = self._packet_id % 65535 + 1
            return self._packet_id

    def _set_state(self, state: str, detail: str) -> None:
        self._state = state
        self._detail = detail
        if self.on_status:
            try:
                self.on_status(state, detail)
            except Exception:  # noqa: BLE001
                pass

    @property
    def detail(self) -> str:
        return self._detail
