"""Owned subprocesses, loopback Broker config and bounded connectivity probes."""
from contextlib import contextmanager
from pathlib import Path
import os
import shutil
import socket
import subprocess
import sys

from release_v10.settings import launch_command, ROLES

def local_config(port):
    if type(port) is not int or not 1024<=port<=65535:
        raise ValueError("本机演示 Broker 端口须为 1024–65535")
    return (f"listener {port} 127.0.0.1\n"
            "protocol mqtt\nallow_anonymous true\npersistence false\n"
            "connection_messages true\nlog_dest stdout\n"
            "log_type error\nlog_type warning\nlog_type notice\n")

def find_mosquitto(root, settings):
    if settings.mosquitto_exe.strip():
        path=settings.resolve(root,settings.mosquitto_exe)
        if path.is_file():
            return path
        raise FileNotFoundError("指定的 Mosquitto 程序不存在：" + str(path))
    name="mosquitto.exe" if os.name=="nt" else "mosquitto"
    candidates=[root/"broker"/name]
    if os.name=="nt":
        candidates += [Path(os.environ[v])/"mosquitto"/name
                       for v in ("ProgramFiles","ProgramFiles(x86)") if os.environ.get(v)]
        candidates += [Path("D:/Mosquitto")/name,Path("C:/Mosquitto")/name]
    found=shutil.which(name)
    if found:
        candidates.append(Path(found))
    for path in candidates:
        if path.is_file():
            return path.resolve()
    raise FileNotFoundError("未找到 Mosquitto；请安装或在设置中选择 mosquitto.exe")

def tcp_probe(host,port,timeout=1.5):
    try:
        with socket.create_connection((host,port),timeout=timeout):
            return True,"TCP 可达（不代表 MQTT 认证成功）"
    except OSError as exc:
        return False,"TCP 不可达：" + str(exc)

def local_port_available(port):
    # A bind is a more reliable local conflict check than only a TCP connect.
    with socket.socket(socket.AF_INET,socket.SOCK_STREAM) as s:
        if os.name=="nt" and hasattr(socket,"SO_EXCLUSIVEADDRUSE"):
            s.setsockopt(socket.SOL_SOCKET,socket.SO_EXCLUSIVEADDRUSE,1)
        try:
            s.bind(("127.0.0.1",port))
            return True
        except OSError:
            return False

@contextmanager
def external_dll_search():
    # PyInstaller alters Windows DLL resolution. Restore normal lookup only
    # while starting the separately installed, external Mosquitto program.
    if os.name=="nt" and getattr(sys,"frozen",False):
        import ctypes
        kernel=ctypes.windll.kernel32
        kernel.SetDllDirectoryW(None)
        try:
            yield
        finally:
            kernel.SetDllDirectoryW(str(sys._MEIPASS))
    else:
        yield

class OwnedProcesses:
    def __init__(self,root):
        self.root=root
        self.children={}
        self.broker=None
        self.broker_log=None

    def active_clients(self):
        return [r for r,p in self.children.items() if p.poll() is None]

    def broker_running(self):
        return self.broker is not None and self.broker.poll() is None

    def launch(self,role):
        if role not in ROLES:
            raise ValueError("未知客户端")
        if role in self.active_clients():
            raise RuntimeError("该客户端已由启动器打开")
        env=os.environ.copy()
        if getattr(sys,"frozen",False):
            env["PYINSTALLER_RESET_ENVIRONMENT"]="1"
        self.children[role]=subprocess.Popen(launch_command(self.root,role),
                                             cwd=self.root,env=env)

    def start_broker(self,settings):
        if settings.host!="127.0.0.1" or settings.role_auth:
            raise ValueError("一键 Broker 仅用于匿名回环演示；认证局域网请使用 v0.9 部署")
        if self.broker_running():
            raise RuntimeError("本启动器的 Broker 已运行")
        config=local_config(settings.port)
        if not local_port_available(settings.port):
            raise RuntimeError("端口已占用，请核实已有服务；不会结束任何现有进程")
        exe=find_mosquitto(self.root,settings)
        folder=settings.work_path(self.root)/"runtime"/"broker_v10"
        folder.mkdir(parents=True,exist_ok=True)
        path=folder/"mosquitto.conf"
        path.write_text(config,encoding="ascii")
        self.broker_log=folder/"broker.log"
        env=os.environ.copy()
        # Remove bundled Qt/library search entries from an external process.
        if getattr(sys,"frozen",False):
            bundle=Path(sys._MEIPASS).resolve()
            def outside(part):
                if not part:
                    return False
                try:
                    return not Path(part).resolve().is_relative_to(bundle)
                except OSError:
                    return True
            env["PATH"]=os.pathsep.join(x for x in env.get("PATH","").split(os.pathsep) if outside(x))
            for key in ("QT_PLUGIN_PATH","QT_QPA_PLATFORM_PLUGIN_PATH"):
                env.pop(key,None)
        with self.broker_log.open("ab") as log, external_dll_search():
            self.broker=subprocess.Popen([str(exe),"-c",str(path),"-v"],
                                         cwd=folder,env=env,stdout=log,stderr=subprocess.STDOUT,
                                         creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
        return self.broker.pid

    def stop_broker(self):
        if self.active_clients():
            raise RuntimeError("请先关闭由启动器打开的客户端")
        p=self.broker
        if p is not None and p.poll() is None:
            p.terminate()
            try:
                p.wait(timeout=4)
            except subprocess.TimeoutExpired:
                p.kill()
                p.wait(timeout=4)
        self.broker=None
