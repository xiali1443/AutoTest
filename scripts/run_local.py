"""Supervise the local AutoTest API and Vite without persistent cmd windows.

The smoke mode uses a disposable database and verifies a real engine catalogue
through Vite's same-origin API proxy. All servers bind only to 127.0.0.1.
"""
from __future__ import annotations
import argparse
import json
import os
from pathlib import Path
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
from threading import Event, Thread
import time
from urllib.request import Request, ProxyHandler, build_opener
from urllib.error import URLError, HTTPError

ROOT = Path(__file__).resolve().parents[1]
OPENER = build_opener(ProxyHandler({}))


def assert_free(port: int):
    if not 1 <= port <= 65535:
        raise ValueError(f"Invalid port: {port}")
    with socket.socket() as s:
        try:
            s.bind(("127.0.0.1", port))
        except OSError as exc:
            raise RuntimeError(f"本地端口 {port} 已占用，请使用 -ApiPort / -WebPort 更换端口。不会停止其他进程。") from exc


def launch(command, cwd, env, log):
    flags = ({"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_NO_WINDOW}
             if os.name == "nt" else {"start_new_session": True})
    with log.open("ab") as f:
        return subprocess.Popen(command, cwd=cwd, env=env, stdin=subprocess.DEVNULL,
                                stdout=f, stderr=subprocess.STDOUT, **flags)


def request(url, data=None, token=None, timeout=3):
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = "Bearer " + token
    req = Request(url, data=None if data is None else json.dumps(data).encode(), headers=headers)
    with OPENER.open(req, timeout=timeout) as response:
        return response.read()


def wait_ready(url, proc, timeout=60):
    until = time.monotonic() + timeout
    while time.monotonic() < until and proc.poll() is None:
        try:
            return request(url)
        except (URLError, HTTPError, TimeoutError):
            time.sleep(.2)
    raise RuntimeError(f"服务未就绪：{url}；退出码 {proc.poll()}")


def confirm_port_released(port, timeout=10):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        with socket.socket() as s:
            s.settimeout(.2)
            if s.connect_ex(("127.0.0.1", port)):
                return True
        time.sleep(.08)
    return False


def stop(proc, port, stop_file=None):
    if proc is None:
        return
    if proc.poll() is None and stop_file is not None:
        stop_file.touch()
        try:
            proc.wait(timeout=12)
        except subprocess.TimeoutExpired:
            pass
    if proc.poll() is None:
        # This PID is one we own; no process discovery or port-based mass killing.
        if os.name == "nt":
            subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"],
                           check=False, capture_output=True, timeout=8,
                           creationflags=subprocess.CREATE_NO_WINDOW)
        else:
            try:
                os.killpg(proc.pid, signal.SIGTERM)
                proc.wait(timeout=6)
            except ProcessLookupError:
                pass
            except subprocess.TimeoutExpired:
                os.killpg(proc.pid, signal.SIGKILL)
        if proc.poll() is None:
            proc.kill()
    proc.wait(timeout=10)
    if not confirm_port_released(port):
        raise RuntimeError(f"AutoTest 服务退出后端口 {port} 仍监听；请检查终端，不会停止其他进程。")


def cleanup(tmp):
    # Only remove the specifically created temporary directory, never project
    # source, databases from normal runs, or user directories.
    root = Path(tempfile.gettempdir()).resolve()
    path = Path(tmp.name).resolve()
    if path.parent != root or not path.name.startswith("autotest-local-"):
        raise ValueError("Unexpected temporary directory path")
    end = time.monotonic() + 5
    while True:
        try:
            if path.exists():
                shutil.rmtree(path)
            tmp.cleanup()
            return
        except PermissionError:
            if os.name != "nt" or time.monotonic() >= end:
                raise
            time.sleep(.15)


def log_tail(path):
    if path.exists():
        return path.read_text(encoding="utf-8", errors="replace")[-4000:]
    return ""


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--api-port", type=int, default=8000)
    parser.add_argument("--web-port", type=int, default=5173)
    parser.add_argument("--smoke", action="store_true", help="Start, validate local API+web, stop; uses temporary DB")
    args = parser.parse_args()
    if args.api_port == args.web_port:
        parser.error("API and frontend ports must differ")
    assert_free(args.api_port)
    assert_free(args.web_port)
    node = shutil.which("node")
    vite = ROOT / "frontend" / "node_modules" / "vite" / "bin" / "vite.js"
    if not node or not vite.is_file():
        raise RuntimeError("找不到 Node/Vite，请先运行 bootstrap.ps1。")
    tmp = tempfile.TemporaryDirectory(prefix="autotest-local-")
    work = Path(tmp.name)
    api_log, web_log, stop_file = work/"api.log", work/"web.log", work/"stop.flag"
    api = web = None
    result = 0
    api_url = f"http://127.0.0.1:{args.api_port}"
    web_url = f"http://127.0.0.1:{args.web_port}"
    env = {**os.environ, "PYTHONPATH": os.pathsep.join([str(ROOT/"backend"), str(ROOT)]),
           "CORS_ORIGINS": ",".join([web_url, f"http://localhost:{args.web_port}"])}
    env.setdefault("AUTOTEST_DEMO", "1")
    env.setdefault("ENGINE_MODE", "real")
    env.setdefault("QUEUE_MODE", "local")
    env["VITE_PROXY_TARGET"] = api_url
    if args.smoke:
        env.update(AUTOTEST_DEMO="1", ENGINE_MODE="real", QUEUE_MODE="local",
                   DATABASE_URL=f"sqlite:///{(work/'smoke.sqlite3').as_posix()}",
                   JWT_SECRET="autotest-smoke-test-only-not-production", VITE_DATA_MODE="real")
    try:
        api = launch([sys.executable, "-B", str(ROOT/"scripts"/"run_api_child.py"), str(args.api_port), str(stop_file)],
                     ROOT, env, api_log)
        wait_ready(api_url + "/api/v1/health", api)
        web = launch([node, str(vite), "--host", "127.0.0.1", "--port", str(args.web_port), "--strictPort"],
                     ROOT/"frontend", env, web_log)
        entry = wait_ready(web_url, web).decode("utf-8", "replace")
        health = json.loads(wait_ready(web_url + "/api/v1/health", web))
        if not health.get("simulated") or "<div id=\"app\">" not in entry:
            raise RuntimeError("前端入口或本地模拟 API 代理验证失败。")
        print(f"AutoTest 已启动：{web_url}；API: {api_url}/docs", flush=True)
        if args.smoke:
            login = json.loads(request(web_url+"/api/v1/auth/login", {"username":"admin","password":"admin123"}))
            catalog = json.loads(request(web_url+"/api/v1/cases?page_size=100", token=login["access_token"]))
            if not health.get("engine_ready") or not any(c.get("script_ref")=="CAB-BT-001" for c in catalog["items"]):
                raise RuntimeError("真实软件引擎注册目录验证失败。")
            print(f"PASS: loopback web + proxied API + real engine catalogue ({catalog['total']} registered business cases); disposable SQLite", flush=True)
        else:
            print("按 Enter 或 Ctrl+C 停止本程序启动的服务。", flush=True)
            stopped = Event()
            def prompt():
                try:
                    input()
                except (EOFError, OSError):
                    pass
                stopped.set()
            Thread(target=prompt, daemon=True).start()
            while not stopped.wait(.3):
                if api.poll() is not None or web.poll() is not None:
                    raise RuntimeError("AutoTest 某服务意外退出。")
    except KeyboardInterrupt:
        print("收到停止请求。", flush=True)
    except Exception as exc:
        result = 1
        print(f"AutoTest 启动/运行失败：{exc}", file=sys.stderr)
        print(log_tail(api_log), log_tail(web_log), sep="\n", file=sys.stderr)
    finally:
        try:
            stop(web, args.web_port)
        except Exception as exc:
            result = 1
            print(str(exc), file=sys.stderr)
        try:
            stop(api, args.api_port, stop_file)
        except Exception as exc:
            result = 1
            print(str(exc), file=sys.stderr)
        try:
            cleanup(tmp)
        except Exception as exc:
            result = 1
            print(f"无法清理本次临时目录：{exc}", file=sys.stderr)
        if result == 0:
            print("AutoTest 已停止；本次服务退出且本地端口已释放。", flush=True)
    return result

if __name__ == "__main__":
    raise SystemExit(main())
