"""Internal loopback service using cooperative file-based shutdown."""
from pathlib import Path
from threading import Event, Thread
import sys
import uvicorn

def main():
    if len(sys.argv) != 3:
        raise SystemExit("usage: run_api_child.py PORT STOP_FILE")
    port = int(sys.argv[1])
    stop_file = Path(sys.argv[2])
    if not 1 <= port <= 65535:
        raise SystemExit("Invalid port")
    server = uvicorn.Server(uvicorn.Config(
        "app.main:app", host="127.0.0.1", port=port,
        log_level="warning", access_log=False, timeout_graceful_shutdown=5,
    ))
    done = Event()
    def watch():
        while not done.wait(.08):
            if stop_file.is_file():
                server.should_exit = True
                return
    thread = Thread(target=watch, name="local-api-stop", daemon=True)
    thread.start()
    try:
        server.run()
        if not server.started:
            raise SystemExit(1)
    finally:
        done.set()
        thread.join(timeout=1)
if __name__ == "__main__":
    main()
