"""Offline v0.9 regressions; no real network, Qt or course data."""
from pathlib import Path
from types import SimpleNamespace
from contextlib import closing, redirect_stdout
import hashlib
import io
import sqlite3
import tempfile
import threading
import unittest
from unittest.mock import patch
from scripts import lan_v09

from scripts.lan_v09 import private_ip, valid_port, config_text, acl_text, ROLES
from scripts.lan_probe_v09 import check
from scripts.run_analysis_isolated_v09 import run_folder
from scripts.verify_lan_replay_v09 import expected_map, inspect


class ConfigTests(unittest.TestCase):
    def test_bind_scope(self):
        for value in ("10.1.2.3", "172.16.1.5", "192.168.1.10"):
            self.assertEqual(private_ip(value), value)
        for value in ("0.0.0.0", "127.0.0.1", "8.8.8.8", "169.254.3.4",
                      "192.0.2.1", "::1", "100.64.1.2", "192.168.1.3\nlistener 1883"):
            with self.assertRaises(ValueError):
                private_ip(value)

    def test_config_scope_and_auth(self):
        text = config_text("192.168.1.10", 1884)
        self.assertIn("listener 1884 192.168.1.10\n", text)
        self.assertIn("allow_anonymous false", text)
        self.assertIn("password_file passwords", text)
        self.assertIn("acl_file access.acl", text)
        self.assertNotIn("allow_anonymous true", text)
        for value in (0, 100, 65536, "x"):
            with self.assertRaises(ValueError):
                valid_port(value)

    def test_acl_separation(self):
        text = acl_text()
        for role in ROLES:
            self.assertIn("user " + role, text)
        pub = text.split("user publisher\n")[1].split("user subscriber")[0]
        self.assertNotIn("topic read ", pub)
        self.assertEqual(pub.count("topic write iot/environment/"), 3)
        self.assertNotIn("topic write iot/environment/#", text)
        for role in ("subscriber", "analysis"):
            section = text.split("user " + role + "\n")[1].split("user ")[0]
            self.assertNotIn("topic write ", section)
            self.assertIn("topic read iot/environment/#", section)

    def test_setup_never_uses_batch_passwords_and_refuses_overwrite(self):
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder)/"runtime"/"lan_v09"
            calls=[]
            def fake_run(args,cwd,check):
                calls.append(args)
                with (cwd/"passwords").open("a",encoding="ascii") as f:
                    f.write(args[-1]+":synthetic-hash\\n")
            with patch.object(lan_v09,"LAN_DIR",target), \
                 patch.object(lan_v09,"executable",side_effect=lambda name,directory:name), \
                 patch.object(lan_v09.socket,"socket"), \
                 patch.object(lan_v09.subprocess,"run",side_effect=fake_run):
                with redirect_stdout(io.StringIO()):
                    lan_v09.setup("192.168.1.10",1884)
                self.assertEqual(calls[0],["mosquitto_passwd","-c","passwords","publisher"])
                self.assertEqual(calls[1],["mosquitto_passwd","passwords","subscriber"])
                self.assertEqual(calls[2],["mosquitto_passwd","passwords","analysis"])
                self.assertTrue((target/"access.acl").is_file())
                self.assertTrue((target/"mosquitto.conf").is_file())
                with self.assertRaises(FileExistsError):
                    lan_v09.setup("192.168.1.10",1884)

    def test_setup_failure_leaves_no_active_configuration(self):
        import subprocess
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder)/"runtime"/"lan_v09"
            with patch.object(lan_v09,"LAN_DIR",target), \
                 patch.object(lan_v09,"executable",side_effect=lambda name,directory:name), \
                 patch.object(lan_v09.socket,"socket"), \
                 patch.object(lan_v09.subprocess,"run",
                              side_effect=subprocess.CalledProcessError(1,"mosquitto_passwd")):
                with redirect_stdout(io.StringIO()):
                    with self.assertRaises(subprocess.CalledProcessError):
                        lan_v09.setup("192.168.1.10",1884)
            self.assertFalse(target.exists())
            self.assertEqual(list(target.parent.iterdir()),[])

    def test_start_verbose_is_opt_in(self):
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder)/"lan_v09"
            target.mkdir()
            for name in ("mosquitto.conf", "passwords", "access.acl"):
                (target/name).write_text("synthetic\n", encoding="ascii")
            calls=[]
            def fake_call(args,cwd):
                calls.append((args,cwd))
                return 0
            with patch.object(lan_v09,"LAN_DIR",target), \
                 patch.object(lan_v09,"executable",return_value="mosquitto"), \
                 patch.object(lan_v09.subprocess,"call",side_effect=fake_call):
                with redirect_stdout(io.StringIO()):
                    self.assertEqual(lan_v09.start(),0)
                    self.assertEqual(lan_v09.start(verbose=True),0)
            self.assertEqual(calls[0],(["mosquitto","-c","mosquitto.conf"],target))
            self.assertEqual(calls[1],(["mosquitto","-c","mosquitto.conf","-v"],target))

    def test_isolated_directory(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            path = run_folder("lan01", root)
            self.assertEqual(path, root/"runtime"/"lan_tests"/"lan01")
            self.assertFalse((path/"runtime"/"observations.db").exists())
            with self.assertRaises(FileExistsError):
                run_folder("lan01", root)
            for name in ("../x", "C:\\x", "a/b", "", "a"*41):
                with self.assertRaises(ValueError):
                    run_folder(name, root)


def make_rows():
    return [
        {"metric":"temperature","observed_at":"2014-02-13T00:00:00",
         "value":4.0,"quality_flag":"valid"},
        {"metric":"humidity","observed_at":"2014-02-13T00:00:00",
         "value":None,"quality_flag":"missing"},
        {"metric":"pressure","observed_at":"2014-02-13T00:00:00",
         "value":995.0,"quality_flag":"valid"},
    ]


def database(path, rows):
    with closing(sqlite3.connect(path)) as conn, conn:
        conn.execute("CREATE TABLE observations(metric TEXT, observed_at TEXT, value REAL, quality_flag TEXT)")
        conn.executemany("INSERT INTO observations VALUES(?,?,?,?)", [
            (r["metric"],r["observed_at"],r["value"],r["quality_flag"]) for r in rows])


class ReplayTests(unittest.TestCase):
    def test_exact_match_readonly(self):
        rows=make_rows()
        with tempfile.TemporaryDirectory() as d:
            db=Path(d)/"test.db"
            database(db,rows)
            before=hashlib.sha256(db.read_bytes()).hexdigest()
            result=inspect(db,expected_map(rows))
            self.assertTrue(result["passed"])
            self.assertEqual(result["stored"],3)
            self.assertEqual(result["missing_values"],1)
            self.assertEqual(before,hashlib.sha256(db.read_bytes()).hexdigest())

    def test_equal_count_wrong_values(self):
        rows=make_rows()
        changed=[dict(r) for r in rows]
        changed[0]["value"]=9
        changed[1]["quality_flag"]="valid"
        with tempfile.TemporaryDirectory() as d:
            db=Path(d)/"test.db"
            database(db,changed)
            result=inspect(db,expected_map(rows))
            self.assertFalse(result["passed"])
            self.assertEqual(result["mismatched_value_or_quality"],2)

    def test_missing_extra_duplicate(self):
        rows=make_rows()
        changed=[rows[0],rows[0],dict(rows[2],observed_at="2014-02-13T00:10:00")]
        with tempfile.TemporaryDirectory() as d:
            db=Path(d)/"test.db"
            database(db,changed)
            result=inspect(db,expected_map(rows))
            self.assertFalse(result["passed"])
            self.assertEqual(result["missing_keys"],2)
            self.assertEqual(result["unexpected_keys"],1)
            self.assertEqual(result["duplicate_keys"],1)

    def test_invalid_source_and_db(self):
        with self.assertRaises(ValueError):
            expected_map([])
        with self.assertRaises(ValueError):
            expected_map([make_rows()[0]]*2)
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(FileNotFoundError):
                inspect(Path(d)/"nonexistent.db",expected_map(make_rows()))
            self.assertFalse((Path(d)/"nonexistent.db").exists())


class ProbeTests(unittest.TestCase):
    def simulate(self, anonymous=False, delivery=True, failure_value=135):
        clients=[]
        passwords={r:"test-"+r for r in ROLES}
        class Fake:
            def __init__(self, host, port, role, password):
                self.role,self.password=role,password
                self.timeout=.002
                self.msg_event=threading.Event()
                self.closed=False
                clients.append(self)

            def connect(self):
                ok=(anonymous if self.role is None else passwords.get(self.role)==self.password)
                self.reason=SimpleNamespace(value=0 if ok else failure_value)
                return ok

            def subscribe(self,topic,payload):
                self.expected=(topic,payload)

            def publish(self,topic,payload):
                if delivery:
                    for c in clients:
                        if not c.closed and getattr(c,"expected",None)==(topic,payload):
                            c.msg_event.set()

            def close(self):
                self.closed=True
        with redirect_stdout(io.StringIO()):
            passed=check("192.168.1.10",1884,passwords,Fake)
        self.assertTrue(all(c.closed for c in clients))
        return passed

    def test_successful_probe(self):
        self.assertTrue(self.simulate())

    def test_anonymous_access_is_failure(self):
        self.assertFalse(self.simulate(anonymous=True))

    def test_no_delivery_is_failure(self):
        self.assertFalse(self.simulate(delivery=False))

    def test_non_auth_refusal_is_failure(self):
        self.assertFalse(self.simulate(failure_value=136))


if __name__=="__main__":
    unittest.main()
