import unittest
from common.protocol import encode_message, decode_message

class ProtocolTest(unittest.TestCase):
    def test_roundtrip(self):
        ts = "2026-01-01T08:00:00"
        self.assertEqual(decode_message(encode_message(ts, 23.5)), [(ts, 23.5)])

    def test_batch(self):
        self.assertEqual(len(decode_message('{"2026-01-01T08:00:00":"23.5","2026-01-01T08:01:00":"23.6"}')), 2)

    def test_invalid(self):
        for payload in ('[]', '{}', '{"bad":"23"}', '{"2026-01-01T08:00:00":"NaN"}'):
            with self.subTest(payload=payload), self.assertRaises(ValueError):
                decode_message(payload)
