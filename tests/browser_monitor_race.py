"""Optional loopback Chromium regression for wrong-device history replay.

Derived from the independent v0.3 QA reproduction. Uses actual registered
virtual telemetry and a real second device in a disposable SQLite database.
Only the response delivery timing is deliberately delayed.
"""
from __future__ import annotations

import os
from pathlib import Path
import re
import shutil
import tempfile
import time
from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import sync_playwright, expect, Error
from loopback_process import free_port, start_api, wait_ready, launch, stop_process, cleanup_temp

ROOT = Path(__file__).resolve().parents[1]


def main():
    api_port, ui_port = free_port(), free_port()
    url = f"http://127.0.0.1:{ui_port}"
    venv_python = ROOT / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    python = os.getenv("AUTOTEST_PYTHON", str(venv_python))
    work = tempfile.TemporaryDirectory(prefix="autotest-browser-race-")
    tmp = Path(work.name)
    env = {**os.environ, "AUTOTEST_DEMO": "1", "ENGINE_MODE": "real", "QUEUE_MODE": "local",
           "DATABASE_URL": f"sqlite:///{(tmp/'race.sqlite3').as_posix()}",
           "CASE_DELAY_S": "0.15", "PYTHONPATH": os.pathsep.join([str(ROOT/"backend"), str(ROOT)]),
           "JWT_SECRET": "autotest-local-race-only-not-production", "CORS_ORIGINS": url}
    backend = frontend = None
    stop_file = tmp / "stop.flag"
    try:
        backend = start_api(python, api_port, env, tmp/"api.log", stop_file)
        wait_ready(f"http://127.0.0.1:{api_port}/api/v1/health", backend, tmp/"api.log")
        node = shutil.which("node")
        if not node:
            raise RuntimeError("Node.js executable unavailable")
        frontend = launch([node, str(ROOT/"frontend/node_modules/vite/bin/vite.js"),
                           "--host","127.0.0.1","--port",str(ui_port),"--strictPort"],
                          ROOT/"frontend", {**os.environ, "VITE_PROXY_TARGET":f"http://127.0.0.1:{api_port}",
                                            "VITE_DATA_MODE":"real"}, tmp/"web.log")
        wait_ready(url, frontend, tmp/"web.log")
        with sync_playwright() as p:
            executable = os.getenv("CHROMIUM_PATH") or shutil.which("chromium") or shutil.which("google-chrome")
            browser = p.chromium.launch(
                executable_path=executable, headless=True,
                args=["--no-sandbox","--disable-background-networking","--disable-component-update",
                      "--disable-domain-reliability","--disable-sync","--disable-breakpad",
                      "--disable-crash-reporter","--disable-client-side-phishing-detection",
                      "--no-first-run","--no-pings","--disable-quic","--metrics-recording-only",
                      "--proxy-server=http://127.0.0.1:1","--proxy-bypass-list=127.0.0.1",
                      "--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1"])
            page = browser.new_page(viewport={"width":1440,"height":1050}, service_workers="block")
            page.route("**/*", lambda route: route.continue_() if
                       urlsplit(route.request.url).hostname == "127.0.0.1" else route.abort())
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.set_default_timeout(12000)
            page.goto(url)
            page.get_by_placeholder("账号").fill("admin")
            page.get_by_placeholder("密码").fill("admin123")
            page.get_by_role("button", name="进入工作空间").click()
            expect(page).to_have_url(url+"/#/dashboard", timeout=15000)
            auth = {"Authorization":"Bearer "+page.evaluate("localStorage.getItem('autotest-token')")}

            def api(method, path, body=None):
                kwargs = {"headers":auth}
                if body is not None:
                    kwargs["data"] = body
                response = page.request.fetch(url+"/api/v1"+path, method=method, **kwargs)
                assert response.ok, (method, path, response.status, response.text()[:300])
                return response.json()

            a = "virtual-01"
            b = api("POST", "/devices", {"name":"QA Race Vehicle B"})["id"]
            api("POST", "/faults", {"device_id":a, "faults":["battery_overheat"]})
            page.get_by_role("link", name="车辆监控中心", exact=True).click()
            header = page.locator(".monitor-status strong")
            expect(header).to_have_text("SIMULATION ONLY · "+a)
            deadline = time.monotonic()+12
            while time.monotonic()<deadline:
                ha = api("GET",f"/telemetry/history?device_id={a}&page_size=20")["items"]
                hb = api("GET",f"/telemetry/history?device_id={b}&page_size=20")["items"]
                if any(t["battery_temp_c"]>50 for t in ha) and hb:
                    break
                time.sleep(.1)
            assert any(t["battery_temp_c"]>50 for t in ha) and hb
            assert all(t["device_id"] == b and t["battery_temp_c"] <= 50 for t in hb)
            page.wait_for_timeout(500)

            def switch(label, device_id):
                page.locator(".monitor-page .page-head .el-select").first.click()
                page.locator(".el-select-dropdown__item:visible").filter(has_text=label).click()
                expect(header).to_have_text("SIMULATION ONLY · "+device_id)

            a_name = next(dev["name"] for dev in api("GET","/devices")["items"] if dev["id"] == a)
            replay_exit = page.get_by_role("button", name="返回实时")
            pattern = "**/api/v1/telemetry/history?*"

            def delayed_replay(switch_back):
                held = []
                def route_history(route):
                    query = parse_qs(urlsplit(route.request.url).query)
                    if query.get("device_id") == [a] and not held:
                        held.append(route)
                    else:
                        route.continue_()
                page.route(pattern, route_history)
                try:
                    page.get_by_role("button", name="历史回放").click()
                    for _ in range(50):
                        if held:
                            break
                        page.wait_for_timeout(100)
                    assert held, "Actual A history request was not intercepted"
                    switch("QA Race Vehicle B", b)
                    if switch_back:
                        switch(a_name, a)
                    page.wait_for_timeout(500)
                    try:
                        held[0].continue_()
                    except Error:
                        # An implementation may actively cancel the superseded request.
                        pass
                    page.wait_for_timeout(1000)
                    assert not replay_exit.is_visible(), "Stale A replay response activated replay after device selection changed"
                finally:
                    page.unroute(pattern, route_history)

            def readout_temperature():
                text = page.locator(".battery-panel .readout-grid b").nth(1).inner_text()
                match = re.search(r"[-+]?\d+(?:\.\d+)?", text)
                assert match, text
                return float(match.group(0))

            delayed_replay(False)
            expect(header).to_have_text("SIMULATION ONLY · "+b)
            print("PASS A→B: delayed real A history cannot activate replay on B")

            # A legitimate B history request still activates replay using B data.
            page.get_by_role("button", name="历史回放").click()
            expect(replay_exit).to_be_visible()
            expect(header).to_have_text("SIMULATION ONLY · "+b)
            assert readout_temperature() <= 50, "B replay shows A's overheat data"
            replay_exit.click()
            switch(a_name, a)
            page.wait_for_timeout(500)

            # The same string ID after ABA does not make its old request valid.
            delayed_replay(True)
            expect(header).to_have_text("SIMULATION ONLY · "+a)
            print("PASS A→B→A: epoch invalidates old same-ID history response")

            page.get_by_role("button", name="历史回放").click()
            expect(replay_exit).to_be_visible()
            expect(header).to_have_text("SIMULATION ONLY · "+a)
            assert not errors, errors
            print("PASS valid new device replay remains available; no uncaught page errors")
            browser.close()
    finally:
        try:
            stop_process(frontend, port=ui_port)
        finally:
            try:
                stop_process(backend, port=api_port, stop_file=stop_file)
            finally:
                cleanup_temp(work)


if __name__ == "__main__":
    main()
