"""MQTT 编解码与主题匹配的单元测试。"""

from __future__ import annotations

import unittest

from subscriber.webapp import mqtt_codec as codec


def packet_from_bytes(raw: bytes) -> codec.Packet:
    buffer = bytearray(raw)
    packet = codec.extract_packet(buffer)
    if packet is None or buffer:
        raise AssertionError("无法从字节流中完整取出报文")
    return packet


class RemainingLengthTest(unittest.TestCase):
    def test_small_values(self) -> None:
        for value in (0, 1, 127, 128, 16383, 16384, 2097151):
            data = codec.encode_remaining_length(value)
            self.assertLessEqual(len(data), 4)
            multiplier = 1
            decoded = 0
            for byte in data:
                decoded += (byte & 0x7F) * multiplier
                multiplier *= 128
            self.assertEqual(decoded, value)

    def test_extract_packet_incremental(self) -> None:
        raw = codec.publish_packet("iot/a/temp", b'{"v":1}', qos=0)
        buffer = bytearray()
        result = None
        for byte in raw:
            buffer.append(byte)
            result = codec.extract_packet(buffer)
        self.assertIsNotNone(result)
        assert result is not None
        self.assertEqual(result.packet_type, codec.PUBLISH)
        info = codec.parse_publish(result.flags, result.body)
        self.assertEqual(info["topic"], "iot/a/temp")
        self.assertEqual(info["payload"], b'{"v":1}')
        self.assertEqual(info["qos"], 0)
        self.assertFalse(info["retain"])
        self.assertFalse(info["dup"])
        self.assertIsNone(info["packet_id"])


class TopicMatchTest(unittest.TestCase):
    def test_exact_and_wildcards(self) -> None:
        self.assertTrue(codec.topic_matches("iot/area1/+", "iot/area1/temperature"))
        self.assertFalse(codec.topic_matches("iot/area1/+", "iot/area1/temp/x"))
        self.assertTrue(codec.topic_matches("iot/#", "iot/area1/temperature"))
        self.assertTrue(codec.topic_matches("#", "iot/area1/temperature"))
        self.assertFalse(codec.topic_matches("iot/+/temperature", "iot/area1/temperature/history"))
        self.assertTrue(codec.topic_matches("iot/+/temperature", "iot/area1/temperature"))

    def test_dollar_topics_hidden_from_hash(self) -> None:
        self.assertFalse(codec.topic_matches("#", "$SYS/broker/uptime"))
        self.assertTrue(codec.topic_matches("$SYS/#", "$SYS/broker/uptime"))


class PacketBuildTest(unittest.TestCase):
    def test_connect_packet(self) -> None:
        raw = codec.connect_packet("client-1", keepalive=30, username="u", password="p")
        packet = packet_from_bytes(raw)
        self.assertEqual(packet.packet_type, codec.CONNECT)
        info = codec.parse_connect(packet.body)
        self.assertEqual(info["client_id"], "client-1")
        self.assertEqual(info["keepalive"], 30)
        self.assertEqual(info["username"], "u")
        self.assertEqual(info["password"], "p")

    def test_subscribe_packet(self) -> None:
        raw = codec.subscribe_packet(7, [("iot/area1/+", 1)])
        packet = packet_from_bytes(raw)
        self.assertEqual(packet.packet_type, codec.SUBSCRIBE)
        packet_id, filters = codec.parse_subscribe(packet.body)
        self.assertEqual(packet_id, 7)
        self.assertEqual(filters, [("iot/area1/+", 1)])

    def test_publish_qos1(self) -> None:
        raw = codec.publish_packet("iot/a/temp", b"21.5", qos=1, packet_id=42, retain=True)
        packet = packet_from_bytes(raw)
        info = codec.parse_publish(packet.flags, packet.body)
        self.assertEqual(info["topic"], "iot/a/temp")
        self.assertEqual(info["qos"], 1)
        self.assertEqual(info["packet_id"], 42)
        self.assertTrue(info["retain"])

    def test_ack_and_ping(self) -> None:
        ack = packet_from_bytes(codec.ack_packet(codec.PUBACK, 9))
        self.assertEqual(ack.packet_type, codec.PUBACK)
        self.assertEqual(int.from_bytes(ack.body[:2], "big"), 9)
        ping = packet_from_bytes(codec.pingreq_packet())
        self.assertEqual(ping.packet_type, codec.PINGREQ)


if __name__ == "__main__":
    unittest.main()
