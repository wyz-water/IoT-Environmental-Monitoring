"""订阅端 HTTP 服务：静态页面 + JSON API + SSE 实时推送（仅标准库）。"""

from __future__ import annotations

import json
import queue
import time
import traceback
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import unquote, urlsplit

from . import __version__
from .context import AppContext, AppError
from .paths import WEB_ROOT
MAX_BODY = 256 * 1024

STATIC_FILES = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/index.html": ("index.html", "text/html; charset=utf-8"),
    "/app.js": ("app.js", "text/javascript; charset=utf-8"),
    "/style.css": ("style.css", "text/css; charset=utf-8"),
    "/favicon.svg": ("favicon.svg", "image/svg+xml"),
}


class DashboardServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, address: tuple[str, int], context: AppContext) -> None:
        super().__init__(address, DashboardHandler)
        self.context = context


class DashboardHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version = f"IoTSubscriber/{__version__}"

    # 不把每个请求打到控制台，避免 SSE 重连刷屏
    def log_message(self, fmt: str, *args) -> None:  # noqa: A003
        pass

    # ---------- 路由 ----------

    def do_GET(self) -> None:  # noqa: N802
        try:
            path = unquote(urlsplit(self.path).path)
            if path == "/api/snapshot":
                self._json(self.server.context.snapshot())
            elif path == "/api/health":
                ctx = self.server.context
                self._json(
                    {
                        "ok": True,
                        "service": "iot-subscriber",
                        "version": __version__,
                        "mode": ctx.mode,
                        "time": int(time.time() * 1000),
                    }
                )
            elif path == "/api/stats":
                self._json(self.server.context.stats_payload())
            elif path == "/api/export.csv":
                self._csv()
            elif path == "/api/stream":
                self._stream()
            else:
                self._static(path)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            pass
        except Exception as exc:  # noqa: BLE001
            traceback.print_exc()
            self._json({"ok": False, "error": f"服务器内部错误：{exc}"}, status=500)

    def do_POST(self) -> None:  # noqa: N802
        try:
            path = unquote(urlsplit(self.path).path)
            body = self._read_json()
            ctx = self.server.context
            if path == "/api/connect":
                data = ctx.connect(
                    host=body.get("host"),
                    port=body.get("port"),
                    topics=body.get("topics"),
                )
                self._json({"ok": True, "data": data, "snapshot": ctx.snapshot()})
            elif path == "/api/subscribe":
                result = ctx.subscribe(body.get("topic", ""), body.get("qos", 1))
                self._json({"ok": True, "data": result})
            elif path == "/api/unsubscribe":
                result = ctx.unsubscribe(body.get("topic", ""))
                self._json({"ok": True, "data": result})
            elif path == "/api/simulator":
                result = ctx.start_simulator(
                    body.get("mode", "off"),
                    speed=body.get("speed"),
                    interval_ms=body.get("interval_ms"),
                )
                self._json({"ok": True, "data": result})
            elif path == "/api/clear":
                ctx.clear()
                self._json({"ok": True})
            else:
                self._json({"ok": False, "error": "接口不存在"}, status=404)
        except AppError as exc:
            self._json({"ok": False, "error": str(exc)}, status=400)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            pass
        except Exception as exc:  # noqa: BLE001
            traceback.print_exc()
            self._json({"ok": False, "error": f"服务器内部错误：{exc}"}, status=500)

    # ---------- 响应工具 ----------

    def _json(self, data, status: int = 200) -> None:
        payload = json.dumps(data, ensure_ascii=False, separators=(",", ":"), default=str).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(payload)

    def _csv(self) -> None:
        text = self.server.context.store.csv_text()
        payload = text.encode("utf-8")
        stamp = time.strftime("%Y%m%d-%H%M%S")
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", "text/csv; charset=utf-8")
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Content-Disposition", f'attachment; filename="iot-data-{stamp}.csv"')
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(payload)

    def _static(self, path: str) -> None:
        entry = STATIC_FILES.get(path)
        if not entry:
            self._json({"ok": False, "error": "页面不存在"}, status=404)
            return
        filename, content_type = entry
        file_path = WEB_ROOT / filename
        if not file_path.exists():
            self._json({"ok": False, "error": f"缺少静态文件 {filename}"}, status=404)
            return
        payload = file_path.read_bytes()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Cache-Control", "no-cache")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(payload)

    def _read_json(self) -> dict:
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            raise AppError("请求体长度无效") from None
        if length <= 0:
            return {}
        if length > MAX_BODY:
            raise AppError("请求体过大")
        raw = self.rfile.read(length)
        try:
            data = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            raise AppError("请求体不是合法的 JSON") from None
        if not isinstance(data, dict):
            raise AppError("请求体必须是 JSON 对象")
        return data

    # ---------- SSE ----------

    def _stream(self) -> None:
        ctx = self.server.context
        q = ctx.hub.subscribe()
        self.close_connection = True
        try:
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "text/event-stream; charset=utf-8")
            self.send_header("Cache-Control", "no-cache, no-transform")
            self.send_header("Connection", "close")
            self.send_header("X-Accel-Buffering", "no")
            self.end_headers()
            self._sse("snapshot", ctx.snapshot())
            last_stats = time.time()
            last_ping = time.time()
            while True:
                try:
                    item = q.get(timeout=1.0)
                except queue.Empty:
                    item = None
                if item is not None:
                    self._sse(item["event"], item["data"])
                now = time.time()
                if now - last_stats >= 2.0:
                    self._sse("stats", ctx.stats_payload())
                    last_stats = now
                if now - last_ping >= 15.0:
                    self.wfile.write(b": keep-alive\n\n")
                    self.wfile.flush()
                    last_ping = now
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, OSError):
            pass
        finally:
            ctx.hub.unsubscribe(q)

    def _sse(self, event: str, data) -> None:
        body = json.dumps(data, ensure_ascii=False, separators=(",", ":"), default=str)
        chunk = f"event: {event}\ndata: {body}\n\n".encode("utf-8")
        self.wfile.write(chunk)
        self.wfile.flush()


def serve(context: AppContext) -> DashboardServer:
    server = DashboardServer((context.settings.http_host, context.settings.http_port), context)
    return server
