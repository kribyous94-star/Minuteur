"""Instance unique (F-25) : un second lancement demande à la première fenêtre de revenir.

La demande passe par une prise réseau limitée à la boucle locale ; elle doit présenter le jeton
écrit dans ``instance.json``, et ne sait rien faire d'autre que demander l'affichage.
"""

from __future__ import annotations

import contextlib
import logging
import secrets
import socket
import threading
from pathlib import Path

from minuteur.storage.jsonfile import read_json, write_json
from minuteur.system.instance_lock import InstanceLock

LOCK_NAME = "instance.lock"
INFO_NAME = "instance.json"
_HOST = "127.0.0.1"
_TIMEOUT = 2.0

_logger = logging.getLogger("minuteur")


def instance_lock(directory: Path) -> InstanceLock:
    return InstanceLock(directory / LOCK_NAME)


class InstanceServer:
    def __init__(self, directory: Path) -> None:
        self._info = directory / INFO_NAME
        self._token = secrets.token_hex(16)
        self._requested = threading.Event()
        self._stopped = threading.Event()
        self._socket = socket.create_server((_HOST, 0))
        self._socket.settimeout(0.2)
        write_json(self._info, {"port": self._socket.getsockname()[1], "token": self._token})
        self._thread = threading.Thread(target=self._serve, daemon=True)
        self._thread.start()

    def _serve(self) -> None:
        expected = f"show {self._token}\n".encode()
        while not self._stopped.is_set():
            try:
                connection, _ = self._socket.accept()
            except TimeoutError:
                continue
            except OSError:
                break
            with connection, contextlib.suppress(OSError):
                connection.settimeout(_TIMEOUT)
                if secrets.compare_digest(connection.recv(len(expected)), expected):
                    self._requested.set()
                    connection.sendall(b"ok")

    def show_requested(self) -> bool:
        """Vrai une seule fois par demande reçue."""
        if not self._requested.is_set():
            return False
        self._requested.clear()
        return True

    def close(self) -> None:
        self._stopped.set()
        self._thread.join(_TIMEOUT)
        self._socket.close()
        self._info.unlink(missing_ok=True)


def request_show(directory: Path) -> bool:
    """Demande à l'instance en cours d'afficher sa fenêtre. Faux si aucune ne répond."""
    data = read_json(directory / INFO_NAME)
    if data is None:
        return False
    try:
        port, token = int(data["port"]), str(data["token"])
        with socket.create_connection((_HOST, port), timeout=_TIMEOUT) as connection:
            connection.sendall(f"show {token}\n".encode())
            return connection.recv(2) == b"ok"
    except (KeyError, TypeError, ValueError, OverflowError, OSError) as error:
        _logger.warning("instance en cours injoignable : %s", error)
        return False
