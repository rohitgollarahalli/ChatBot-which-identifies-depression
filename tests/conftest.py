import contextlib
import ipaddress
import sys
from collections.abc import Iterator

import pytest


@pytest.fixture(autouse=True)
def isolated_cache(tmp_path, monkeypatch):
    """Keep tests away from the real cache directory."""
    cache = tmp_path / "cache-home"
    monkeypatch.setenv("XDG_CACHE_HOME", str(cache))
    monkeypatch.setenv("LOCALAPPDATA", str(cache))
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("USERPROFILE", str(tmp_path / "home"))
    return cache


@pytest.fixture(autouse=True)
def fresh_legacy_warning(monkeypatch):
    """The legacy-variable warning shows once per process; let every test see it again."""
    from lisa_companion import vault

    monkeypatch.setattr(vault, "_legacy_variable_warned", False)


class FakeOllama:
    """A tiny Ollama look-alike on 127.0.0.1; records every request it receives."""

    def __init__(self):
        import http.server
        import json
        import threading

        outer = self
        self.requests = []  # (method, path, parsed JSON body or None)
        self.reply = "That sounds hard. Tell me more?"
        self.status = 200
        self.raw = None  # bytes to send instead of the normal JSON reply
        self.headers = {}
        self.delay = 0.0
        self.models = ["llama3.2:latest"]
        self.last_host = None

        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def _send(self):
                import time

                time.sleep(outer.delay)
                if self.path == "/api/tags" and outer.raw is None:
                    body = json.dumps({"models": [{"name": m} for m in outer.models]}).encode()
                elif outer.raw is not None:
                    body = outer.raw
                else:
                    body = json.dumps(
                        {"message": {"role": "assistant", "content": outer.reply}}
                    ).encode()
                self.send_response(outer.status)
                for key, value in outer.headers.items():
                    self.send_header(key, value)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                with contextlib.suppress(OSError):
                    self.wfile.write(body)

            def do_GET(self):
                outer.last_host = self.headers.get("Host")
                outer.requests.append(("GET", self.path, None))
                self._send()

            def do_POST(self):
                outer.last_host = self.headers.get("Host")
                length = int(self.headers.get("Content-Length", 0))
                body = json.loads(self.rfile.read(length) or b"null")
                outer.requests.append(("POST", self.path, body))
                self._send()

        self._server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self._server.server_address[1]}"
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)
        self._thread.start()

    def close(self):
        self._server.shutdown()
        self._server.server_close()


@pytest.fixture
def fake_ollama():
    server = FakeOllama()
    yield server
    server.close()


@pytest.fixture(autouse=True)
def isolated_data_dir(tmp_path, monkeypatch):
    """Keep tests away from the real history directory."""
    data = tmp_path / "data-home" / "lisa"
    monkeypatch.setenv("LISA_DATA_DIR", str(data))
    return data


@pytest.fixture
def fast_kdf(monkeypatch):
    """Cheap key derivation so vault tests run in milliseconds."""
    from lisa_companion import vault

    kdf = vault.Kdf("scrypt", {"n": 16, "r": 1, "p": 1})
    monkeypatch.setattr(vault, "default_kdf", lambda: kdf)
    return kdf


class NetworkBlocked(OSError):
    """Raised instead of making a network connection, name lookup or subprocess."""


def _literal_or_localhost(host: object) -> bool:
    if host in ("localhost", None, b"localhost"):
        return True
    try:
        ipaddress.ip_address(str(host).split("%", 1)[0])
    except ValueError:
        return False
    return True


def _is_loopback_name(host: object) -> bool:
    """For reverse lookups, where even an address literal goes to a DNS server unless local."""
    if host in ("localhost", b"localhost"):
        return True
    try:
        return ipaddress.ip_address(str(host).split("%", 1)[0]).is_loopback
    except ValueError:
        return False


class NetworkGuard:
    """What one test did, as seen by the audit hook below.

    Unix sockets are never touched. A (host, port) pair passed to ``allow`` is let through, so
    a test can permit exactly one local address (such as the FakeOllama server) and nothing else.
    Forward lookups of ``localhost`` and address literals, and reverse lookups of loopback
    addresses, need no network and are not recorded.
    """

    def __init__(self) -> None:
        self.attempts: list[tuple[str, int | None]] = []
        self.events: list[str] = []
        self._allowed: set[tuple[str, int]] = set()

    def allow(self, host: str, port: int) -> None:
        self._allowed.add((host, port))

    def hosts(self) -> set[str]:
        return {host for host, _ in self.attempts}

    def _address(self, address: object) -> tuple[str, int | None] | None:
        if isinstance(address, tuple) and len(address) >= 2:
            port = address[1] if isinstance(address[1], int) else None
            return str(address[0]), port
        return None  # a unix socket path (str or bytes), or something unexpected

    def handle(self, event: str, args: tuple) -> None:
        """Called for every audit event while this guard is active; raises to block."""
        if event in ("socket.connect", "socket.sendto", "socket.sendmsg"):
            address = args[1] if len(args) > 1 else None
            host_port = self._address(address)
            if host_port is None:
                return  # unix socket
            self.events.append(event)
            self.attempts.append(host_port)
            if host_port not in self._allowed:
                raise NetworkBlocked(f"network blocked: {event} {host_port}")
        elif event in ("socket.getaddrinfo", "socket.gethostbyname", "socket.gethostbyaddr"):
            host = args[0] if args else None
            local = _is_loopback_name if event == "socket.gethostbyaddr" else _literal_or_localhost
            if local(host):
                return
            self.events.append(event)
            port = args[1] if event == "socket.getaddrinfo" and len(args) > 1 else None
            self.attempts.append((str(host), port if isinstance(port, int) else None))
            raise NetworkBlocked(f"name lookup blocked: {event} {host}")
        elif event == "socket.getnameinfo":
            host_port = self._address(args[0] if args else None)
            if host_port is not None and _is_loopback_name(host_port[0]):
                return
            self.events.append(event)
            self.attempts.append(host_port or ("?", None))
            raise NetworkBlocked(f"name lookup blocked: {event}")
        elif event in ("subprocess.Popen", "os.system", "os.exec", "os.posix_spawn"):
            self.events.append(event)
            self.attempts.append((f"<{event}>", None))
            raise NetworkBlocked(f"starting a program is blocked: {event}")


_active_guard: NetworkGuard | None = None


def _audit_hook(event: str, args: tuple) -> None:
    guard = _active_guard
    if guard is not None and event.startswith(
        ("socket.", "subprocess.Popen", "os.system", "os.exec", "os.posix_spawn")
    ):
        guard.handle(event, args)


# Audit hooks cannot be removed, so one is installed once; it does nothing unless a test has
# switched a guard on with the network_guard fixture.
sys.addaudithook(_audit_hook)


@pytest.fixture
def network_guard() -> Iterator[NetworkGuard]:
    """Block outbound connections, lookups and subprocesses for one test; record the attempts."""
    global _active_guard
    guard = NetworkGuard()
    _active_guard = guard
    try:
        yield guard
    finally:
        _active_guard = None
