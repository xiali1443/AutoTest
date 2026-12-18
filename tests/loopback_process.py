"""Local-only cross-platform test subprocess lifetime helpers."""
from __future__ import annotations
import os, signal, socket, subprocess, tempfile, time, shutil
from pathlib import Path
from urllib.request import build_opener, ProxyHandler
from urllib.error import HTTPError, URLError

ROOT=Path(__file__).resolve().parents[1]
OPENER=build_opener(ProxyHandler({}))

def free_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1",0))
        return sock.getsockname()[1]

def port_closed(port,timeout=10):
    deadline=time.monotonic()+timeout
    while time.monotonic()<deadline:
        with socket.socket() as sock:
            sock.settimeout(.2)
            if sock.connect_ex(("127.0.0.1",port)):
                return True
        time.sleep(.05)
    return False

def launch(command,cwd,env,log):
    flags={"creationflags":subprocess.CREATE_NEW_PROCESS_GROUP|subprocess.CREATE_NO_WINDOW} if os.name=="nt" else {"start_new_session":True}
    with log.open("ab") as fp:
        return subprocess.Popen(command,cwd=cwd,env=env,stdin=subprocess.DEVNULL,stdout=fp,stderr=subprocess.STDOUT,**flags)

def wait_ready(url,process,log,timeout=40):
    deadline=time.monotonic()+timeout
    while time.monotonic()<deadline and process.poll() is None:
        try:
            with OPENER.open(url,timeout=1) as response:
                if response.status==200:return
        except (HTTPError,URLError,TimeoutError):time.sleep(.2)
    raise RuntimeError(f"Local test service did not start: {url}\n{log.read_text(errors='replace')}")

def stop_process(proc,*,port=None,stop_file=None):
    if proc is None:return
    # On Windows, Python venv launcher can be a shim. Request that the actual
    # Uvicorn child exit normally before waiting for the launcher or closing logs.
    if proc.poll() is None and stop_file is not None:
        stop_file.touch()
        try:proc.wait(timeout=12)
        except subprocess.TimeoutExpired:pass
    if proc.poll() is None:
        if os.name=="nt":
            # Only our own test-owned root PID/descendants. Hidden subprocess.
            subprocess.run(["taskkill","/PID",str(proc.pid),"/T","/F"],check=False,
                           capture_output=True,timeout=8,creationflags=subprocess.CREATE_NO_WINDOW)
        else:
            try:
                os.killpg(proc.pid,signal.SIGTERM);proc.wait(timeout=5)
            except ProcessLookupError:pass
            except subprocess.TimeoutExpired:os.killpg(proc.pid,signal.SIGKILL)
        if proc.poll() is None:proc.kill()
    proc.wait(timeout=10)
    if port is not None and not port_closed(port):
        raise RuntimeError(f"Test process exited but loopback port {port} still listening")

def cleanup_temp(directory,timeout=4):
    target=Path(directory.name).resolve()
    temp_root=Path(tempfile.gettempdir()).resolve()
    if target.parent!=temp_root or not target.name.startswith(("autotest-e2e-","autotest-browser-")):
        raise ValueError("Refusing cleanup outside the test-owned temp directory")
    deadline=time.monotonic()+timeout
    while True:
        try:
            if target.exists():shutil.rmtree(target)
            directory.cleanup();return
        except PermissionError:
            if os.name!="nt" or time.monotonic()>=deadline:raise
            time.sleep(.15)

def start_api(python,port,env,log,stop_file):
    stop_file.unlink(missing_ok=True)
    return launch([python,"-B",str(ROOT/"tests"/"run_test_server.py"),str(port),str(stop_file)],ROOT,env,log)
