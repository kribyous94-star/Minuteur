"""Instance unique : verrou de fichier et demande d'affichage par la boucle locale."""

from __future__ import annotations

import socket
import subprocess
import sys
import time
from pathlib import Path

from minuteur.app.instance import InstanceServer, instance_lock, request_show
from minuteur.storage.jsonfile import read_json, write_json


def wait_for(condition) -> bool:
    for _ in range(100):
        if condition():
            return True
        time.sleep(0.05)
    return False


def test_only_one_holder_of_the_lock(tmp_path: Path) -> None:
    first, second = instance_lock(tmp_path / "neuf"), instance_lock(tmp_path / "neuf")
    assert first.acquire()
    assert first.acquire()  # déjà détenu
    assert not second.acquire()
    first.release()
    first.release()
    assert second.acquire()
    second.release()


def test_lock_is_released_when_the_process_dies(tmp_path: Path) -> None:
    code = (
        "import sys,time; from pathlib import Path;"
        "from minuteur.app.instance import instance_lock;"
        "lock = instance_lock(Path(sys.argv[1])); assert lock.acquire();"
        "print('pris', flush=True); time.sleep(60)"
    )
    child = subprocess.Popen(
        [sys.executable, "-c", code, str(tmp_path)], stdout=subprocess.PIPE, text=True
    )
    try:
        assert child.stdout is not None
        assert child.stdout.readline().strip() == "pris"
        assert not instance_lock(tmp_path).acquire()
    finally:
        child.kill()
        child.communicate()
    lock = instance_lock(tmp_path)
    assert wait_for(lock.acquire)
    lock.release()


def test_second_launch_asks_the_first_to_show(tmp_path: Path) -> None:
    server = InstanceServer(tmp_path)
    try:
        assert not server.show_requested()
        assert request_show(tmp_path)
        assert server.show_requested()
        assert not server.show_requested()
    finally:
        server.close()
    assert not (tmp_path / "instance.json").exists()
    assert not request_show(tmp_path)


def test_wrong_token_is_ignored(tmp_path: Path) -> None:
    server = InstanceServer(tmp_path)
    try:
        info = read_json(tmp_path / "instance.json")
        assert info is not None
        with socket.create_connection(("127.0.0.1", info["port"]), timeout=5) as connection:
            connection.sendall(b"show " + b"0" * 32 + b"\n")
            assert connection.recv(2) == b""
        assert not server.show_requested()
    finally:
        server.close()


def test_stale_or_invalid_information(tmp_path: Path) -> None:
    write_json(tmp_path / "instance.json", {"port": "abc"})
    assert not request_show(tmp_path)
    with socket.create_server(("127.0.0.1", 0)) as unused:
        port = unused.getsockname()[1]
    write_json(tmp_path / "instance.json", {"port": port, "token": "x"})
    assert not request_show(tmp_path)
