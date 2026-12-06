"""``LISA_COUNTRY`` is the default country; ``--country`` wins; bad values never hide help."""

import io
import sys

import pytest

from lisa_companion import cli
from lisa_companion.helplines import FIND_A_HELPLINE


def test_env_sets_the_default_country(monkeypatch, capsys):
    monkeypatch.setenv("LISA_COUNTRY", "GB")
    assert cli.main(["helplines"]) == 0
    out = capsys.readouterr().out
    assert "Samaritans: call 116 123" in out and "999" in out


def test_env_accepts_lowercase_spaces_and_uk(monkeypatch, capsys):
    monkeypatch.setenv("LISA_COUNTRY", " uk ")
    cli.main(["helplines"])
    assert "116 123" in capsys.readouterr().out


def test_flag_beats_env(monkeypatch, capsys):
    monkeypatch.setenv("LISA_COUNTRY", "GB")
    cli.main(["helplines", "--country", "AU"])
    out = capsys.readouterr().out
    assert "13 11 14" in out and "116 123" not in out


def test_empty_env_is_ignored(monkeypatch, capsys):
    monkeypatch.setenv("LISA_COUNTRY", "  ")
    cli.main(["helplines"])
    captured = capsys.readouterr()
    assert "988" in captured.out and captured.err == ""


@pytest.mark.parametrize("bad", ["ZZ", "Atlantis", "G B"])
def test_invalid_env_says_so_in_one_line_and_keeps_crisis_numbers(monkeypatch, capsys, bad):
    monkeypatch.setenv("LISA_COUNTRY", bad)
    assert cli.main(["helplines"]) == 0
    captured = capsys.readouterr()
    err_lines = [line for line in captured.err.splitlines() if line.strip()]
    assert len(err_lines) == 1 and "LISA_COUNTRY" in err_lines[0]
    assert "988" in captured.out and FIND_A_HELPLINE in captured.out
    assert "local emergency number" in captured.out


def test_invalid_env_in_chat_matches_invalid_flag(monkeypatch, capsys):
    outs = []
    for argv, env in ((["chat"], "ZZ"), (["chat", "--country", "ZZ"], None)):
        if env:
            monkeypatch.setenv("LISA_COUNTRY", env)
        else:
            monkeypatch.delenv("LISA_COUNTRY", raising=False)
        monkeypatch.setattr(sys, "stdin", io.StringIO("I want to kill myself\nbye\n"))
        assert cli.main(argv) == 0
        outs.append(capsys.readouterr().out)
    from lisa_companion.helplines import crisis_message

    assert all(crisis_message("ZZ") in out for out in outs)
    assert FIND_A_HELPLINE in outs[0] and "local emergency number" in outs[0]


def test_blank_flag_falls_back_to_env(monkeypatch, capsys):
    monkeypatch.setenv("LISA_COUNTRY", "GB")
    cli.main(["helplines", "--country", ""])
    assert "116 123" in capsys.readouterr().out


def test_invalid_env_does_not_stop_a_valid_flag(monkeypatch, capsys):
    monkeypatch.setenv("LISA_COUNTRY", "ZZ")
    cli.main(["helplines", "--country", "GB"])
    captured = capsys.readouterr()
    assert "116 123" in captured.out
    assert "LISA_COUNTRY" not in captured.err


def test_chat_crisis_message_uses_env_country(monkeypatch, capsys):
    monkeypatch.setenv("LISA_COUNTRY", "GB")
    monkeypatch.setattr(sys, "stdin", io.StringIO("I want to kill myself\nbye\n"))
    cli.main(["chat"])
    out = capsys.readouterr().out
    assert "116 123" in out and "In the US" not in out


def test_checkin_crisis_uses_env_country(monkeypatch, capsys):
    monkeypatch.setenv("LISA_COUNTRY", "AU")
    monkeypatch.setattr(sys, "stdin", io.StringIO("1\n" * 9 + "3\n" + "\n" * 5))
    cli.main(["checkin", "--measure", "phq9"])
    out = capsys.readouterr().out
    assert "13 11 14" in out


def test_web_settings_get_env_country(monkeypatch):
    from lisa_companion.web import launch

    captured = {}

    def fake_run(command, **kwargs):
        captured.update(kwargs.get("env") or {})
        import subprocess

        return subprocess.CompletedProcess(command, 0)

    monkeypatch.setattr(launch, "streamlit_available", lambda: True)
    monkeypatch.setattr(launch.subprocess, "run", fake_run)
    monkeypatch.setenv("LISA_COUNTRY", "ie")
    assert cli.main(["web"]) == 0
    assert captured.get("LISA_WEB_COUNTRY") == "IE"
