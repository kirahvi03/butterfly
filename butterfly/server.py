"""Small local-only HTTP adapter; core model and store have no HTTP dependency."""
from __future__ import annotations

import argparse
from dataclasses import replace
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import threading
import traceback
from urllib.parse import urlsplit, unquote

from .model import Config, experiment
from .store import ROOT, Store, dump


class Server(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, port=8765, database=None):
        self.store = Store(database or ROOT / "runtime/butterfly.sqlite3")
        self.compute_lock = threading.Lock()
        super().__init__(("127.0.0.1", port), Handler)


class Handler(BaseHTTPRequestHandler):
    server_version = "Butterfly/0.1"

    def send_bytes(self, data, content_type, status=200):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Security-Policy", "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'")
        self.end_headers()
        self.wfile.write(data)

    def json(self, data, status=200):
        self.send_bytes(dump(data).encode("utf-8"), "application/json; charset=utf-8", status)

    def allowed(self):
        port = self.server.server_address[1]
        hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}
        if self.headers.get("Host") not in hosts:
            self.json({"error": "仅允许本机访问"}, 403)
            return False
        origin = self.headers.get("Origin")
        if origin and origin not in {"http://" + h for h in hosts}:
            self.json({"error": "跨来源请求被拒绝"}, 403)
            return False
        return True

    def do_GET(self):
        if not self.allowed():
            return
        path = urlsplit(self.path).path
        try:
            if path == "/api/catalogue":
                return self.json(self.server.store.catalogue())
            if path == "/api/runs":
                return self.json(self.server.store.history())
            if path.startswith("/api/runs/"):
                return self.json(self.server.store.get_run(path.rsplit("/", 1)[-1]))
            if path.startswith("/api/"):
                return self.json({"error": "接口不存在"}, 404)
            if path == "/favicon.ico":
                return self.send_bytes(b"", "image/x-icon", 204)
            relative = "index.html" if path == "/" else unquote(path).lstrip("/")
            root = (ROOT / "web").resolve()
            file = (root / relative).resolve()
            if not file.is_relative_to(root) or not file.is_file():
                return self.json({"error": "文件不存在"}, 404)
            types = {".html": "text/html", ".css": "text/css", ".js": "text/javascript"}
            return self.send_bytes(file.read_bytes(), types.get(file.suffix, "application/octet-stream") + "; charset=utf-8")
        except KeyError as e:
            self.json({"error": str(e)}, 404)

    def do_POST(self):
        if not self.allowed():
            return
        if self.headers.get("Content-Type", "").split(";")[0] != "application/json":
            return self.json({"error": "请使用 application/json"}, 415)
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= 2_000_000:
                return self.json({"error": "请求体需要在 1 字节至 2 MB 之间"}, 413)
            def invalid_constant(value):
                raise ValueError("不接受非有限数值: " + value)
            payload = json.loads(self.rfile.read(size).decode("utf-8"), parse_constant=invalid_constant)
            path = urlsplit(self.path).path
            if path == "/api/runs":
                if not self.server.compute_lock.acquire(blocking=False):
                    return self.json({"error": "已有实验正在计算，请稍后重试"}, 409)
                try:
                    return self.json(self.server.store.run(payload), 201)
                finally:
                    self.server.compute_lock.release()
            if path == "/api/objections":
                return self.json(self.server.store.add_objection(payload), 201)
            if path == "/api/observations":
                if not isinstance(payload, dict) or set(payload) != {"csv"}:
                    raise ValueError("请求需要 csv 文本")
                return self.json(self.server.store.import_observations(payload["csv"]), 201)
            if path == "/api/sensitivity":
                if not isinstance(payload, dict) or set(payload) != {"run_id", "parameter"}:
                    raise ValueError("需要 run_id 与 parameter")
                if not isinstance(payload["run_id"], str) or not isinstance(payload["parameter"], str):
                    raise ValueError("run_id 与 parameter 需要字符串")
                run = self.server.store.get_run(payload["run_id"])
                if run["model_id"] != self.server.store.model_id:
                    raise ValueError("该实验使用旧模型，需在当前模型重新运行后进行敏感性分析")
                parameter = payload["parameter"]
                if parameter not in ("service_seconds", "walking_speed", "queue_weight"):
                    raise ValueError("不支持的敏感性参数")
                config = Config.parse(run["config"])
                if not self.server.compute_lock.acquire(blocking=False):
                    return self.json({"error": "已有实验正在计算"}, 409)
                try:
                    rows = []
                    bounds = {"service_seconds": (15, 120), "walking_speed": (.5, 2), "queue_weight": (0, 3)}
                    for multiplier in (.8, 1, 1.2):
                        value = round(max(bounds[parameter][0], min(bounds[parameter][1], getattr(config, parameter) * multiplier)), 4)
                        variant = replace(config, **{parameter: value})
                        result = experiment(variant)
                        rows.append({"value": value, "summary": result["summary"]})
                    return self.json({"run_id": run["id"], "parameter": parameter, "results": rows,
                                      "repetitions": config.repetitions,
                                      "note": "相同种子的一次单因素扫描；改变该参数同时作用于基线与方案。不能替代全面参数不确定性分析。"})
                finally:
                    self.server.compute_lock.release()
            return self.json({"error": "接口不存在"}, 404)
        except KeyError as e:
            self.json({"error": str(e)}, 404)
        except (ValueError, TypeError, UnicodeError) as e:
            self.json({"error": str(e)}, 400)
        except Exception:
            traceback.print_exc()
            self.json({"error": "服务器处理失败，请检查终端日志"}, 500)

    def log_message(self, format, *args, **kwargs):
        print("BUTTERFLY", format % args, flush=True)


def main():
    parser = argparse.ArgumentParser(description="BUTTERFLY local research prototype")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--database", type=Path)
    args = parser.parse_args()
    server = Server(args.port, args.database)
    print(f"BUTTERFLY http://127.0.0.1:{server.server_port} · Ctrl+C to stop", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
