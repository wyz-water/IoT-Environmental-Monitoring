"""MQTT 3.1.1 报文编解码（订阅端 + 演示用简易 Broker 共用的子集）。

只实现本项目会用到的报文：CONNECT/CONNACK、PUBLISH/PUBACK/PUBREC/
PUBREL/PUBCOMP、SUBSCRIBE/SUBACK、UNSUBSCRIBE/UNSUBACK、PINGREQ/PINGRESP、
DISCONNECT。所有多字节整数均为网络字节序（大端）。
"""

from __future__ import annotations

import socket
import struct
from dataclasses import dataclass

CONNECT = 1
CONNACK = 2
PUBLISH = 3
PUBACK = 4
PUBREC = 5
PUBREL = 6
PUBCOMP = 7
SUBSCRIBE = 8
SUBACK = 9
UNSUBSCRIBE = 10
UNSUBACK = 11
PINGREQ = 12
PINGRESP = 13
DISCONNECT = 14

PACKET_NAMES = {
    CONNECT: "CONNECT",
    CONNACK: "CONNACK",
    PUBLISH: "PUBLISH",
    PUBACK: "PUBACK",
    PUBREC: "PUBREC",
    PUBREL: "PUBREL",
    PUBCOMP: "PUBCOMP",
    SUBSCRIBE: "SUBSCRIBE",
    SUBACK: "SUBACK",
    UNSUBSCRIBE: "UNSUBSCRIBE",
    UNSUBACK: "UNSUBACK",
    PINGREQ: "PINGREQ",
    PINGRESP: "PINGRESP",
    DISCONNECT: "DISCONNECT",
}

MAX_REMAINING_LENGTH = 268_435_455


def encode_remaining_length(value: int) -> bytes:
    """把剩余长度编码为 MQTT 可变字节整数（1~4 字节）。"""
    if value < 0 or value > MAX_REMAINING_LENGTH:
        raise ValueError(f"remaining length out of range: {value}")
    out = bytearray()
    while True:
        digit = value % 128
        value //= 128
        if value:
            digit |= 0x80
        out.append(digit)
        if not value:
            return bytes(out)


def recv_exact(sock: socket.socket, size: int) -> bytes:
    """从 socket 精确读取 size 字节；对端关闭时抛 EOFError。"""
    chunks = bytearray()
    while len(chunks) < size:
        chunk = sock.recv(size - len(chunks))
        if not chunk:
            raise EOFError("connection closed by peer")
        chunks.extend(chunk)
    return bytes(chunks)


def _read_remaining_length(sock: socket.socket) -> int:
    multiplier = 1
    value = 0
    for _ in range(4):
        byte = recv_exact(sock, 1)[0]
        value += (byte & 0x7F) * multiplier
        if not byte & 0x80:
            return value
        multiplier *= 128
    raise ValueError("malformed remaining length (more than 4 bytes)")


@dataclass(frozen=True)
class Packet:
    packet_type: int
    flags: int
    body: bytes

    @property
    def name(self) -> str:
        return PACKET_NAMES.get(self.packet_type, f"UNKNOWN({self.packet_type})")


def read_packet(sock: socket.socket) -> Packet:
    """读取一个完整的 MQTT 报文（阻塞）。"""
    header = recv_exact(sock, 1)[0]
    packet_type = header >> 4
    flags = header & 0x0F
    body = recv_exact(sock, _read_remaining_length(sock))
    return Packet(packet_type, flags, body)


def extract_packet(buffer: bytearray) -> Packet | None:
    """从接收缓冲区里取出一个完整报文；数据不足时返回 None。

    用于非阻塞读取：调用方把 ``recv`` 到的字节追加进 buffer 后反复调用本函数。
    """
    if len(buffer) < 2:
        return None
    multiplier = 1
    value = 0
    index = 1
    while True:
        if index >= len(buffer):
            return None
        byte = buffer[index]
        index += 1
        value += (byte & 0x7F) * multiplier
        if not byte & 0x80:
            break
        multiplier *= 128
        if multiplier > 128 ** 3:
            raise ValueError("malformed remaining length (more than 4 bytes)")
    total = index + value
    if len(buffer) < total:
        return None
    header = buffer[0]
    body = bytes(buffer[index:total])
    del buffer[:total]
    return Packet(header >> 4, header & 0x0F, body)


def pack_string(text: str) -> bytes:
    data = text.encode("utf-8")
    if len(data) > 0xFFFF:
        raise ValueError("MQTT string exceeds 65535 bytes")
    return struct.pack("!H", len(data)) + data


def unpack_string(body: bytes, offset: int) -> tuple[str, int]:
    if offset + 2 > len(body):
        raise ValueError("truncated MQTT string length")
    (length,) = struct.unpack_from("!H", body, offset)
    start = offset + 2
    end = start + length
    if end > len(body):
        raise ValueError("truncated MQTT string body")
    return body[start:end].decode("utf-8", "replace"), end


def build_packet(packet_type: int, flags: int, body: bytes) -> bytes:
    return bytes([(packet_type << 4) | (flags & 0x0F)]) + encode_remaining_length(len(body)) + body


def connect_packet(
    client_id: str,
    keepalive: int = 30,
    clean_session: bool = True,
    username: str | None = None,
    password: str | None = None,
) -> bytes:
    flags = 0x02 if clean_session else 0x00
    payload = pack_string(client_id)
    if username is not None:
        flags |= 0x80
        payload += pack_string(username)
    if password is not None:
        flags |= 0x40
        payload += pack_string(password)
    variable = pack_string("MQTT") + bytes([4, flags]) + struct.pack("!H", keepalive)
    return build_packet(CONNECT, 0, variable + payload)


def subscribe_packet(packet_id: int, topics: list[tuple[str, int]]) -> bytes:
    body = struct.pack("!H", packet_id)
    for topic_filter, qos in topics:
        body += pack_string(topic_filter) + bytes([qos & 0x03])
    return build_packet(SUBSCRIBE, 0x02, body)


def unsubscribe_packet(packet_id: int, topics: list[str]) -> bytes:
    body = struct.pack("!H", packet_id) + b"".join(pack_string(t) for t in topics)
    return build_packet(UNSUBSCRIBE, 0x02, body)


def publish_packet(
    topic: str,
    payload: bytes,
    qos: int = 0,
    retain: bool = False,
    packet_id: int | None = None,
    dup: bool = False,
) -> bytes:
    flags = (0x08 if dup else 0) | ((qos & 0x03) << 1) | (0x01 if retain else 0)
    body = pack_string(topic)
    if qos:
        if packet_id is None:
            raise ValueError("packet_id is required for QoS > 0")
        body += struct.pack("!H", packet_id)
    return build_packet(PUBLISH, flags, body + payload)


def ack_packet(packet_type: int, packet_id: int) -> bytes:
    flags = 0x02 if packet_type == PUBREL else 0x00
    return build_packet(packet_type, flags, struct.pack("!H", packet_id))


def pingreq_packet() -> bytes:
    return build_packet(PINGREQ, 0, b"")


def disconnect_packet() -> bytes:
    return build_packet(DISCONNECT, 0, b"")


def parse_connack(body: bytes) -> tuple[bool, int]:
    if len(body) < 2:
        raise ValueError("truncated CONNACK")
    return bool(body[0] & 0x01), body[1]


def parse_suback(body: bytes) -> tuple[int, list[int]]:
    if len(body) < 2:
        raise ValueError("truncated SUBACK")
    packet_id = struct.unpack_from("!H", body, 0)[0]
    return packet_id, list(body[2:])


def parse_publish(flags: int, body: bytes) -> dict:
    qos = (flags >> 1) & 0x03
    retain = bool(flags & 0x01)
    dup = bool(flags & 0x08)
    topic, offset = unpack_string(body, 0)
    packet_id: int | None = None
    if qos:
        if offset + 2 > len(body):
            raise ValueError("truncated PUBLISH packet id")
        packet_id = struct.unpack_from("!H", body, offset)[0]
        offset += 2
    return {
        "topic": topic,
        "payload": body[offset:],
        "qos": qos,
        "retain": retain,
        "dup": dup,
        "packet_id": packet_id,
    }


def parse_connect(body: bytes) -> dict:
    protocol, offset = unpack_string(body, 0)
    if offset + 4 > len(body):
        raise ValueError("truncated CONNECT variable header")
    level = body[offset]
    flags = body[offset + 1]
    (keepalive,) = struct.unpack_from("!H", body, offset + 2)
    offset += 4
    client_id, offset = unpack_string(body, offset)
    will_topic = will_message = None
    if flags & 0x04:  # will flag
        will_topic, offset = unpack_string(body, offset)
        (wlen,) = struct.unpack_from("!H", body, offset)
        offset += 2 + wlen
    username = password = None
    if flags & 0x80:
        username, offset = unpack_string(body, offset)
    if flags & 0x40:
        password, offset = unpack_string(body, offset)
    return {
        "protocol": protocol,
        "level": level,
        "clean_session": bool(flags & 0x02),
        "keepalive": keepalive,
        "client_id": client_id,
        "will_topic": will_topic,
        "will_message": will_message,
        "username": username,
        "password": password,
    }


def parse_subscribe(body: bytes) -> tuple[int, list[tuple[str, int]]]:
    if len(body) < 2:
        raise ValueError("truncated SUBSCRIBE")
    packet_id = struct.unpack_from("!H", body, 0)[0]
    offset = 2
    topics: list[tuple[str, int]] = []
    while offset < len(body):
        topic_filter, offset = unpack_string(body, offset)
        if offset >= len(body):
            raise ValueError("truncated SUBSCRIBE qos")
        topics.append((topic_filter, body[offset] & 0x03))
        offset += 1
    return packet_id, topics


def parse_unsubscribe(body: bytes) -> tuple[int, list[str]]:
    if len(body) < 2:
        raise ValueError("truncated UNSUBSCRIBE")
    packet_id = struct.unpack_from("!H", body, 0)[0]
    offset = 2
    topics: list[str] = []
    while offset < len(body):
        topic, offset = unpack_string(body, offset)
        topics.append(topic)
    return packet_id, topics


def topic_matches(topic_filter: str, topic: str) -> bool:
    """MQTT 主题通配符匹配（支持 + 与 #，遵守 $ 开头的系统主题规则）。"""
    if not topic_filter or not topic:
        return False
    filter_levels = topic_filter.split("/")
    topic_levels = topic.split("/")
    if filter_levels[0] in ("+", "#") and topic_levels[0].startswith("$"):
        return False
    for index, part in enumerate(filter_levels):
        if part == "#":
            return True
        if index >= len(topic_levels):
            return False
        if part != "+" and part != topic_levels[index]:
            return False
    return len(filter_levels) == len(topic_levels)
