"""``moodcheck web``: the launcher, with the subprocess mocked. Needs no browser."""

import subprocess
import sys

import pytest

from moodcheck import cli
from moodcheck.web import launch
from moodcheck.web.settings import Settings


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
    assert "0.0.0.0" not in command
    assert not kwargs.get("shell")
    assert "http://127.0.0.1:8599" in capsys.readouterr().out


def test_settings_travel_in_the_environment_not_in_files(launched, monkeypatch):
    monkeypatch.setenv("MOODCHECK_WEB_COUNTRY", "stale")
    assert cli.main(["web", "--country", "uk"]) == 0
    [(command, kwargs)] = launched
    env = kwargs["env"]
    assert env["MOODCHECK_WEB_COUNTRY"] == "GB"
    assert env["MOODCHECK_WEB_ENGINE"] == "eliza"
    assert Settings.from_env(env) == Settings(country="GB")
    assert option(command, "--server.port") == "8501"


def test_ollama_options_reach_the_app(launched, fake_ollama, capsys):
    argv = ["web", "--engine", "ollama", "--llm-model", "m1", "--ollama-url", fake_ollama.url]
    assert cli.main(argv) == 0
    env = launched[0][1]["env"]
    assert Settings.from_env(env) == Settings("ollama", "m1", fake_ollama.url, False, None)
    assert "Using the local model 'm1'" in capsys.readouterr().out


def test_remote_ollama_is_refused_before_launch(launched, capsys):
    assert cli.main(["web", "--engine", "ollama", "--ollama-url", "http://example.com"]) == 2
    assert launched == []
    assert capsys.readouterr().err.startswith("moodcheck:")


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
    assert launched[0][1]["env"]["MOODCHECK_WEB_COUNTRY"] == "ZZ"


def test_without_streamlit_it_says_how_to_install_and_exits_2(monkeypatch, capsys):
    monkeypatch.setitem(sys.modules, "streamlit", None)  # makes `import streamlit` fail
    ran = []
    monkeypatch.setattr(launch.subprocess, "run", lambda *a, **k: ran.append(a))
    assert cli.main(["web"]) == 2
    err = capsys.readouterr().err
    assert "pip install 'moodcheck[web]'" in err
    assert ran == []


def test_ctrl_c_stops_quietly(monkeypatch):
    def interrupt(*args, **kwargs):
        raise KeyboardInterrupt

    monkeypatch.setattr(launch, "streamlit_available", lambda: True)
    monkeypatch.setattr(launch.subprocess, "run", interrupt)
    assert cli.main(["web"]) == 0


def test_core_cli_does_not_import_streamlit():
    code = "import sys, moodcheck.cli as c; c.build_parser(); assert 'streamlit' not in sys.modules"
    assert subprocess.run([sys.executable, "-c", code], check=False).returncode == 0


def test_every_streamlit_flag_is_a_real_streamlit_option():
    config = pytest.importorskip("streamlit.config")
    command = launch.streamlit_command(8501)
    names = [a.removeprefix("--") for a in command if a.startswith("--") and "." in a]
    assert len(names) == 8
    for name in names:
        assert name in config._config_options_template, name
    assert config.get_option("browser.gatherUsageStats") is not None


def test_app_file_ships_with_the_package():
    assert launch.app_path().is_file()
