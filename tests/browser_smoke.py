"""Optional actual Chromium browser smoke check, with isolated SQLite database.
Requires playwright installed in invoking Python and Chromium executable or browser bundle.
Run: python tests/browser_smoke.py
"""
from __future__ import annotations
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import tempfile
import time
from urllib.request import urlopen
from playwright.sync_api import sync_playwright, expect

ROOT = Path(__file__).resolve().parents[1]


def free_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def ready(url, process, log, timeout=45):
    end = time.monotonic() + timeout
    while time.monotonic() < end and process.poll() is None:
        try:
            with urlopen(url, timeout=2) as response:
                if response.status == 200:
                    return
        except Exception:
            time.sleep(.25)
    raise RuntimeError(f"Could not start {url}:\n" + log.read_text(errors="replace"))


def terminate(proc):
    if proc and proc.poll() is None:
        proc.terminate()
        try:
            proc.wait(8)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()


def main():
    api_port, ui_port = free_port(), free_port()
    base = f"http://127.0.0.1:{api_port}/api/v1"
    url = f"http://127.0.0.1:{ui_port}"
    venv_py = ROOT / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    python = os.getenv("AUTOTEST_PYTHON", str(venv_py))
    npm = "npm.cmd" if os.name == "nt" else "npm"
    backend = frontend = None
    with tempfile.TemporaryDirectory(prefix="autotest-browser-") as tmp:
        tmp = Path(tmp)
        backend_log = tmp / "api.log"
        web_log = tmp / "web.log"
        env = {**os.environ, "AUTOTEST_DEMO": "1", "ENGINE_MODE": "real", "QUEUE_MODE":"local",
               "DATABASE_URL": f"sqlite:///{tmp / 'demo.sqlite3'}", "CASE_DELAY_S":"0.08",
               "PYTHONPATH": os.pathsep.join([str(ROOT / "backend"),str(ROOT)]),
               "JWT_SECRET":"autotest-local-browser-smoke-key", "CORS_ORIGINS":url}
        try:
            with backend_log.open("wb") as fp:
                backend = subprocess.Popen([python,"-B","-m","uvicorn","app.main:app",
                                            "--host","127.0.0.1","--port",str(api_port),"--log-level","warning","--no-access-log"],
                                           cwd=ROOT, env=env, stdout=fp, stderr=subprocess.STDOUT)
            ready(base+"/health",backend,backend_log)
            with web_log.open("wb") as fp:
                # Run the local Vite CLI directly so process cleanup doesn't leave an npm child.
                node = shutil.which("node")
                frontend = subprocess.Popen([node, str(ROOT/"frontend/node_modules/vite/bin/vite.js"),
                                             "--host","127.0.0.1","--port",str(ui_port),"--strictPort"],
                                            cwd=ROOT/"frontend", env={**os.environ, "VITE_PROXY_TARGET":f"http://127.0.0.1:{api_port}","VITE_DATA_MODE":"real"},
                                            stdout=fp,stderr=subprocess.STDOUT)
            ready(url,frontend,web_log)
            with sync_playwright() as p:
                executable = os.getenv("CHROMIUM_PATH") or shutil.which("chromium") or shutil.which("google-chrome")
                browser = p.chromium.launch(executable_path=executable,headless=True,args=["--no-sandbox"])
                page = browser.new_page(viewport={"width":1440,"height":1050}, device_scale_factor=1, accept_downloads=True)
                page.set_default_timeout(12000)
                errors=[]
                page.on("pageerror", lambda e: errors.append(str(e)))
                page.goto(url)
                page.get_by_placeholder("账号").fill("admin")
                page.get_by_placeholder("密码").fill("admin123")
                page.get_by_role("button",name="进入工作空间").click()
                expect(page).to_have_url(url+"/#/dashboard", timeout=15000)
                expect(page.get_by_text("测试工作台",exact=True).first).to_be_visible()
                page.get_by_role("link",name="测试用例",exact=True).click()
                expect(page).to_have_url(url+"/#/cases")
                # Actual seeded catalog rendered; user sees a registered case reference.
                expect(page.get_by_text("CAB-BT-001",exact=False).first).to_be_visible(timeout=12000)
                page.get_by_role("link",name="车辆监控中心",exact=True).click()
                expect(page.get_by_text("实时数据",exact=True)).to_be_visible(timeout=12000)
                expect(page.get_by_text("WEBSOCKET",exact=True)).to_be_visible(timeout=12000)
                expect(page.get_by_text("CAN 报文实时列表",exact=True)).to_be_visible()
                expect(page.locator(".can-table tbody tr").first).to_be_visible()
                # Demo evidence only, no generated project outputs required.
                shot = os.getenv("AUTOTEST_SCREENSHOT")
                if shot:
                    page.wait_for_timeout(4500)  # let multiple actual WS trend samples arrive
                    page.screenshot(path=shot,full_page=True)
                page.get_by_role("link",name="测试任务",exact=True).click()
                expect(page.get_by_role("button",name="创建任务")).to_be_visible(timeout=12000)
                page.get_by_role("button",name="创建任务").click()
                page.get_by_placeholder("示例：座舱蓝牙回归验证").fill("Browser smoke normal run")
                page.get_by_role("dialog", name="创建测试任务").locator(".el-form-item").filter(has_text="选择测试用例").locator(".el-select").click()
                options=page.locator(".el-select-dropdown__item:visible")
                # Select exactly the ordinary connection case by its actual Chinese name.
                resp=page.request.get(url+"/api/v1/cases?page_size=100",headers={"Authorization":"Bearer "+page.evaluate("localStorage.getItem('autotest-token')")})
                catalog=resp.json()["items"]
                case=next(c for c in catalog if c["script_ref"]=="CAB-BT-001")
                options.filter(has_text=case["name"]).first.click()
                page.get_by_placeholder("示例：座舱蓝牙回归验证").click()  # close multiselect popup
                page.get_by_role("button",name="下发测试任务").click()
                expect(page.get_by_role("heading", name="Browser smoke normal run")).to_be_visible(timeout=12000)
                expect(page.get_by_role("button",name="查看报告")).to_be_visible(timeout=12000)
                page.get_by_role("button",name="查看报告").click()
                expect(page.get_by_text(case["name"],exact=True).first).to_be_visible(timeout=12000)
                assert not errors, errors
                browser.close()
                print("PASS: browser login, registered catalog, live WS telemetry + CAN, real run submission, report; no uncaught page errors.")
        finally:
            terminate(frontend)
            terminate(backend)


if __name__ == "__main__":
    main()
