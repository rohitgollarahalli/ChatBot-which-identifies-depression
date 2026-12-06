"""Lisa makes no network connection unless an Ollama server is configured.

Every test here runs with outbound connections blocked and recorded (``network_guard`` in
conftest.py). See "How this is checked" in docs/privacy.md.
"""

import io
import sys

import pytest

from lisa_companion import cli, history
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
    assert ("example.com", 80) in network_guard.attempts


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


def test_research_stopwords_fall_back_offline(network_guard, monkeypatch):
    import nltk

    from lisa_companion.research import preprocessing

    def not_found(*args, **kwargs):
        raise LookupError("stopwords not installed")

    monkeypatch.setattr(preprocessing, "_stop_words", None)
    monkeypatch.setattr(nltk.data, "find", not_found)
    # The corpus reader may already be loaded by an earlier test; make it behave as if absent.
    monkeypatch.setattr(nltk.corpus.stopwords, "words", not_found)
    words = preprocessing._get_stop_words()
    assert words == frozenset(preprocessing._FALLBACK_STOPWORDS)
    assert not preprocessing.has_full_stop_words()
    monkeypatch.setattr(preprocessing, "_stop_words", None)  # do not leak the fallback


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
