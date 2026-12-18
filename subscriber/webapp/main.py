"""成员C 订阅端入口：python -m subscriber.webapp --demo

典型用法：
    本机完整演示（内置 Broker + 模拟发布器）：
        python -m subscriber.webapp --demo
    连接真实 Mosquitto（成员A 部署）：
        python -m subscriber.webapp --broker 192.168.1.10 --broker-port 1883
    回放本机完整课程数据（数据不进入仓库）：
        python -m subscriber.webapp --demo --sim replay --data-dir D:\\data\\raw
"""

from __future__ import annotations

import argparse
import json
import sys
import threading
import webbrowser
from pathlib import Path

from . import __version__
from .context import DEFAULT_TOPICS, AppContext, AppError, Settings, validate_topic_filter
from .paths import DEFAULT_DATA_DIR
from .server import serve


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="iot-subscriber",
        description="物联网期末项目·成员C 订阅端与实时可视化（MQTT 3.1.1 + SSE）",
    )
    parser.add_argument("--demo", action="store_true", help="启用内置演示 Broker 和模拟数据（无需 Mosquitto）")
    parser.add_argument("--broker", metavar="HOST", help="MQTT Broker 地址，默认 127.0.0.1")
    parser.add_argument("--broker-port", type=int, metavar="PORT", help="MQTT Broker 端口，默认 1883")
    parser.add_argument("--demo-port", type=int, help="内置演示 Broker 端口，默认 18883（被占用时自动顺延）")
    parser.add_argument("--topic", action="append", metavar="FILTER", help="订阅主题，可重复或用逗号分隔，默认 iot/environment/+")
    parser.add_argument("--qos", type=int, choices=(0, 1, 2), help="订阅 QoS，默认 1")
    parser.add_argument("--client-id", help="MQTT Client ID，默认自动生成 iot-sub-xxxxxxxx")
    parser.add_argument("--username", help="MQTT 用户名（可选）")
    parser.add_argument("--password", help="MQTT 密码（可选）")
    parser.add_argument("--keepalive", type=int, help="MQTT Keepalive 秒数，默认 30")
    parser.add_argument("--http-host", help="网页监听地址，默认 127.0.0.1；局域网演示用 0.0.0.0")
    parser.add_argument("--http-port", type=int, help="网页端口，默认 8788")
    parser.add_argument("--sim", choices=("off", "synthetic", "replay"), help="模拟发布器模式，默认演示模式 synthetic、真实模式 off")
    parser.add_argument("--speed", type=float, help="replay 回放倍速（模拟秒/真秒），默认 900")
    parser.add_argument("--interval-ms", type=int, help="synthetic 发布间隔毫秒，默认 2000")
    parser.add_argument("--data-dir", metavar="DIR", help="replay 数据目录（含 temperature/humidity/pressure.txt），默认仓库 data/sample/mqtt_v03")
    parser.add_argument("--allow-simulator", action="store_true", help="连接真实 Broker 时也允许启动模拟发布器")
    parser.add_argument("--config", metavar="FILE", help="从 JSON 配置文件读取默认值")
    parser.add_argument("--no-browser", action="store_true", help="启动后不自动打开浏览器")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    return parser


def load_config(path: str | None) -> dict:
    if not path:
        return {}
    file_path = Path(path).expanduser()
    if not file_path.is_absolute():
        file_path = Path.cwd() / file_path
    if not file_path.exists():
        raise AppError(f"配置文件不存在：{file_path}")
    try:
        data = json.loads(file_path.read_text(encoding="utf-8-sig"))
    except json.JSONDecodeError as exc:
        raise AppError(f"配置文件不是合法 JSON：{exc}") from None
    if not isinstance(data, dict):
        raise AppError("配置文件根节点必须是 JSON 对象")
    return data


def build_settings(args: argparse.Namespace) -> Settings:
    cfg = load_config(args.config)
    sim_cfg = cfg.get("simulator") if isinstance(cfg.get("simulator"), dict) else {}
    settings = Settings()
    settings.demo = bool(args.demo or cfg.get("demo", False))
    settings.broker_host = args.broker or cfg.get("broker_host") or Settings.broker_host
    settings.broker_port = int(args.broker_port or cfg.get("broker_port") or Settings.broker_port)
    settings.demo_port = int(args.demo_port or cfg.get("demo_port") or Settings.demo_port)
    settings.http_host = args.http_host or cfg.get("http_host") or Settings.http_host
    settings.http_port = int(args.http_port or cfg.get("http_port") or Settings.http_port)
    settings.client_id = args.client_id or cfg.get("client_id") or ""
    settings.keepalive = int(args.keepalive or cfg.get("keepalive") or Settings.keepalive)
    settings.username = args.username or cfg.get("username") or None
    settings.password = args.password or cfg.get("password") or None
    settings.max_points = int(cfg.get("max_points") or Settings.max_points)
    settings.allow_simulator = bool(args.allow_simulator or cfg.get("allow_simulator", False))
    settings.open_browser = not (args.no_browser or cfg.get("no_browser", False))

    qos = args.qos if args.qos is not None else int(cfg.get("qos") or 1)
    raw_topics = args.topic if args.topic else cfg.get("topics") or DEFAULT_TOPICS
    settings.topics = _parse_topics(raw_topics, qos)

    sim_mode = args.sim or sim_cfg.get("mode") or ("synthetic" if settings.demo else "off")
    settings.simulator = str(sim_mode)
    settings.sim_speed = float(args.speed or sim_cfg.get("speed") or 900)
    settings.sim_interval_ms = int(args.interval_ms or sim_cfg.get("interval_ms") or 2000)
    settings.data_dir = args.data_dir or cfg.get("data_dir") or ""
    if settings.simulator != "off" and not settings.demo:
        # 命令行/配置显式要求模拟数据时，视为已授权
        settings.allow_simulator = True

    if settings.broker_port < 1 or settings.broker_port > 65535:
        raise AppError("Broker 端口必须在 1~65535 之间")
    if settings.http_port < 1 or settings.http_port > 65535:
        raise AppError("网页端口必须在 1~65535 之间")
    if settings.simulator == "replay":
        data_dir = Path(settings.data_dir).expanduser() if settings.data_dir else DEFAULT_DATA_DIR
        if not (data_dir / "temperature.txt").exists():
            raise AppError(f"回放模式缺少历史数据：{data_dir}")
    return settings


def _parse_topics(raw, default_qos: int) -> list[dict]:
    if isinstance(raw, str):
        raw = [part for part in raw.split(",") if part.strip()]
    if not isinstance(raw, list):
        raise AppError("topics 必须是数组")
    result: list[dict] = []
    for item in raw:
        if isinstance(item, str):
            topic, qos = item, default_qos
        elif isinstance(item, dict):
            topic = str(item.get("topic", ""))
            qos = item.get("qos", default_qos)
        else:
            continue
        topic = validate_topic_filter(topic)
        try:
            qos = int(qos)
        except (TypeError, ValueError):
            raise AppError(f"主题 {topic} 的 QoS 无效") from None
        if qos not in (0, 1, 2):
            raise AppError(f"主题 {topic} 的 QoS 必须是 0/1/2")
        existing = next((entry for entry in result if entry["topic"] == topic), None)
        if existing:
            existing["qos"] = qos
        else:
            result.append({"topic": topic, "qos": qos})
    if not result:
        raise AppError("至少需要一个订阅主题")
    return result


def _print_banner(ctx: AppContext) -> str:
    settings = ctx.settings
    host, port = settings.http_host, settings.http_port
    if host in ("0.0.0.0", "::"):
        display_host = "127.0.0.1"
    else:
        display_host = host
    url = f"http://{display_host}:{port}/"
    sub_text = ", ".join(item["topic"] + f" (QoS {item['qos']})" for item in settings.topics)
    lines = [
        "",
        "=" * 62,
        "  物联网期末项目 · 成员C 订阅端与实时可视化",
        "=" * 62,
        f"  运行模式    : {'演示模式（内置 Broker）' if ctx.mode == 'demo' else '连接真实 Broker'}",
        f"  MQTT Broker : {settings.broker_host}:{settings.broker_port}",
        f"  订阅主题    : {sub_text}",
        f"  模拟发布器  : {settings.simulator}",
        f"  本机访问    : {url}",
    ]
    if host in ("0.0.0.0", "::"):
        lines.append(f"  局域网访问  : http://<本机局域网 IP>:{port}/")
    if settings.demo or settings.simulator != "off":
        lines.append("  注意        : 当前数据来自模拟发布器，界面上会标注“模拟数据”。")
    lines.append("  停止服务    : Ctrl+C")
    lines.append("=" * 62)
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:  # noqa: BLE001
            pass
    args = build_parser().parse_args(argv)
    try:
        settings = build_settings(args)
    except AppError as exc:
        print(f"参数错误：{exc}", file=sys.stderr)
        return 2

    ctx = AppContext(settings)
    try:
        ctx.start()
    except AppError as exc:
        print(f"启动失败：{exc}", file=sys.stderr)
        ctx.shutdown()
        return 1
    except Exception as exc:  # noqa: BLE001
        print(f"启动失败（未预期错误）：{exc}", file=sys.stderr)
        ctx.shutdown()
        return 1

    try:
        server = serve(ctx)
    except OSError as exc:
        print(f"网页端口 {settings.http_port} 启动失败：{exc}", file=sys.stderr)
        print("可以换一个端口，例如 --http-port 8789", file=sys.stderr)
        ctx.shutdown()
        return 1

    banner = _print_banner(ctx)
    print(banner)
    url = f"http://{'127.0.0.1' if settings.http_host in ('0.0.0.0', '::') else settings.http_host}:{settings.http_port}/"
    if settings.open_browser:
        threading.Timer(0.8, lambda: _open_browser(url)).start()

    try:
        server.serve_forever(poll_interval=0.5)
    except KeyboardInterrupt:
        print("\n收到 Ctrl+C，正在停止订阅服务…")
    finally:
        server.server_close()
        ctx.shutdown()
        print("订阅端已停止。")
    return 0


def _open_browser(url: str) -> None:
    try:
        webbrowser.open(url)
    except Exception:  # noqa: BLE001
        pass


if __name__ == "__main__":
    raise SystemExit(main())
