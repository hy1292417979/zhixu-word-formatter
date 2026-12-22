"""纸序 · Local browser-based Word formatter."""

import argparse
import contextlib
import http.client
import json
import mimetypes
import os
import sys
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlsplit
from zipfile import BadZipFile

from wordfmt import analyze_document, editor_presets, format_document
from mx_update import launch_update


BASE = Path(__file__).resolve().parent
WEB_DIR = BASE / "web"
DOCX_TYPE = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
APP_ID = "zhixu.word-format.v2.2"
LOOPBACK = "127.0.0.1"
DEFAULT_PORT = 19263
MAX_UPLOAD = 64 * 1024 * 1024
MAX_OPTIONS = 256 * 1024
MAX_IDLE_SECONDS = 30 * 60


def open_update(action):
    version = APP_ID.rsplit(".v", 1)[1] + ".0"
    launch_update(action, "zhixu-word", "portable" if getattr(sys, "frozen", False) else "source", version)


class LocalServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = False

    def __init__(self, address):
        super().__init__(address, RequestHandler)
        self.last_activity = time.monotonic()
        self.jobs = threading.BoundedSemaphore(2)


class RequestHandler(BaseHTTPRequestHandler):
    server_version = "Zhixu/1"
    timeout = 90

    def log_message(self, *args):
        pass

    def send_content(self, code, data, content_type, attachment=False):
        try:
            self.send_response(code)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("Content-Security-Policy",
                             "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
                             "img-src 'self' data: blob:; connect-src 'self'; font-src 'self'; "
                             "object-src 'none'; base-uri 'none'; frame-ancestors 'none'")
            if attachment:
                self.send_header("Content-Disposition", 'attachment; filename="formatted.docx"')
            self.end_headers()
            self.wfile.write(data)
        except (ConnectionError, TimeoutError):
            pass

    def send_json(self, code, value):
        body = json.dumps(value, ensure_ascii=False, allow_nan=False).encode("utf-8")
        self.send_content(code, body, "application/json; charset=utf-8")

    def local_request(self):
        port = self.server.server_port
        hosts = {f"{LOOPBACK}:{port}", f"localhost:{port}"}
        if self.headers.get("Host", "").lower() not in hosts:
            self.send_json(403, {"error": "请从纸序的本机窗口打开。"})
            return False
        origin = self.headers.get("Origin")
        if origin and origin.lower() not in {f"http://{host}" for host in hosts}:
            self.send_json(403, {"error": "请从纸序的本机窗口打开。"})
            return False
        self.server.last_activity = time.monotonic()
        return True

    def do_GET(self):
        if not self.local_request():
            return
        route = unquote(urlsplit(self.path).path)
        if route == "/api/health":
            self.send_json(200, {"app": APP_ID, "status": "ok"})
            return
        if route == "/api/presets":
            self.send_json(200, editor_presets())
            return
        if route == "/api/sample":
            path = BASE / "assets" / "sample.docx"
            mime = DOCX_TYPE
        else:
            relative = "index.html" if route == "/" else route.lstrip("/")
            path = (WEB_DIR / relative).resolve()
            if not path.is_relative_to(WEB_DIR) or not path.is_file():
                self.send_json(404, {"error": "未找到该资源。"})
                return
            mime = {".js": "application/javascript", ".css": "text/css",
                    ".html": "text/html", ".svg": "image/svg+xml"}.get(path.suffix)
            mime = mime or mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        try:
            content = path.read_bytes()
        except OSError:
            self.send_json(404, {"error": "未找到该资源。"})
            return
        self.send_content(200, content, mime)

    def do_POST(self):
        if not self.local_request():
            return
        route = urlsplit(self.path).path
        if route not in ("/api/analyze", "/api/format"):
            if route == "/api/update-settings" and self.headers.get("X-Zhixu-Action") == "update":
                try:
                    open_update("settings")
                    self.send_json(200, {"ok": True})
                except OSError as exc:
                    self.send_json(503, {"error": str(exc)})
                return
            self.send_json(404, {"error": "未找到该操作。"})
            return
        try:
            size = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            size = 0
        job_body = route == "/api/format" and self.headers.get_content_type() == "application/vnd.zhixu.format-job"
        limit = MAX_UPLOAD + MAX_OPTIONS + 1 if job_body else MAX_UPLOAD
        if not 0 < size <= limit:
            self.send_json(413 if size > MAX_UPLOAD else 400,
                           {"error": "请选择 64 MB 以内的非空 .docx 文件。"})
            return
        if not self.server.jobs.acquire(blocking=False):
            self.send_json(429, {"error": "正在处理其他文档，请稍后重试。"})
            return
        try:
            data = self.rfile.read(size)
            if len(data) != size:
                raise ValueError("文档传输中断，请重新选择文件。")
            if route == "/api/analyze":
                self.send_json(200, analyze_document(data))
            else:
                if job_body:
                    split = data.find(b"\n", 0, MAX_OPTIONS + 1)
                    if split < 0 or not 0 < len(data) - split - 1 <= MAX_UPLOAD:
                        raise ValueError("文件或排版设置超过大小限制。")
                    options = json.loads(data[:split].decode("utf-8"))
                    data = data[split + 1:]
                else:
                    options = json.loads(unquote(self.headers.get("X-Format-Options", "{}")))
                if not isinstance(options, dict):
                    raise ValueError("排版选项无效，请重新选择预设。")
                docx, _ = format_document(data, options)
                self.send_content(200, docx, DOCX_TYPE, attachment=True)
        except json.JSONDecodeError:
            self.send_json(400, {"error": "排版选项无效，请重新选择预设。"})
        except (BadZipFile, EOFError):
            self.send_json(422, {"error": "无法读取文档，请用 Word 或 WPS 另存为 .docx 后重试。"})
        except ValueError as exc:
            self.send_json(422, {"error": str(exc)})
        except (ConnectionError, TimeoutError):
            return
        except Exception:
            self.send_json(500, {"error": "文档处理失败，请用 Word 或 WPS 另存为 .docx 后重试。"})
        finally:
            self.server.jobs.release()
            self.server.last_activity = time.monotonic()


def running_copy(port):
    conn = http.client.HTTPConnection(LOOPBACK, port, timeout=1)
    try:
        conn.request("GET", "/api/health")
        response = conn.getresponse()
        return response.status == 200 and json.loads(response.read(512)).get("app") == APP_ID
    except (OSError, ValueError, AttributeError, http.client.HTTPException):
        return False
    finally:
        conn.close()


def open_workspace(url):
    if os.name == "nt":
        os.startfile(url)
    else:
        webbrowser.open(url)


def run():
    parser = argparse.ArgumentParser(description="纸序 Word 排版工具")
    parser.add_argument("--port", type=int, help="指定本机端口")
    parser.add_argument("--serve", action="store_true", help="仅启动服务，用于预览或测试")
    parser.add_argument("--no-open", action="store_true", help="启动排版工具并自行打开本机网址")
    args = parser.parse_args()
    ports = (args.port,) if args.port is not None else range(DEFAULT_PORT, DEFAULT_PORT + 20)
    for port in ports:
        try:
            server = LocalServer((LOOPBACK, port))
        except OSError:
            if running_copy(port):
                if not args.serve and not args.no_open:
                    open_workspace(f"http://{LOOPBACK}:{port}/")
                return
            continue
        break
    else:
        raise RuntimeError("本机端口已被占用，请稍后再试。")

    with server:
        url = f"http://{LOOPBACK}:{server.server_port}/"
        if sys.stdout:
            print(url, flush=True)
        if args.serve:
            server.serve_forever()
        else:
            if not args.no_open:
                open_update("auto")
                open_workspace(url)
            server.timeout = 5
            while time.monotonic() - server.last_activity < MAX_IDLE_SECONDS:
                server.handle_request()


if __name__ == "__main__":
    try:
        with contextlib.suppress(KeyboardInterrupt):
            run()
    except Exception as exc:
        if os.name == "nt" and getattr(sys, "frozen", False):
            import ctypes
            ctypes.windll.user32.MessageBoxW(None, str(exc), "纸序", 0x10)
        else:
            raise
