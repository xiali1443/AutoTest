"""Unit regressions for local-only launcher safety (no UI/dependency install)."""
import socket
import tempfile

import pytest

from scripts.run_local import assert_free, cleanup, confirm_port_released


def test_port_occupied_is_rejected_without_closing_other_listener():
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        listener.listen(1)
        port=listener.getsockname()[1]
        with pytest.raises(RuntimeError, match=str(port)):
            assert_free(port)
        with socket.create_connection(("127.0.0.1",port),timeout=1) as client:
            conn,_=listener.accept()
            with conn:
                client.sendall(b"ok")
                assert conn.recv(2)==b"ok"
    assert confirm_port_released(port,timeout=2)


def test_cleanup_only_accepts_launcher_owned_temp_path():
    with tempfile.TemporaryDirectory(prefix="autotest-other-") as directory:
        class Unrelated:
            name=directory
        with pytest.raises(ValueError, match="Unexpected temporary directory"):
            cleanup(Unrelated())
