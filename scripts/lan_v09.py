"""Authenticated, isolated Mosquitto LAN deployment. Never edits existing broker files."""
import argparse
import ipaddress
import os
from pathlib import Path
import shutil
import socket
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
LAN_DIR = ROOT / "runtime" / "lan_v09"
ROLES = ("publisher", "subscriber", "analysis")
PRIVATE_NETS = tuple(ipaddress.ip_network(x) for x in
                     ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16"))


def private_ip(value):
    ip = ipaddress.ip_address(value)
    if not isinstance(ip, ipaddress.IPv4Address) or not any(ip in n for n in PRIVATE_NETS):
        raise ValueError("请填写 Broker 主机实际分配的 RFC1918 局域网 IPv4 地址")
    return str(ip)


def valid_port(port):
    port = int(port)
    if not 1024 <= port <= 65535:
        raise ValueError("端口必须在 1024—65535 范围内")
    return port


def executable(name, directory=None):
    filename = name + (".exe" if os.name == "nt" else "")
    if directory:
        path = Path(directory).expanduser().resolve() / filename
        if path.is_file():
            return str(path)
        raise FileNotFoundError(path)
    path = shutil.which(filename)
    if path:
        return str(Path(path).resolve())
    if os.name == "nt":
        for variable in ("ProgramFiles", "ProgramFiles(x86)"):
            if os.environ.get(variable):
                path = Path(os.environ[variable]) / "mosquitto" / filename
                if path.is_file():
                    return str(path)
        for directory in (Path("D:/Mosquitto"), Path("C:/Mosquitto")):
            path = directory / filename
            if path.is_file():
                return str(path)
    raise FileNotFoundError(f"{filename} 未找到；使用 --mosquitto-dir 指定安装目录")


def config_text(host, port):
    return (
        "# v0.9 isolated trusted-LAN test listener; no TLS\n"
        f"listener {valid_port(port)} {private_ip(host)}\n"
        "protocol mqtt\n"
        "allow_anonymous false\n"
        "password_file passwords\n"
        "acl_file access.acl\n"
        "persistence false\n"
        "connection_messages true\n"
        "log_dest stdout\n"
        "log_type error\nlog_type warning\nlog_type notice\n"
    )


def acl_text():
    return (
        "# Three independent role accounts, plus a synthetic-only probe namespace.\n"
        "user publisher\n"
        "topic write iot/environment/temperature\n"
        "topic write iot/environment/humidity\n"
        "topic write iot/environment/pressure\n"
        "topic write iot/diagnostics/v09/+\n\n"
        "user subscriber\n"
        "topic read iot/environment/#\n"
        "topic read iot/diagnostics/v09/+\n\n"
        "user analysis\n"
        "topic read iot/environment/#\n"
        "topic read iot/diagnostics/v09/+\n"
    )


def setup(host, port, directory=None):
    host, port = private_ip(host), valid_port(port)
    if LAN_DIR.exists():
        raise FileExistsError(f"{LAN_DIR} 已存在；为防止覆盖密码，不自动重建")
    # Check that this IP actually belongs to the Broker host, without opening a listener.
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.bind((host, 0))
    passwd = executable("mosquitto_passwd", directory)
    executable("mosquitto", directory)
    LAN_DIR.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="lan_setup_", dir=LAN_DIR.parent) as temp:
        staging = Path(temp) / "instance"
        staging.mkdir()
        for i, role in enumerate(ROLES):
            print(f"\n请为 {role} 设置独立测试密码（输入不显示）", flush=True)
            args = [passwd] + (["-c"] if i == 0 else []) + ["passwords", role]
            subprocess.run(args, cwd=staging, check=True)
        if not (staging / "passwords").stat().st_size:
            raise ValueError("密码文件为空")
        (staging / "access.acl").write_text(acl_text(), encoding="ascii")
        (staging / "mosquitto.conf").write_text(config_text(host, port), encoding="ascii")
        staging.rename(LAN_DIR)
    print(f"\n已创建独立配置：{LAN_DIR}")
    print(f"Broker: {host}:{port}")
    print("密码散列文件仅保存在 runtime 中，不得提交 Git。")
    print("下一步：配置 Private/LocalSubnet 防火墙规则，再运行 start。")


def start(directory=None, verbose=False):
    for name in ("mosquitto.conf", "passwords", "access.acl"):
        if not (LAN_DIR / name).is_file():
            raise FileNotFoundError(f"缺少 {name}，请先 setup")
    broker = executable("mosquitto", directory)
    print("Starting isolated LAN Broker (Ctrl+C to stop).", flush=True)
    print((LAN_DIR / "mosquitto.conf").read_text(encoding="ascii"), flush=True)
    # Relative file paths in the configuration are resolved in this working directory.
    command = [broker, "-c", "mosquitto.conf"]
    if verbose:
        command.append("-v")
    return subprocess.call(command, cwd=LAN_DIR)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    commands = p.add_subparsers(dest="command", required=True)
    create = commands.add_parser("setup")
    create.add_argument("--bind", required=True)
    create.add_argument("--port", type=int, default=1884)
    create.add_argument("--mosquitto-dir")
    launch = commands.add_parser("start")
    launch.add_argument("--mosquitto-dir")
    launch.add_argument("--verbose", action="store_true",
                        help="log every MQTT packet; intended only for short diagnostics")
    a = p.parse_args()
    try:
        if a.command == "setup":
            setup(a.bind, a.port, a.mosquitto_dir)
            return 0
        return start(a.mosquitto_dir, a.verbose)
    except KeyboardInterrupt:
        print("\nStopped.")
        return 130
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        print("ERROR:", exc)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
