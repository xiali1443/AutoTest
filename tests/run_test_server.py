"""Internal localhost Uvicorn child with cooperative private stop-file."""
from pathlib import Path
from threading import Thread, Event
import sys
import uvicorn

def main():
    if len(sys.argv)!=3:raise SystemExit("usage: run_test_server.py PORT STOP_FILE")
    port=int(sys.argv[1]);stop_file=Path(sys.argv[2])
    if not 1<=port<=65535:raise SystemExit("invalid port")
    server=uvicorn.Server(uvicorn.Config("app.main:app",host="127.0.0.1",port=port,log_level="warning",access_log=False,timeout_graceful_shutdown=5))
    done=Event()
    def watch():
        while not done.wait(.05):
            if stop_file.is_file():server.should_exit=True;return
    t=Thread(target=watch,daemon=True);t.start()
    try:
        server.run()
        if not server.started:raise SystemExit(1)
    finally:done.set();t.join(timeout=1)

if __name__=="__main__":main()
