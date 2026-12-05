import unittest
import tempfile
from pathlib import Path
import sqlite3
from common.data_reader import read_observations
from common.protocol_v02 import encode, decode
from common.storage import initialize, store

class FoundationTests(unittest.TestCase):
    def test_pipeline(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)/"temperature.txt"
            p.write_text('{"2014-01-01T00:20:00":"","2014-01-01T00:00:00":"2"}')
            rows = read_observations(p, "temperature")
            self.assertEqual(rows[0]["value"], 2)
            self.assertIsNone(rows[1]["value"])
            with sqlite3.connect(":memory:") as conn:
                initialize(conn)
                for r in rows:
                    self.assertTrue(store(conn, decode(*encode(r))))
                    self.assertFalse(store(conn, r))
                self.assertEqual(conn.execute("SELECT count(*) FROM observations").fetchone()[0],2)
    def test_duplicate(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)/"x.txt"
            p.write_text('{"2014-01-01T00:00:00":"2","2014-01-01T00:00:00":"3"}')
            with self.assertRaises(ValueError):
                read_observations(p,"temperature")
    def test_topic(self):
        with self.assertRaises(ValueError):
            decode("iot/environment/pressure",'{"metric":"temperature","observed_at":"2014-01-01T00:00:00","value":2,"quality_flag":"valid"}')
