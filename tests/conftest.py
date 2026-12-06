import contextlib
import ipaddress
import sys
from collections.abc import Callable, Iterator
from importlib import resources
from types import CodeType, FrameType, FunctionType
from typing import Any

import pytest

# The research corpora are unlicensed third-party text, so they ship in git checkouts only,
# never in the sdist or wheel (#40). Tests that read them carry @pytest.mark.needs_corpora
# and skip when they are missing. tests/test_packaging.py fails if a checkout lacks them.
CORPUS_FILES = ("depressed.txt", "not_depressed.txt", "neutral_goemotions.tsv")


def corpora_present() -> bool:
    data = resources.files("lisa_companion.research") / "data"
    return all((data / name).is_file() for name in CORPUS_FILES)


def pytest_collection_modifyitems(config, items):
    if corpora_present():
        return
    skip = pytest.mark.skip(
        reason="research corpora are not shipped in the sdist or wheel; run from a git checkout"
    )
    for item in items:
        if "needs_corpora" in item.keywords:
            item.add_marker(skip)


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
def no_country_default(monkeypatch):
    """A LISA_COUNTRY in the developer's shell must not change test results."""
    monkeypatch.delenv("LISA_COUNTRY", raising=False)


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


def _text(host: object) -> str:
    """A host as text: bytes are decoded, so they are recorded as 'x.org', not "b'x.org'"."""
    if isinstance(host, bytes | bytearray):
        return bytes(host).decode("latin-1")
    return str(host)


def _literal_or_localhost(host: object) -> bool:
    # Deliberately strict: only the exact name "localhost" and addresses that ipaddress parses
    # count as local. Other spellings of the same machine ("127.1", "localhost.", an IP given
    # as bytes) are over-blocked on purpose; a guard that wrongly allows is worse than one that
    # makes a test spell the address out.
    if host is None or _text(host) == "localhost":
        return True
    try:
        ipaddress.ip_address(_text(host).split("%", 1)[0])
    except ValueError:
        return False
    return True


def _is_loopback_name(host: object) -> bool:
    """For reverse lookups, where even an address literal goes to a DNS server unless local."""
    if _text(host) == "localhost":
        return True
    try:
        return ipaddress.ip_address(_text(host).split("%", 1)[0]).is_loopback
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
            return _text(address[0]), port
        return None  # a unix socket path (str or bytes), or something unexpected

    def before_resolution(self, event: str, address: object) -> None:
        """Called by the socket method wrappers before C code can resolve a host name.

        ``connect(("name.invalid", 80))`` resolves the name inside C before the audit event
        fires, which would be a real DNS lookup, so a non-local name is refused here first.
        """
        host_port = self._address(address)
        if host_port is None or _literal_or_localhost(host_port[0]):
            return  # unix socket, or an address the audit hook will judge
        self.events.append(event)
        self.attempts.append(host_port)
        raise NetworkBlocked(f"network blocked before name lookup: {event} {host_port}")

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
            self.attempts.append((_text(host), port if isinstance(port, int) else None))
            raise NetworkBlocked(f"name lookup blocked: {event} {host}")
        elif event == "socket.getnameinfo":
            host_port = self._address(args[0] if args else None)
            if host_port is not None and _is_loopback_name(host_port[0]):
                return
            self.events.append(event)
            self.attempts.append(host_port or ("?", None))
            raise NetworkBlocked(f"name lookup blocked: {event}")
        elif event == "ctypes.dlopen" and _importing():
            return  # numpy and others load libc while being imported; see _importing
        elif event in _PROGRAM_EVENTS:
            # Starting a program, forking, or loading native code could open a connection that
            # this hook cannot see (the child process or the C code has no hook).
            self.events.append(event)
            self.attempts.append((f"<{event}>", None))
            raise NetworkBlocked(f"starting a program or native code is blocked: {event}")


_active_guard: NetworkGuard | None = None


def _code_objects(code: CodeType) -> Iterator[CodeType]:
    yield code
    for const in code.co_consts:
        if isinstance(const, CodeType):
            yield from _code_objects(const)


def _importlib_code() -> frozenset[CodeType]:
    """Every code object of Python's own import machinery (the real ones, not by name)."""
    import importlib._bootstrap as bootstrap
    import importlib._bootstrap_external as external

    found: set[CodeType] = set()
    for module in (bootstrap, external):
        for value in vars(module).values():
            funcs = [value] if isinstance(value, FunctionType) else []
            if isinstance(value, type):
                funcs += [v for v in vars(value).values() if isinstance(v, FunctionType)]
            for func in funcs:
                found.update(_code_objects(func.__code__))
    return frozenset(found)


_IMPORTLIB_CODE = _importlib_code()


def _importing() -> bool:
    """True while Python's import machinery is on the stack.

    numpy calls ctypes.CDLL(None) when it is first imported, and a test may be the first to
    import it. So *loading* a library (``ctypes.dlopen``, ``ctypes.dlsym``) is allowed during an
    import, and calling into one (``ctypes.call_function``) never is. The check compares the
    real code objects of importlib, not file names, so code compiled with a made-up
    "<frozen importlib...>" name does not pass.
    """
    frame: FrameType | None = sys._getframe(1)
    while frame is not None:
        if frame.f_code in _IMPORTLIB_CODE:
            return True
        frame = frame.f_back
    return False


_PROGRAM_EVENTS = (
    "subprocess.Popen",
    "os.system",
    "os.exec",
    "os.posix_spawn",
    "os.spawn",
    "os.fork",
    "os.forkpty",
    "ctypes.dlopen",
    "ctypes.dlsym",
    "ctypes.dlsym/handle",
    "ctypes.call_function",
)


def _audit_hook(event: str, args: tuple) -> None:
    guard = _active_guard
    if guard is not None and (event.startswith("socket.") or event in _PROGRAM_EVENTS):
        guard.handle(event, args)


# Audit hooks cannot be removed, so one is installed once; it does nothing unless a test has
# switched a guard on with the network_guard fixture.
sys.addaudithook(_audit_hook)


def _wrap_socket_methods(monkeypatch: pytest.MonkeyPatch, guard: NetworkGuard) -> None:
    import socket

    def wrap(name: str, event: str, pick: Callable[[tuple, dict], object]) -> None:
        original = getattr(socket.socket, name)

        def wrapper(self: socket.socket, *args: Any, **kwargs: Any) -> Any:
            guard.before_resolution(event, pick(args, kwargs))
            return original(self, *args, **kwargs)

        monkeypatch.setattr(socket.socket, name, wrapper)

    wrap("connect", "socket.connect", lambda a, k: a[0] if a else k.get("address"))
    wrap("connect_ex", "socket.connect", lambda a, k: a[0] if a else k.get("address"))
    wrap("sendto", "socket.sendto", lambda a, k: a[-1] if a else k.get("address"))
    wrap("sendmsg", "socket.sendmsg", lambda a, k: a[3] if len(a) > 3 else k.get("address"))


@pytest.fixture
def network_guard(monkeypatch: pytest.MonkeyPatch) -> Iterator[NetworkGuard]:
    """Block outbound connections, lookups and subprocesses for one test; record the attempts."""
    global _active_guard
    guard = NetworkGuard()

    # subprocess.Popen emits an audit event, but multiprocessing's "spawn" start method calls
    # _posixsubprocess.fork_exec directly and emits none, so that call is refused here too.
    def refuse_fork_exec(*args: object, **kwargs: object) -> int:
        guard.events.append("_posixsubprocess.fork_exec")
        guard.attempts.append(("<_posixsubprocess.fork_exec>", None))
        raise NetworkBlocked("starting a program is blocked: _posixsubprocess.fork_exec")

    try:
        import _posixsubprocess
        import subprocess

        monkeypatch.setattr(_posixsubprocess, "fork_exec", refuse_fork_exec)
        if hasattr(subprocess, "_fork_exec"):
            monkeypatch.setattr(subprocess, "_fork_exec", refuse_fork_exec)
    except ImportError:  # Windows
        pass
    _wrap_socket_methods(monkeypatch, guard)
    _active_guard = guard
    try:
        yield guard
    finally:
        _active_guard = None
