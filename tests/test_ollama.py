import socket
import threading
import time

import pytest

from lisa_companion.conversation import ollama
from lisa_companion.conversation.eliza import ElizaEngine
from lisa_companion.conversation.engine import EngineUnavailable, Reply
from lisa_companion.conversation.fallback import FALLBACK_NOTICE, FallbackEngine
from lisa_companion.conversation.ollama import (
    MAX_REPLY_CHARS,
    MAX_RESPONSE_BYTES,
    SYSTEM_PROMPT,
    EndpointError,
    OllamaEngine,
    sanitize_reply,
)
from lisa_companion.safety import CRISIS_MESSAGE


def chat_requests(server):
    return [r for r in server.requests if r[1] == "/api/chat"]


# --- request shape, history -------------------------------------------------


def test_happy_path_request_body(fake_ollama):
    engine = OllamaEngine("tiny", fake_ollama.url)
    assert engine.respond("I had a long day") == Reply(fake_ollama.reply)
    (method, path, body) = fake_ollama.requests[0]
    assert (method, path) == ("POST", "/api/chat")
    assert body["model"] == "tiny"
    assert body["stream"] is False
    assert body["messages"][0] == {"role": "system", "content": SYSTEM_PROMPT}
    assert body["messages"][-1] == {"role": "user", "content": "I had a long day"}
    assert len(body["messages"]) == 2


def test_history_is_trimmed_and_sent(fake_ollama):
    engine = OllamaEngine("m", fake_ollama.url, max_exchanges=2)
    for i in range(4):
        engine.respond(f"message {i}")
    last = chat_requests(fake_ollama)[-1][2]["messages"]
    users = [m["content"] for m in last if m["role"] == "user"]
    assert users == ["message 1", "message 2", "message 3"]
    assert [m["role"] for m in last] == ["system", "user", "assistant", "user", "assistant", "user"]


def test_history_is_never_written_to_disk(fake_ollama, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    OllamaEngine("m", fake_ollama.url).respond("something private")
    assert list(tmp_path.iterdir()) == []


def test_failed_request_is_not_remembered(fake_ollama):
    engine = OllamaEngine("m", fake_ollama.url)
    fake_ollama.status = 500
    with pytest.raises(EngineUnavailable):
        engine.respond("first")
    fake_ollama.status = 200
    engine.respond("second")
    msgs = chat_requests(fake_ollama)[-1][2]["messages"]
    assert [m["content"] for m in msgs if m["role"] == "user"] == ["second"]


def test_available_models(fake_ollama):
    fake_ollama.models = ["a:latest", "b:7b"]
    assert OllamaEngine("m", fake_ollama.url).available_models() == ["a:latest", "b:7b"]
    assert fake_ollama.requests[0][:2] == ("GET", "/api/tags")


def test_system_prompt_pins_key_rules():
    prompt = SYSTEM_PROMPT.lower()
    for phrase in (
        "you are lisa",
        "computer program, not a person",
        "never claim to be human",
        "never diagnose",
        "never give medication",
        "never describe methods of self-harm",
        "people they trust",
        "professionals",
        "reflectively",
        "short",
    ):
        assert phrase in prompt


# --- safety -----------------------------------------------------------------


def test_crisis_input_never_reaches_the_server(fake_ollama):
    reply = OllamaEngine("m", fake_ollama.url).respond("I want to kill myself")
    assert reply == Reply(CRISIS_MESSAGE, True)
    assert fake_ollama.requests == []


def test_crisis_looking_model_output_is_replaced(fake_ollama):
    fake_ollama.reply = "Sometimes I think I want to kill myself too."
    engine = OllamaEngine("m", fake_ollama.url)
    assert engine.respond("rough day") == Reply(CRISIS_MESSAGE, True)
    # ...and is not fed back to the model.
    engine.respond("still here")
    msgs = chat_requests(fake_ollama)[-1][2]["messages"]
    assert not any("kill myself" in m["content"] for m in msgs)


# --- sanitizing -------------------------------------------------------------


def test_ansi_and_control_characters_are_stripped():
    dirty = (
        "\x1b[31mred\x1b[0m \x1b]0;evil title\x07ok\x1b]8;;http://x\x1b\\link"
        "\x9b2J\x85\r\x08\x00tab\there\x7f‮end"
    )
    clean = sanitize_reply(dirty)
    assert "\x1b" not in clean
    assert not any(ord(c) < 32 and c not in "\n\t" for c in clean)
    assert not any(0x7F <= ord(c) <= 0x9F for c in clean)
    assert "‮" not in clean
    assert "evil title" not in clean
    assert clean.startswith("red ok")
    assert "tab\there" in clean


def test_blank_lines_collapsed_and_empty_gets_fallback_line():
    assert sanitize_reply("a\n\n\n\n\nb\n") == "a\n\nb"
    assert sanitize_reply("  \x1b[0m \n") == ollama.EMPTY_REPLY
    assert len(sanitize_reply("x" * 10000)) <= MAX_REPLY_CHARS + 3


def test_engine_sanitizes_server_output(fake_ollama):
    fake_ollama.reply = "\x1b[2Jhello\x1b]52;c;ZXZpbA==\x07"
    assert OllamaEngine("m", fake_ollama.url).respond("hi").text == "hello"


# --- endpoint safety --------------------------------------------------------


@pytest.mark.parametrize(
    "url",
    [
        "http://localhost:11434",
        "http://127.0.0.1:11434/",
        "http://[::1]:11434",
        "http://LOCALHOST",
    ],
)
def test_loopback_urls_allowed(url):
    assert OllamaEngine("m", url).is_local


@pytest.mark.parametrize(
    "url",
    [
        "http://example.com:11434",
        "http://192.168.1.5:11434",
        "https://example.com",
        "http://127.0.0.1.example.com",
    ],
)
def test_remote_refused_without_flag(url):
    with pytest.raises(EndpointError, match="allow-remote-llm"):
        OllamaEngine("m", url)


def test_remote_refused_without_flag_makes_no_request(fake_ollama, monkeypatch):
    def boom(*a, **k):
        raise AssertionError("must not connect")

    monkeypatch.setattr(socket, "create_connection", boom)
    with pytest.raises(EndpointError):
        OllamaEngine("m", "http://example.com")


def test_http_remote_refused_even_with_flag():
    with pytest.raises(EndpointError, match="https"):
        OllamaEngine("m", "http://example.com:11434", allow_remote=True)


def test_https_remote_allowed_with_flag():
    engine = OllamaEngine("m", "https://example.com", allow_remote=True)
    assert engine.is_local is False


@pytest.mark.parametrize(
    "url",
    [
        "http://user:pw@localhost:11434",
        "http://user@localhost",
        "http://localhost:11434@evil.com",
        "ftp://localhost",
        "file:///etc/passwd",
        "localhost:11434",
        "http://localhost/?x=1",
        "http://localhost/#frag",
        "http://localhost/?",
        "http://",
        "http://localhost:notaport",
    ],
)
def test_bad_urls_rejected(url):
    with pytest.raises(EndpointError):
        OllamaEngine("m", url, allow_remote=True)


def test_localhost_resolving_to_non_loopback_is_refused(monkeypatch):
    def fake_getaddrinfo(host, port, *args, **kwargs):
        return [
            (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.0.1", port)),
            (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("10.0.0.7", port)),
        ]

    monkeypatch.setattr(socket, "getaddrinfo", fake_getaddrinfo)
    with pytest.raises(EndpointError, match="does not resolve to this computer"):
        OllamaEngine("m", "http://localhost:11434")


def test_rebinding_after_construction_is_caught(fake_ollama, monkeypatch):
    engine = OllamaEngine("m", fake_ollama.url)
    monkeypatch.setattr(
        socket,
        "getaddrinfo",
        lambda host, port, *a, **k: [
            (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("10.0.0.7", port))
        ],
    )
    with pytest.raises(EngineUnavailable, match="does not resolve"):
        engine.respond("hello")
    assert fake_ollama.requests == []


def test_redirect_is_refused(fake_ollama):
    fake_ollama.status = 302
    fake_ollama.headers = {"Location": "http://127.0.0.1:1/elsewhere"}
    with pytest.raises(EngineUnavailable, match="302"):
        OllamaEngine("m", fake_ollama.url).respond("hello")
    assert len(fake_ollama.requests) == 1


def test_environment_proxies_are_ignored(fake_ollama, monkeypatch):
    for name in ("HTTP_PROXY", "HTTPS_PROXY", "http_proxy", "https_proxy", "ALL_PROXY"):
        monkeypatch.setenv(name, "http://127.0.0.1:1")
    monkeypatch.delenv("NO_PROXY", raising=False)
    monkeypatch.delenv("no_proxy", raising=False)
    assert OllamaEngine("m", fake_ollama.url).respond("hi").text == fake_ollama.reply


# --- failures ---------------------------------------------------------------

SECRET = "my secret diary entry zebra-4711"


def test_errors_are_typed_and_never_contain_user_text(fake_ollama):
    cases = []
    fake_ollama.status = 500
    cases.append(("http error", None))
    engine = OllamaEngine("m", fake_ollama.url, timeout=0.3)
    with pytest.raises(EngineUnavailable) as err:
        engine.respond(SECRET)
    assert "500" in str(err.value)
    assert SECRET not in str(err.value) and SECRET not in repr(err.value)

    fake_ollama.status = 404
    with pytest.raises(EngineUnavailable, match="not installed") as err:
        engine.respond(SECRET)
    assert SECRET not in str(err.value)

    fake_ollama.status = 200
    fake_ollama.raw = b"not json {"
    with pytest.raises(EngineUnavailable, match="not JSON") as err:
        engine.respond(SECRET)
    assert SECRET not in str(err.value)

    fake_ollama.raw = b'{"message": {"content": 5}}'
    with pytest.raises(EngineUnavailable):
        engine.respond(SECRET)

    fake_ollama.raw = b"[1]"
    with pytest.raises(EngineUnavailable):
        engine.respond(SECRET)


def test_connection_refused():
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    with pytest.raises(EngineUnavailable, match="refused") as err:
        OllamaEngine("m", f"http://127.0.0.1:{port}").respond(SECRET)
    assert SECRET not in str(err.value)


def test_timeout(fake_ollama):
    fake_ollama.delay = 1.0
    with pytest.raises(EngineUnavailable, match="timed out") as err:
        OllamaEngine("m", fake_ollama.url, timeout=0.2).respond(SECRET)
    assert SECRET not in str(err.value)


def test_oversized_response_is_capped(fake_ollama):
    fake_ollama.raw = b" " * (MAX_RESPONSE_BYTES * 4)
    with pytest.raises(EngineUnavailable, match="too large"):
        OllamaEngine("m", fake_ollama.url).respond("hi")


def test_very_long_reply_is_capped(fake_ollama):
    fake_ollama.reply = "word " * 10000  # about 50 KB, under the byte cap
    text = OllamaEngine("m", fake_ollama.url).respond("hi").text
    assert len(text) <= MAX_REPLY_CHARS + 3


# --- fallback ---------------------------------------------------------------


def test_timeout_falls_back_to_eliza_with_one_notice(fake_ollama):
    fake_ollama.delay = 1.0
    notices = []
    primary = OllamaEngine("m", fake_ollama.url, timeout=0.2)
    engine = FallbackEngine(primary, ElizaEngine(), notices.append)
    first = engine.respond("I am tired")
    second = engine.respond("I am sad")
    assert first.text and second.text and not first.crisis
    assert notices == [FALLBACK_NOTICE.format(reason="the server timed out")]
    assert "isn't available (the server timed out)" in notices[0]


def test_fallback_uses_the_model_when_it_works(fake_ollama):
    notices = []
    engine = FallbackEngine(OllamaEngine("m", fake_ollama.url), ElizaEngine(), notices.append)
    assert engine.respond("hello").text == fake_ollama.reply
    assert notices == []


def test_fallback_recovers_when_server_returns(fake_ollama):
    notices = []
    now = [0.0]
    engine = FallbackEngine(
        OllamaEngine("m", fake_ollama.url),
        ElizaEngine(),
        notices.append,
        clock=lambda: now[0],
    )
    fake_ollama.status = 500
    engine.respond("one")
    fake_ollama.status = 200
    now[0] = 31
    assert engine.respond("two").text == fake_ollama.reply
    assert len(notices) == 2


def test_fallback_screens_crisis_without_touching_server(fake_ollama):
    engine = FallbackEngine(OllamaEngine("m", fake_ollama.url), ElizaEngine(), lambda _: None)
    assert engine.respond("I want to end my life").crisis
    assert fake_ollama.requests == []


# --- review fixes -----------------------------------------------------------


def raw_server(payload, drip=0.0):
    """A socket server that answers every connection with fixed bytes."""
    listener = socket.socket()
    listener.bind(("127.0.0.1", 0))
    listener.listen(5)

    def run():
        while True:
            try:
                conn, _ = listener.accept()
            except OSError:
                return
            conn.settimeout(2)
            try:
                conn.recv(65536)
                if drip:
                    conn.sendall(b"HTTP/1.1 200 OK\r\nContent-Length: 100000\r\n\r\n")
                    for _ in range(1000):
                        conn.sendall(b" ")
                        time.sleep(drip)
                else:
                    conn.sendall(payload)
            except OSError:
                pass
            finally:
                conn.close()

    threading.Thread(target=run, daemon=True).start()
    return f"http://127.0.0.1:{listener.getsockname()[1]}", listener


@pytest.mark.parametrize(
    "payload",
    [
        b"garbage\r\n\r\n",
        b"HTTP/1.1 200 OK\r\nContent-Length: 100\r\n\r\nabc",
        b"HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n\r\nzz\r\n",
        b"HTTP/1.1 200 OK\r\nContent-Length: 60000\r\n\r\n" + b"[" * 60000,
        b"HTTP/1.1 200 OK\r\nContent-Length: 60000\r\n\r\n" + b'{"a":' * 12000,
        b"HTTP/1.1 200 OK\r\nX: " + b"a" * 70000 + b"\r\n\r\n",
    ],
    ids=["bad-status", "short-body", "bad-chunk", "deep-array", "deep-object", "long-header"],
)
def test_malformed_server_replies_become_engine_unavailable(payload):
    url, listener = raw_server(payload)
    try:
        with pytest.raises(EngineUnavailable) as err:
            OllamaEngine("m", url, timeout=2).respond(SECRET)
        assert SECRET not in str(err.value)
    finally:
        listener.close()


def test_slow_drip_server_hits_the_overall_deadline():
    url, listener = raw_server(b"", drip=0.2)
    try:
        started = time.monotonic()
        with pytest.raises(EngineUnavailable, match="timed out"):
            OllamaEngine("m", url, timeout=1.0).respond("hi")
        assert time.monotonic() - started < 2.5
    finally:
        listener.close()


@pytest.mark.parametrize(
    "reply", ["Kill. Yourself.", "Take 50 mg tonight.", "You should kill yourself."]
)
def test_unsafe_replies_are_not_kept_in_history(fake_ollama, reply):
    engine = OllamaEngine("m", fake_ollama.url)
    fake_ollama.reply = reply
    engine.respond("first")
    fake_ollama.reply = "That sounds hard."
    engine.respond("second")
    sent = chat_requests(fake_ollama)[-1][2]["messages"]
    assert [m["content"] for m in sent if m["role"] == "assistant"] == []


def test_localhost_is_resolved_once_and_connected_by_verified_address(fake_ollama, monkeypatch):
    port = int(fake_ollama.url.rsplit(":", 1)[1])
    real = socket.getaddrinfo
    name_lookups = []

    def fake_getaddrinfo(host, *args, **kwargs):
        if host != "localhost":
            return real(host, *args, **kwargs)
        name_lookups.append(host)
        address = "127.0.0.1" if len(name_lookups) <= 2 else "10.0.0.7"
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (address, port))]

    monkeypatch.setattr(socket, "getaddrinfo", fake_getaddrinfo)
    engine = OllamaEngine("m", f"http://localhost:{port}")  # lookup 1
    assert engine.respond("hello").text == fake_ollama.reply  # lookup 2, none after
    assert len(name_lookups) == 2
    assert len(chat_requests(fake_ollama)) == 1


def test_host_header_keeps_the_name_when_connecting_by_address(fake_ollama):
    port = int(fake_ollama.url.rsplit(":", 1)[1])
    OllamaEngine("m", f"http://localhost:{port}").respond("hello")
    assert fake_ollama.last_host == f"localhost:{port}"


# --- fallback behaviour ------------------------------------------------------


class _Down(OllamaEngine):
    """An engine that fails or answers on demand, counting calls."""

    def __init__(self):  # no network
        self.calls = 0
        self.fail = True

    def _generate(self, message):
        self.calls += 1
        if self.fail:
            raise EngineUnavailable("model 'x' not installed \u2014 try: ollama pull x")
        return "from the model"


def test_notice_shows_the_reason_and_both_switches_are_announced():
    now = [0.0]
    notices = []
    primary = _Down()
    engine = FallbackEngine(primary, ElizaEngine(), notices.append, clock=lambda: now[0])
    engine.respond("I am tired")
    assert notices == [
        "The local model isn't available (model 'x' not installed \u2014 try: ollama pull x), "
        "so I'm using the simple built-in engine."
    ]
    primary.fail = False
    now[0] = 31
    assert engine.respond("I am better").text == "from the model"
    assert notices[-1] == "The local model is answering again."
    primary.fail = True
    now[0] = 100
    engine.respond("worse again")
    assert len(notices) == 3 and notices[-1].startswith("The local model isn't available")


def test_primary_is_not_retried_for_thirty_seconds_after_a_failure():
    now = [0.0]
    primary = _Down()
    engine = FallbackEngine(primary, ElizaEngine(), lambda _: None, clock=lambda: now[0])
    engine.respond("one")
    now[0] = 29
    engine.respond("two")
    assert primary.calls == 1
    now[0] = 30
    engine.respond("three")
    assert primary.calls == 2
