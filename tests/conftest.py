import contextlib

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
