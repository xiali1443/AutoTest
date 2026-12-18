"""Optional actual Chromium browser smoke check, with isolated SQLite database.
Requires playwright installed in invoking Python and Chromium executable or browser bundle.
Run: python tests/browser_smoke.py
"""
from __future__ import annotations
import os
from pathlib import Path
import shutil
import tempfile
import time
from urllib.parse import urlsplit
from loopback_process import free_port, start_api, wait_ready, launch, stop_process, cleanup_temp
from playwright.sync_api import sync_playwright, expect

ROOT = Path(__file__).resolve().parents[1]


def main():
    api_port, ui_port = free_port(), free_port()
    base = f"http://127.0.0.1:{api_port}/api/v1"
    url = f"http://127.0.0.1:{ui_port}"
    venv_py = ROOT / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    python = os.getenv("AUTOTEST_PYTHON", str(venv_py))
    backend = frontend = None
    work=tempfile.TemporaryDirectory(prefix="autotest-browser-")
    try:
        tmp=Path(work.name)
        backend_log = tmp / "api.log"
        web_log = tmp / "web.log"
        stop_file=tmp/"api-stop.flag"
        env = {**os.environ, "AUTOTEST_DEMO": "1", "ENGINE_MODE": "real", "QUEUE_MODE":"local",
               "DATABASE_URL": f"sqlite:///{tmp / 'demo.sqlite3'}", "CASE_DELAY_S":"0.55",
               "PYTHONPATH": os.pathsep.join([str(ROOT / "backend"),str(ROOT)]),
               "JWT_SECRET":"autotest-local-browser-smoke-key", "CORS_ORIGINS":url}
        try:
            backend=start_api(python,api_port,env,backend_log,stop_file)
            wait_ready(base+"/health",backend,backend_log)
            node=shutil.which("node")
            if not node:raise RuntimeError("Node.js not found")
            frontend=launch([node,str(ROOT/"frontend/node_modules/vite/bin/vite.js"),"--host","127.0.0.1","--port",str(ui_port),"--strictPort"],ROOT/"frontend",{**os.environ,"VITE_PROXY_TARGET":f"http://127.0.0.1:{api_port}","VITE_DATA_MODE":"real"},web_log)
            wait_ready(url,frontend,web_log)
            with sync_playwright() as p:
                executable = os.getenv("CHROMIUM_PATH") or shutil.which("chromium") or shutil.which("google-chrome")
                browser = p.chromium.launch(executable_path=executable,headless=True,
                    args=["--no-sandbox","--disable-background-networking","--disable-component-update",
                          "--disable-domain-reliability","--disable-sync","--disable-breakpad","--disable-crash-reporter",
                          "--disable-client-side-phishing-detection","--no-first-run","--no-pings","--disable-quic",
                          "--metrics-recording-only","--proxy-server=http://127.0.0.1:1","--proxy-bypass-list=127.0.0.1",
                          "--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1"])

                page=browser.new_page(viewport={"width":1440,"height":1050},device_scale_factor=1,accept_downloads=True,service_workers="block")
                page.route("**/*",lambda route:route.continue_() if urlsplit(route.request.url).hostname=="127.0.0.1" else route.abort())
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
                expect(page.get_by_role("button",name="创建任务")).to_be_enabled(timeout=12000)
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
                # QA E: create a real four-case run, cancel during second case,
                # and compare the same canonical JSON metrics with rendered UI.
                auth={"Authorization":"Bearer "+page.evaluate("localStorage.getItem('autotest-token')")}
                create=page.request.post(url+"/api/v1/runs",headers=auth,data={"name":"QA partial cancellation","device_id":"virtual-01","case_ids":["CAB-BT-001","CAB-VOL-001","CAB-BT-003","CAB-BT-004"],"faults":[]})
                assert create.status==201,create.text()
                rid=create.json()["id"]
                end=time.monotonic()+15
                while time.monotonic()<end:
                    state=page.request.get(url+"/api/v1/runs/"+rid,headers=auth).json()
                    if state["passed"]==1:break
                    time.sleep(.02)
                assert state["passed"]==1,state
                time.sleep(.10)
                cancel=page.request.post(url+"/api/v1/runs/"+rid+"/cancel",headers=auth)
                assert cancel.ok,cancel.text()
                end=time.monotonic()+15
                while time.monotonic()<end:
                    state=page.request.get(url+"/api/v1/runs/"+rid,headers=auth).json()
                    if state["status"]=="cancelled":break
                    time.sleep(.03)
                assert state["status"]=="cancelled",state
                report=page.request.get(url+"/api/v1/runs/"+rid+"/report?format=json",headers=auth).json()
                expected={"planned":4,"executed":2,"asserted":1,"passed":1,"failed":0,"cancelled":1,"error":0,"not_run":2,"pass_rate":100.0,"completion_rate":50.0}
                assert {k:report[k] for k in expected}==expected,report
                page.goto(url+"/#/reports?id="+rid)
                expect(page.get_by_role("heading",name="QA partial cancellation")).to_be_visible()
                for key,value in {"pass-rate":"100.0%","completion-rate":"50.0%","cancelled":"1","not-run":"2"}.items():
                    expect(page.get_by_test_id(key)).to_have_text(value)
                report_shot=os.getenv("AUTOTEST_REPORT_SCREENSHOT")
                if report_shot:page.screenshot(path=report_shot,full_page=True)
                print("PASS: partial cancellation browser/JSON metrics match, pass_rate=100%, completion_rate=50%, cancelled=1, not_run=2.")
                assert not errors, errors
                browser.close()
                print("PASS: browser login, registered catalog, live WS telemetry + CAN, real run submission, report; no uncaught page errors.")
        finally:
            try:stop_process(frontend,port=ui_port)
            finally:stop_process(backend,port=api_port,stop_file=stop_file)
    finally:cleanup_temp(work)


if __name__ == "__main__":
    main()
