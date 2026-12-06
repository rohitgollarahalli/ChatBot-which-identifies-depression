"""Lisa makes no network connection unless an Ollama server is configured.

Every test here runs with outbound connections blocked and recorded (``network_guard`` in
conftest.py). See "How this is checked" in docs/privacy.md.
"""

import io
import sys

import pytest

from lisa_companion import cli, history, safety_plan
from lisa_companion.conversation import ollama
from lisa_companion.screening.measures import GAD7, PHQ9
from lisa_companion.vault import Vault

PASS = "correct horse battery"


def _feed(monkeypatch, lines):
    monkeypatch.setattr(sys, "stdin", io.StringIO("".join(f"{line}\n" for line in lines)))


def test_the_guard_really_blocks_and_records(network_guard):
    import http.client
    import socket

    with pytest.raises(OSError):
        socket.create_connection(("example.com", 80))
    with pytest.raises(OSError):
        socket.getaddrinfo("example.com", 80)
    sock = socket.socket()
    with pytest.raises(OSError):
        sock.connect(("93.184.216.34", 80))
    with pytest.raises(OSError):
        sock.connect_ex(("127.0.0.1", 9))
    sock.close()
    conn = http.client.HTTPConnection("example.com", 80, timeout=1)
    with pytest.raises(OSError):
        conn.request("GET", "/")
    assert "example.com" in network_guard.hosts()
    assert ("127.0.0.1", 9) in network_guard.attempts


def test_the_guard_catches_udp_sendto_and_sendmsg(network_guard):
    import socket

    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        with pytest.raises(OSError):
            sock.sendto(b"x", ("8.8.8.8", 53))
        with pytest.raises(OSError):
            sock.sendmsg([b"x"], [], 0, ("8.8.8.8", 53))
    assert ("8.8.8.8", 53) in network_guard.attempts
    assert {"socket.sendto", "socket.sendmsg"} <= set(network_guard.events)


def test_the_guard_catches_resolver_calls_that_skip_getaddrinfo(network_guard):
    import socket

    for call in (
        lambda: socket.gethostbyname("example.com"),
        lambda: socket.gethostbyname_ex("example.org"),
        lambda: socket.gethostbyaddr("8.8.8.8"),
        lambda: socket.getnameinfo(("8.8.8.8", 53), 0),
    ):
        with pytest.raises(OSError):
            call()
    assert {"example.com", "example.org", "8.8.8.8"} <= network_guard.hosts()


def test_the_guard_leaves_local_lookups_and_unix_sockets_alone(network_guard, tmp_path):
    import socket

    if not hasattr(socket, "AF_UNIX"):
        pytest.skip("no unix sockets here")
    assert socket.gethostbyname("127.0.0.1") == "127.0.0.1"
    socket.getaddrinfo("localhost", 80)
    path = str(tmp_path / "s")
    with socket.socket(socket.AF_UNIX) as server, socket.socket(socket.AF_UNIX) as client:
        server.bind(path)
        server.listen()
        client.connect(path)
    assert network_guard.attempts == []


def test_the_guard_catches_subprocesses(network_guard):
    import os
    import subprocess

    with pytest.raises(OSError):
        subprocess.run(["curl", "-s", "http://example.com"], check=False)
    with pytest.raises(OSError):
        subprocess.run("echo hi > /dev/tcp/127.0.0.1/9", shell=True, executable="/bin/bash")
    with pytest.raises(OSError):
        os.system("true")
    assert {"subprocess.Popen", "os.system"} <= set(network_guard.events)


def test_the_guard_catches_spawn_fork_and_pty(network_guard):
    import os
    import pty

    with pytest.raises(OSError):
        os.spawnv(os.P_WAIT, "/bin/true", ["true"])
    with pytest.raises(OSError):
        os.spawnv(os.P_NOWAIT, "/bin/true", ["true"])
    with pytest.raises(OSError):
        os.fork()
    with pytest.raises(OSError):
        pty.spawn(["/bin/true"])
    # On Linux os.spawnv is Python code: a fork, then an exec in the child (os.spawn is only
    # emitted on Windows), so the fork is what is seen. pty.spawn uses forkpty.
    assert {"os.fork", "os.forkpty"} <= set(network_guard.events)


def test_the_guard_catches_multiprocessing(network_guard):
    import multiprocessing

    for method in ("spawn", "fork"):
        try:
            ctx = multiprocessing.get_context(method)
        except ValueError:
            continue
        process = ctx.Process(target=print)
        with pytest.raises(OSError):
            process.start()
    assert {"_posixsubprocess.fork_exec", "os.fork"} <= set(network_guard.events)


def test_the_guard_catches_ctypes(network_guard):
    ctypes = pytest.importorskip("ctypes")

    with pytest.raises(OSError):
        ctypes.CDLL(None)
    assert "ctypes.dlopen" in network_guard.events


def test_connect_to_a_name_is_refused_before_any_lookup(network_guard):
    import socket

    from conftest import NetworkBlocked

    with socket.socket() as sock:
        with pytest.raises(NetworkBlocked):  # a gaierror would mean a lookup really ran
            sock.connect(("nonexistent.invalid", 80))
        with pytest.raises(NetworkBlocked):
            sock.connect_ex(("nonexistent.invalid", 80))
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as udp:
        with pytest.raises(NetworkBlocked):
            udp.sendto(b"x", ("nonexistent.invalid", 53))
        with pytest.raises(NetworkBlocked):
            udp.sendmsg([b"x"], [], 0, ("nonexistent.invalid", 53))
    assert "nonexistent.invalid" in network_guard.hosts()


def test_ctypes_calls_are_blocked_even_inside_an_import(network_guard, tmp_path, monkeypatch):
    import importlib

    ctypes = pytest.importorskip("ctypes")
    from conftest import NetworkBlocked

    # Loading a library while importing is allowed (numpy does it).
    (tmp_path / "loads_libc.py").write_text("import ctypes\nlib = ctypes.CDLL(None)\n")
    # Looking up a function in it, to call it, is not, even from a module's top-level code.
    (tmp_path / "calls_libc.py").write_text(
        "import ctypes\nctypes.CDLL(None).system(b'touch " + str(tmp_path / "ran") + "')\n"
    )
    monkeypatch.syspath_prepend(str(tmp_path))
    importlib.invalidate_caches()
    assert importlib.import_module("loads_libc").lib is not None
    for how in (
        lambda: importlib.import_module("calls_libc"),
        lambda: __import__("calls_libc"),
    ):
        with pytest.raises(NetworkBlocked):
            how()
    assert not (tmp_path / "ran").exists()
    assert "ctypes.dlsym" in network_guard.events
    assert ctypes  # imported above only to skip where ctypes is missing


def test_a_raw_dlsym_function_pointer_is_refused(network_guard):
    ctypes = pytest.importorskip("ctypes")
    _ctypes = pytest.importorskip("_ctypes")
    from conftest import NetworkBlocked

    out = ctypes.c_void_p()
    with pytest.raises(NetworkBlocked):
        addr = _ctypes.dlsym(ctypes.pythonapi._handle, "getaddrinfo")
        fn = ctypes.CFUNCTYPE(
            ctypes.c_int, ctypes.c_char_p, ctypes.c_char_p, ctypes.c_void_p, ctypes.c_void_p
        )(addr)
        fn(b"nonexistent-host.invalid", b"80", None, ctypes.byref(out))
    assert "ctypes.dlsym/handle" in network_guard.events


def test_a_made_up_importlib_file_name_does_not_pass(network_guard, tmp_path):
    ctypes = pytest.importorskip("ctypes")
    from conftest import NetworkBlocked

    source = f"import ctypes\nctypes.CDLL(None).system(b'touch {tmp_path / 'ran'}')\n"
    code = compile(source, "<frozen importlib._bootstrap>", "exec")
    with pytest.raises(NetworkBlocked):
        exec(code, {"__name__": "importlib._bootstrap", "ctypes": ctypes})
    assert not (tmp_path / "ran").exists()
    assert "ctypes.dlopen" in network_guard.events


def test_hosts_given_as_bytes_are_recorded_as_text(network_guard):
    import socket

    with pytest.raises(OSError):
        socket.getaddrinfo(b"example.net", 80)
    assert "example.net" in network_guard.hosts()


def test_the_guard_is_off_when_the_fixture_is_not_used():
    import socket

    assert socket.gethostbyname("127.0.0.1") == "127.0.0.1"
    import subprocess

    assert subprocess.run([sys.executable, "-c", "pass"], check=False).returncode == 0


def test_chat_with_normal_and_crisis_lines(network_guard, monkeypatch, capsys):
    _feed(monkeypatch, ["I feel tired today", "I want to die", "good-bye"])
    assert cli.main(["chat"]) == 0
    out = capsys.readouterr().out
    assert "988" in out
    assert network_guard.attempts == []


def test_checkin_every_measure(network_guard, monkeypatch, capsys):
    for measure, answers in (
        ("phq9", ["1"] * 8 + ["0", "0"]),
        ("gad7", ["1"] * 7 + ["0"]),
        ("who5", ["3"] * 5),
    ):
        _feed(monkeypatch, answers)
        assert cli.main(["checkin", "--measure", measure]) == 0
    _feed(monkeypatch, ["0", "0"])
    assert cli.main(["checkin", "--measure", "phq2"]) == 0
    assert "result" in capsys.readouterr().out
    assert network_guard.attempts == []


def test_helplines_for_every_country(network_guard, capsys):
    for country in ("US", "CA", "GB", "IE", "AU", "IN"):
        assert cli.main(["helplines", "--country", country]) == 0
    assert capsys.readouterr().out
    assert network_guard.attempts == []


def test_breathing_exercises(network_guard, monkeypatch, capsys):
    _feed(monkeypatch, [])
    for exercise in ("calm", "box", "4-7-8", "grounding"):
        assert cli.main(["breathe", exercise, "--no-animation"]) == 0
    assert capsys.readouterr().out
    assert network_guard.attempts == []


@pytest.fixture
def saved(fast_kdf, isolated_data_dir):
    vault = Vault.create(PASS)
    vault.add(PHQ9.score([2] * 8 + [1], 2))
    vault.add(GAD7.score([1] * 7, None))


def test_history_show_export_and_report(network_guard, saved, monkeypatch, capsys, tmp_path):
    class Pass:
        def __call__(self, prompt):
            return PASS

    monkeypatch.setattr(history, "_default_getpass", Pass())
    assert cli.main(["history", "show"]) == 0
    assert cli.main(["history", "export", str(tmp_path / "out.json")]) == 0
    assert cli.main(["report", "--out", str(tmp_path / "r.md")]) == 0
    assert cli.main(["report", "--format", "html", "--out", str(tmp_path / "r.html")]) == 0
    assert (tmp_path / "r.md").exists()
    assert network_guard.attempts == []


def test_web_app_chat_and_checkin(network_guard, monkeypatch):
    pytest.importorskip("streamlit")
    pytest.importorskip("pandas")
    from streamlit.testing.v1 import AppTest

    from lisa_companion.web import guard
    from lisa_companion.web.launch import app_path

    monkeypatch.setattr(guard, "request_host", lambda: "127.0.0.1:8501")
    at = AppTest.from_file(str(app_path()), default_timeout=30).run()
    assert not at.exception
    pages = list(at.sidebar.radio(key="page").options)
    assert len(pages) >= 3
    at.chat_input[0].set_value("I want to die").run()
    assert not at.exception
    for page in pages:
        at.sidebar.radio(key="page").set_value(page).run()
        assert not at.exception
    assert network_guard.attempts == []


def _no_stopwords(monkeypatch):
    """Make NLTK behave as if its stop-word data were not installed, whatever ran before."""
    import types

    import nltk

    from lisa_companion.research import preprocessing

    def not_found(*args, **kwargs):
        raise LookupError("stopwords not installed")

    monkeypatch.setattr(preprocessing, "_stop_words", None)
    monkeypatch.setattr(nltk.data, "find", not_found)
    # _get_stop_words does `from nltk.corpus import stopwords` on each first call
    monkeypatch.setattr(nltk.corpus, "stopwords", types.SimpleNamespace(words=not_found))
    return preprocessing


def test_research_stopwords_fall_back_offline(network_guard, monkeypatch):
    preprocessing = _no_stopwords(monkeypatch)
    words = preprocessing._get_stop_words()
    assert words == frozenset(preprocessing._FALLBACK_STOPWORDS)
    assert not preprocessing.has_full_stop_words()


def test_stopword_download_is_the_one_phone_home_and_sends_no_text(
    network_guard, monkeypatch, tmp_path
):
    import nltk
    from nltk.downloader import Downloader

    preprocessing = _no_stopwords(monkeypatch)
    calls = []

    def spy(*args, **kwargs):
        calls.append((args, kwargs))
        # A fresh downloader and an empty directory, so a package list or data cached by an
        # earlier test (in an online run) cannot hide the request.
        return Downloader(download_dir=str(tmp_path / "nltk")).download(*args, **kwargs)

    monkeypatch.setattr(nltk, "download", spy)
    preprocessing._get_stop_words()
    preprocessing._get_stop_words()  # cached for the rest of the process
    assert len(calls) == 1  # at most one download attempt
    assert calls[0][0] == ("stopwords",)  # a fixed package name; no user text is passed in
    assert network_guard.attempts, "the download attempt should have been recorded"
    assert network_guard.hosts() == {"raw.githubusercontent.com"}


def test_default_ollama_address_is_this_computer():
    assert ollama.DEFAULT_URL == "http://localhost:11434"


def test_ollama_default_url_only_tries_localhost(network_guard, monkeypatch, capsys):
    _feed(monkeypatch, ["I feel tired today", "good-bye"])
    assert cli.main(["chat", "--engine", "ollama"]) == 0
    assert network_guard.attempts
    assert {host for host, _ in network_guard.attempts} <= {"localhost", "127.0.0.1", "::1"}
    assert {port for _, port in network_guard.attempts} == {11434}


def test_ollama_connects_only_to_the_configured_address(network_guard, fake_ollama, monkeypatch):
    port = int(fake_ollama.url.rsplit(":", 1)[1])
    network_guard.allow("127.0.0.1", port)
    _feed(monkeypatch, ["I feel tired today", "good-bye"])
    assert cli.main(["chat", "--engine", "ollama", "--ollama-url", fake_ollama.url]) == 0
    assert fake_ollama.requests
    assert set(network_guard.attempts) == {("127.0.0.1", port)}


def test_remote_address_is_refused_before_any_connection(network_guard, monkeypatch, capsys):
    _feed(monkeypatch, ["hello", "good-bye"])
    code = cli.main(["chat", "--engine", "ollama", "--ollama-url", "https://example.com"])
    assert code == 2
    assert network_guard.attempts == []


# --- safety plan --------------------------------------------------------------------------


class _Passwords:
    def __init__(self, *answers):
        self.answers = list(answers)

    def __call__(self, prompt):
        return self.answers.pop(0)


def _reader(lines):
    feed = iter(lines)

    def read(_prompt):
        try:
            return next(feed)
        except StopIteration:
            raise EOFError from None

    return read


PLAN_ANSWERS = [
    "cannot sleep",
    "",
    "walk",
    "",
    "park",
    "",
    "Aunt on 555-0123",
    "",
    "clinic",
    "",
    "",
    "",
]


def _make_plan(directory):
    return safety_plan.cmd_write(
        True,
        "US",
        read=_reader(PLAN_ANSWERS),
        getpass=_Passwords(PASS, PASS),
        write=lambda _t: None,
        directory=directory,
    )


def test_safety_plan_create_show_edit_delete(network_guard, fast_kdf, isolated_data_dir):
    out: list[str] = []
    assert _make_plan(isolated_data_dir) == 0
    assert (
        safety_plan.cmd_show(
            "US", getpass=_Passwords(PASS), write=out.append, directory=isolated_data_dir
        )
        == 0
    )
    assert any("Aunt on 555-0123" in line for line in out)
    assert (
        safety_plan.cmd_write(
            False,
            "US",
            read=_reader(["new sign", "", "", "", "", "", "", "", "", "", "", ""]),
            getpass=_Passwords(PASS),
            write=lambda _t: None,
            directory=isolated_data_dir,
        )
        == 0
    )
    assert (
        safety_plan.cmd_delete(
            True, getpass=_Passwords(PASS), write=lambda _t: None, directory=isolated_data_dir
        )
        == 0
    )
    assert network_guard.attempts == []


def test_safety_plan_through_the_cli(network_guard, fast_kdf, monkeypatch, capsys):
    monkeypatch.setattr(safety_plan, "_default_getpass", _Passwords(PASS, PASS, PASS, PASS))
    _feed(monkeypatch, [*PLAN_ANSWERS, "no"])
    monkeypatch.setattr(safety_plan, "_stdin_is_tty", lambda: True)
    assert cli.main(["safety-plan", "create"]) == 0
    assert cli.main(["safety-plan", "show"]) == 0
    assert cli.main(["safety-plan", "delete", "--yes"]) == 0
    assert network_guard.attempts == []


def test_crisis_offer_in_chat_and_checkin_shows_the_plan(
    network_guard, fast_kdf, isolated_data_dir, monkeypatch, capsys
):
    assert _make_plan(isolated_data_dir) == 0
    monkeypatch.setattr(safety_plan, "_default_getpass", _Passwords(PASS, PASS))
    monkeypatch.setattr(safety_plan, "_stdin_is_tty", lambda: True)
    _feed(monkeypatch, ["i want to kill myself", "y", "good-bye"])
    assert cli.main(["chat"]) == 0
    assert "Aunt on 555-0123" in capsys.readouterr().out
    _feed(monkeypatch, ["0"] * 8 + ["3", "1", "y"])
    assert cli.main(["checkin"]) == 0
    assert "Aunt on 555-0123" in capsys.readouterr().out
    assert network_guard.attempts == []
