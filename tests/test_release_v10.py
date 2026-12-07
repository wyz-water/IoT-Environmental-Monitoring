"""Offline tests for release configuration, local process isolation and staging."""
import ast
from pathlib import Path
import json
import tempfile
import unittest
from unittest.mock import patch,Mock

from release_v10.settings import Settings,load,save,settings_path,launch_command,role_from_args
from release_v10.processes import local_config,OwnedProcesses,find_mosquitto,tcp_probe
from scripts.build_release_v10 import APP_NAMES,REQUIRED_ASSETS,prepare_distribution,pyinstaller_command

class SettingsTests(unittest.TestCase):
    def test_default_and_round_trip(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            self.assertEqual(load(root),Settings())
            cfg=Settings("192.168.1.10",1884,True,"runtime/demo","data/sample","")
            self.assertEqual(save(root,cfg),settings_path(root))
            self.assertEqual(load(root),cfg)
            self.assertEqual(cfg.username("analysis"),"analysis")
            self.assertEqual(Settings().username("publisher"),"")
            self.assertEqual(cfg.work_path(root),(root/"runtime/demo").resolve())
            self.assertEqual(cfg.data_path(root),(root/"data/sample").resolve())

    def test_invalid_configuration_not_overwritten(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            p=settings_path(root)
            p.parent.mkdir()
            p.write_text('{"password":"do-not-save"}',encoding="utf-8")
            with self.assertRaises(TypeError):
                load(root)
            self.assertIn("password",p.read_text())

    def test_validation(self):
        for cfg in (Settings("http://example.com"),Settings("1.2.3.4\n"),
                    Settings(port=0),Settings(port=True),Settings(role_auth="true"),
                    Settings(workspace=""),Settings(data_dir="a\x00b")):
            with self.assertRaises(ValueError):
                cfg.validate()

    def test_role_dispatch(self):
        for name in APP_NAMES:
            self.assertEqual(role_from_args(None,name),Path(name).stem.lower())
        self.assertEqual(role_from_args("analysis","python.exe"),"analysis")
        self.assertEqual(role_from_args(None,"python.exe"),"launcher")
        with self.assertRaises(ValueError):
            role_from_args("unknown","python.exe")

    def test_source_and_frozen_launch_commands(self):
        r=Path("/project")
        self.assertEqual(launch_command(r,"publisher",False,"python"),
                         ["python","-m","release_v10.entry","--role","publisher"])
        self.assertEqual(launch_command(r,"analysis",True),[str(r/"Analysis.exe")])

class ProcessTests(unittest.TestCase):
    def test_broker_configuration(self):
        conf=local_config(1883)
        self.assertIn("listener 1883 127.0.0.1",conf)
        self.assertNotIn("0.0.0.0",conf)
        self.assertIn("persistence false",conf)
        for port in (0,1023,65536,True):
            with self.assertRaises(ValueError):
                local_config(port)

    def test_local_only_and_busy_port(self):
        p=OwnedProcesses(Path("."))
        for cfg in (Settings(host="192.168.1.1"),Settings(role_auth=True)):
            with self.assertRaises(ValueError):
                p.start_broker(cfg)
        with patch("release_v10.processes.local_port_available",return_value=False), \
             patch("release_v10.processes.subprocess.Popen") as spawn:
            with self.assertRaises(RuntimeError):
                p.start_broker(Settings())
            spawn.assert_not_called()

    def test_owned_broker_and_clients(self):
        with tempfile.TemporaryDirectory() as d:
            r=Path(d)
            exe=r/"mosquitto.exe"
            exe.write_bytes(b"mock binary")
            broker=Mock()
            broker.poll.return_value=None
            broker.pid=42
            p=OwnedProcesses(r)
            with patch("release_v10.processes.local_port_available",return_value=True), \
                 patch("release_v10.processes.subprocess.Popen",return_value=broker) as spawn:
                self.assertEqual(p.start_broker(Settings(mosquitto_exe=str(exe))),42)
                self.assertIn("127.0.0.1",(r/"runtime/broker_v10/mosquitto.conf").read_text())
                self.assertEqual(spawn.call_args.args[0][0],str(exe))
            child=Mock()
            child.poll.return_value=None
            p.children["analysis"]=child
            with self.assertRaises(RuntimeError):
                p.stop_broker()
            broker.terminate.assert_not_called()
            child.poll.return_value=0
            p.stop_broker()
            broker.terminate.assert_called_once()
            child.terminate.assert_not_called()

    def test_client_duplicate_launch(self):
        p=OwnedProcesses(Path("."))
        child=Mock()
        child.poll.return_value=None
        with patch("release_v10.processes.subprocess.Popen",return_value=child) as spawn:
            p.launch("publisher")
            with self.assertRaises(RuntimeError):
                p.launch("publisher")
            spawn.assert_called_once()

    def test_configured_mosquitto_path(self):
        with tempfile.TemporaryDirectory() as d:
            r=Path(d)
            with self.assertRaises(FileNotFoundError):
                find_mosquitto(r,Settings(mosquitto_exe="not-present.exe"))
            exe=r/"mosquitto.exe"
            exe.touch()
            self.assertEqual(find_mosquitto(r,Settings(mosquitto_exe="mosquitto.exe")),exe.resolve())

    def test_tcp_probe_is_bounded_and_not_authentication(self):
        with patch("release_v10.processes.socket.create_connection") as conn:
            ok,text=tcp_probe("localhost",1883,1)
            self.assertTrue(ok)
            self.assertIn("不代表 MQTT",text)
            conn.assert_called_once_with(("localhost",1883),timeout=1)
        with patch("release_v10.processes.socket.create_connection",side_effect=OSError("offline")):
            self.assertFalse(tcp_probe("localhost",1883)[0])

class PackagingTests(unittest.TestCase):
    def test_shared_dependency_build_command(self):
        command=pyinstaller_command(Path("/src"),Path("/stage"),"python")
        self.assertIn("--onedir",command)
        self.assertIn("--windowed",command)
        self.assertNotIn("--onefile",command)
        self.assertEqual(command[command.index("--contents-directory")+1],"_internal")

    def test_staging_excludes_private_files_and_preserves_aliases(self):
        with tempfile.TemporaryDirectory() as d:
            r=Path(d)/"src"
            b=Path(d)/"bundle"
            r.mkdir()
            b.mkdir()
            (b/"_internal").mkdir()
            (b/"IoTMonitor.exe").write_bytes(b"simulated frozen binary")
            for name in REQUIRED_ASSETS+("runtime/private.db","runtime/app_v10.json",
                                         "data/raw/temperature.txt","results/private.csv",
                                         "broker/passwords"):
                p=r/name
                p.parent.mkdir(parents=True,exist_ok=True)
                p.write_bytes(b"fixture")
            prepare_distribution(b,r,{"version":"test"})
            self.assertTrue(all((b/n).read_bytes()==b"simulated frozen binary" for n in APP_NAMES))
            self.assertFalse((b/"IoTMonitor.exe").exists())
            self.assertTrue((b/"Readme.txt").exists())
            self.assertTrue((b/"data/raw/README.txt").exists())
            for name in ("runtime/private.db","runtime/app_v10.json","data/raw/temperature.txt",
                         "results/private.csv","broker/passwords"):
                self.assertFalse((b/name).exists(),name)
            info=json.loads((b/"BUILD_INFO.json").read_text())
            self.assertEqual(len(set(info["executables_sha256"].values())),1)

    def test_no_native_method_shadowing_in_launcher(self):
        root=Path(__file__).resolve().parents[1]
        tree=ast.parse((root/"release_v10/launcher.py").read_text(encoding="utf-8"))
        attrs={n.attr for n in ast.walk(tree) if isinstance(n,ast.Attribute)
               and isinstance(n.value,ast.Name) and n.value.id=="self" and isinstance(n.ctx,ast.Store)}
        self.assertFalse(attrs & {"metric","connect","disconnect","event","paintEngine","window",
                                  "layout","width","height","parent","children","font","style","close"})

    def test_sample_dataset_shape(self):
        root=Path(__file__).resolve().parents[1]
        records=[]
        for m in ("temperature","humidity","pressure"):
            lines=(root/"data/sample/release_v10"/(m+".txt")).read_text().splitlines()
            self.assertEqual(len(lines),6)
            records.extend(v for line in lines for v in json.loads(line).values())
        self.assertEqual(len(records),18)
        self.assertEqual(records.count(""),2)

if __name__=="__main__":
    unittest.main()
