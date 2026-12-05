"""``lisa web``: the launcher, with the subprocess mocked. Needs no browser."""

import subprocess
import sys
from pathlib import Path

import pytest

from lisa_companion import cli
from lisa_companion.web import launch
from lisa_companion.web.settings import Settings


@pytest.fixture
def launched(monkeypatch):
    calls = []

    def fake_run(command, **kwargs):
        calls.append((command, kwargs))
        return subprocess.CompletedProcess(command, 0)

    monkeypatch.setattr(launch, "streamlit_available", lambda: True)
    monkeypatch.setattr(launch.subprocess, "run", fake_run)
    return calls


def option(command, name):
    return command[command.index(name) + 1]


def test_launch_command_is_a_safe_args_list(launched, capsys):
    assert cli.main(["web", "--port", "8599"]) == 0
    [(command, kwargs)] = launched
    assert isinstance(command, list)
    assert command[:4] == [sys.executable, "-m", "streamlit", "run"]
    assert command[4] == str(launch.app_path())
    assert option(command, "--server.address") == "127.0.0.1"
    assert option(command, "--server.port") == "8599"
    assert option(command, "--server.headless") == "true"
    assert option(command, "--browser.gatherUsageStats") == "false"
    assert option(command, "--server.enableXsrfProtection") == "true"
    assert option(command, "--server.maxUploadSize") == "1"
    assert option(command, "--global.developmentMode") == "false"
    assert option(command, "--client.toolbarMode") == "minimal"
    assert option(command, "--server.enableCORS") == "true"
    assert option(command, "--client.showErrorDetails") == "none"
    assert "0.0.0.0" not in command
    assert not kwargs.get("shell")
    assert "http://127.0.0.1:8599" in capsys.readouterr().out


def test_settings_travel_in_the_environment_not_in_files(launched, monkeypatch):
    monkeypatch.setenv("LISA_WEB_COUNTRY", "stale")
    assert cli.main(["web", "--country", "uk"]) == 0
    [(command, kwargs)] = launched
    env = kwargs["env"]
    assert env["LISA_WEB_COUNTRY"] == "GB"
    assert env["LISA_WEB_ENGINE"] == "eliza"
    assert Settings.from_env(env) == Settings(country="GB")
    assert env["LISA_WEB_PORT"] == "8501"
    assert option(command, "--server.port") == "8501"


def test_ollama_options_reach_the_app(launched, fake_ollama, capsys):
    argv = ["web", "--engine", "ollama", "--llm-model", "m1", "--ollama-url", fake_ollama.url]
    assert cli.main(argv) == 0
    env = launched[0][1]["env"]
    assert Settings.from_env(env) == Settings("ollama", "m1", fake_ollama.url, False, None, 8501)
    assert "Using the local model 'm1'" in capsys.readouterr().out


def test_remote_ollama_is_refused_before_launch(launched, capsys):
    assert cli.main(["web", "--engine", "ollama", "--ollama-url", "http://example.com"]) == 2
    assert launched == []
    assert capsys.readouterr().err.startswith("lisa:")


def test_there_is_no_way_to_listen_on_other_addresses(launched):
    for flag in ("--host", "--address", "--server.address"):
        with pytest.raises(SystemExit) as exc:
            cli.main(["web", flag, "0.0.0.0"])
        assert exc.value.code == 2
    assert launched == []


@pytest.mark.parametrize("port", ["0", "70000", "abc", "-1"])
def test_bad_port_is_a_usage_error(launched, port):
    with pytest.raises(SystemExit) as exc:
        cli.main(["web", "--port", port])
    assert exc.value.code == 2
    assert launched == []


def test_unknown_country_says_so(launched, capsys):
    assert cli.main(["web", "--country", "ZZ"]) == 0
    assert "no verified helplines for country 'ZZ'" in capsys.readouterr().err
    assert launched[0][1]["env"]["LISA_WEB_COUNTRY"] == "ZZ"


def test_without_streamlit_it_says_how_to_install_and_exits_2(monkeypatch, capsys):
    monkeypatch.setitem(sys.modules, "streamlit", None)  # makes `import streamlit` fail
    ran = []
    monkeypatch.setattr(launch.subprocess, "run", lambda *a, **k: ran.append(a))
    assert cli.main(["web"]) == 2
    err = capsys.readouterr().err
    assert "pip install 'lisa-companion[web]'" in err
    assert ran == []


def test_ctrl_c_stops_quietly(monkeypatch):
    def interrupt(*args, **kwargs):
        raise KeyboardInterrupt

    monkeypatch.setattr(launch, "streamlit_available", lambda: True)
    monkeypatch.setattr(launch.subprocess, "run", interrupt)
    assert cli.main(["web"]) == 0


def test_core_cli_does_not_import_streamlit():
    code = (
        "import sys, lisa_companion.cli as c; c.build_parser(); "
        "assert 'streamlit' not in sys.modules"
    )
    assert subprocess.run([sys.executable, "-c", code], check=False).returncode == 0


def test_every_streamlit_flag_is_a_real_streamlit_option():
    config = pytest.importorskip("streamlit.config")
    command = launch.streamlit_command(8501)
    names = [a.removeprefix("--") for a in command if a.startswith("--") and "." in a]
    assert len(names) == 10
    for name in names:
        assert name in config._config_options_template, name
    assert config.get_option("browser.gatherUsageStats") is not None


def test_app_file_ships_with_the_package():
    assert launch.app_path().is_file()
    # alone in its folder: Streamlit puts that folder on sys.path, so nothing else may live there
    assert [p.name for p in launch.app_path().parent.iterdir() if p.suffix == ".py"] == ["app.py"]


def test_child_runs_in_a_neutral_empty_directory(launched, tmp_path, monkeypatch):
    here = tmp_path / "project"
    (here / ".streamlit").mkdir(parents=True)
    (here / ".streamlit" / "config.toml").write_text("[server]\naddress = '0.0.0.0'\n")
    monkeypatch.chdir(here)
    seen = []

    def fake_run(command, **kwargs):
        cwd = Path(kwargs["cwd"])
        seen.append((cwd, cwd.is_dir(), list(cwd.iterdir())))
        return subprocess.CompletedProcess(command, 0)

    monkeypatch.setattr(launch.subprocess, "run", fake_run)
    assert cli.main(["web"]) == 0
    [(cwd, existed, content)] = seen
    assert existed and content == []
    assert cwd != here and not (cwd / ".streamlit").exists()
    assert not cwd.exists()  # removed again afterwards


def test_streamlit_and_stale_lisa_variables_are_not_inherited(launched, monkeypatch):
    monkeypatch.setenv("STREAMLIT_SERVER_ADDRESS", "0.0.0.0")
    monkeypatch.setenv("STREAMLIT_BROWSER_GATHER_USAGE_STATS", "true")
    monkeypatch.setenv("LISA_WEB_OLLAMA_URL", "http://stale:1")
    monkeypatch.setenv("LISA_WEB_COUNTRY", "stale")
    assert cli.main(["web"]) == 0
    env = launched[0][1]["env"]
    assert not [k for k in env if k.startswith("STREAMLIT_")]
    assert env["LISA_WEB_OLLAMA_URL"] == "http://localhost:11434"
    assert "LISA_WEB_COUNTRY" not in env


def test_the_port_reaches_the_app_for_the_host_check(launched):
    assert cli.main(["web", "--port", "8642"]) == 0
    assert Settings.from_env(launched[0][1]["env"]).port == 8642


@pytest.mark.parametrize(
    ("host", "port", "allowed"),
    [
        ("127.0.0.1:8501", 8501, True),
        ("localhost:8501", 8501, True),
        ("[::1]:8501", 8501, True),
        ("LOCALHOST:8501", 8501, True),
        ("evil.example:8501", 8501, False),
        ("127.0.0.1:8502", 8501, False),
        ("127.0.0.1", 8501, False),
        ("localhost.evil.example:8501", 8501, False),
        ("127.0.0.1.evil.example:8501", 8501, False),
        ("user@127.0.0.1:8501", 8501, False),
        ("127.0.0.1:8501@evil.example", 8501, False),
        ("[::1]", 8501, False),
        ("", 8501, False),
        (None, 8501, False),
    ],
)
def test_host_header_check(host, port, allowed):
    from lisa_companion.web import guard

    assert guard.host_allowed(host, port) is allowed


def test_idle_check():
    from lisa_companion.web import guard

    assert not guard.is_idle(1000.0, 1000.0 + guard.IDLE_LOCK_SECONDS - 1)
    assert guard.is_idle(1000.0, 1000.0 + guard.IDLE_LOCK_SECONDS + 1)
    assert guard.IDLE_LOCK_SECONDS == 600


@pytest.mark.parametrize(
    ("url", "shown"),
    [
        ("http://user:secret@example.com:8080/api/chat", "http://example.com:8080"),
        ("https://tok@example.com/x?y=1#z", "https://example.com"),
        ("http://[::1]:11434", "http://[::1]:11434"),
        ("http://localhost:11434/", "http://localhost:11434"),
        ("not a url", "(invalid address)"),
        ("http://a:b@", "(invalid address)"),
    ],
)
def test_display_url_hides_credentials_and_paths(url, shown):
    from lisa_companion.conversation.ollama import display_url

    assert display_url(url) == shown
    assert "secret" not in display_url(url)


def test_remote_note_shows_only_scheme_host_and_port():
    from lisa_companion.web.engine import build_engine

    settings = Settings("ollama", "m", "https://example.com:8443/some/path", True)
    _, note = build_engine(settings, lambda _t: None)
    assert "https://example.com:8443 " in note or "https://example.com:8443," in note
    assert "/some/path" not in note
