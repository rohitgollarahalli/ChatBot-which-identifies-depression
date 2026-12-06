import plistlib
import stat

import pytest

from lisa_companion import cli, remind
from lisa_companion.helplines import crisis_reminder


@pytest.fixture
def homes(tmp_path, monkeypatch):
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(home / ".config"))
    monkeypatch.setattr(remind.shutil, "which", lambda n: f"/usr/bin/{n}")
    return home


class Recorder:
    def __init__(self, code=0):
        self.calls, self.code = [], code

    def __call__(self, cmd):
        self.calls.append(cmd)
        return self.code


def go(**kw):
    out = []
    kw.setdefault("run", Recorder())
    code = remind.cmd_remind(write=out.append, **kw)
    return code, "\n".join(out), kw["run"]


def test_default_is_a_dry_run_that_changes_nothing(homes):
    code, out, run = go(platform="linux")
    assert code == 0 and run.calls == []
    assert "Nothing has been changed" in out and "Lisa is a program, not a person" in out
    assert "OnCalendar=*-*-01,15 10:00:00" in out
    assert not (homes / ".config").exists()


def test_off_by_default_cli_changes_nothing(homes, capsys):
    assert cli.main(["remind"]) == 0
    assert "Nothing has been changed" in capsys.readouterr().out
    assert not (homes / ".config").exists() and not (homes / "Library").exists()


@pytest.mark.parametrize("bad", ["", "3w", "daily", "0w", "2", "-1w", "2w; rm -rf ~"])
def test_bad_every_is_rejected(bad, homes):
    code, out, run = go(every=bad, platform="linux")
    assert code == 2 and "--every must be one of" in out and run.calls == []


@pytest.mark.parametrize(
    "every,expected", [("1w", "Mon *-*-* 10:00:00"), ("4w", "*-*-01 10:00:00")]
)
def test_schedules(every, expected):
    assert remind.render_systemd(remind.parse_every(every))[1].count(f"OnCalendar={expected}") == 1


def test_linux_install_writes_units_and_enables(homes, monkeypatch):
    monkeypatch.setattr(remind, "detect_platform", lambda: "linux")
    monkeypatch.setattr(remind.shutil, "which", lambda _n: "/usr/bin/notify-send")
    code, out, run = go(install=True, every="1w", platform="linux")
    d = homes / ".config" / "systemd" / "user"
    assert code == 0
    assert "Mon *-*-* 10:00:00" in (d / "lisa-checkin.timer").read_text()
    service = (d / "lisa-checkin.service").read_text()
    assert service.count("ExecStart=notify-send") == 1 and remind.MESSAGE in service
    assert run.calls == [
        ["systemctl", "--user", "daemon-reload"],
        ["systemctl", "--user", "enable", "--now", "lisa-checkin.timer"],
        ["systemctl", "--user", "restart", "lisa-checkin.timer"],
    ]
    assert "lisa remind --off" in out
    assert not stat.S_IMODE((d / "lisa-checkin.timer").stat().st_mode) & 0o002


def test_linux_install_warns_without_notify_send(homes, monkeypatch):
    monkeypatch.setattr(remind, "detect_platform", lambda: "linux")
    monkeypatch.setattr(
        remind.shutil, "which", lambda n: "/bin/systemctl" if n == "systemctl" else None
    )
    code, out, _ = go(install=True, platform="linux")
    assert code == 0 and "notify-send was not found" in out


def test_linux_scheduler_failure_is_reported_and_off_cleans_up(homes, monkeypatch):
    monkeypatch.setattr(remind, "detect_platform", lambda: "linux")
    code, out, _ = go(install=True, platform="linux", run=Recorder(code=1))
    assert code == 1 and "did not accept" in out
    assert not list((homes / ".config" / "systemd" / "user").iterdir())  # rolled back
    assert go(install=True, platform="linux")[0] == 0
    code, out, run = go(off=True, platform="linux")
    assert code == 0 and "turned off" in out
    assert not list((homes / ".config" / "systemd" / "user").iterdir())
    assert ["systemctl", "--user", "disable", "--now", "lisa-checkin.timer"] in run.calls


def test_off_says_so_when_the_scheduler_will_not_stop(homes, monkeypatch):
    monkeypatch.setattr(remind, "detect_platform", lambda: "linux")
    go(install=True, platform="linux")
    code, out, _ = go(off=True, platform="linux", run=Recorder(code=1))
    assert code == 1 and "systemctl --user disable --now lisa-checkin.timer" in out


def test_off_still_asks_the_scheduler_when_files_are_gone(homes, monkeypatch):
    monkeypatch.setattr(remind, "detect_platform", lambda: "linux")
    code, out, run = go(off=True, platform="linux")
    assert code == 0 and "No Lisa reminder found" in out
    assert ["systemctl", "--user", "disable", "--now", "lisa-checkin.timer"] in run.calls


def test_install_without_systemctl_changes_nothing(homes, monkeypatch):
    monkeypatch.setattr(remind, "detect_platform", lambda: "linux")
    monkeypatch.setattr(remind.shutil, "which", lambda n: None)
    code, out, run = go(install=True, platform="linux")
    assert code == 1 and run.calls == [] and not (homes / ".config").exists()


def test_off_when_nothing_installed(homes, monkeypatch):
    monkeypatch.setattr(remind, "detect_platform", lambda: "linux")
    code, out, _ = go(off=True, platform="linux")
    assert code == 0 and "No Lisa reminder found" in out


def test_macos_install_and_off(homes, monkeypatch):
    monkeypatch.setattr(remind, "detect_platform", lambda: "macos")
    monkeypatch.setattr(remind, "_uid", lambda: 501)
    code, _, run = go(install=True, platform="macos")
    path = homes / "Library" / "LaunchAgents" / "com.lisa.checkin.plist"
    data = plistlib.loads(path.read_bytes())
    assert code == 0 and data["Label"] == "com.lisa.checkin"
    assert data["ProgramArguments"][0] == "/usr/bin/osascript"
    assert data["StartCalendarInterval"] == [
        {"Day": 1, "Hour": 10, "Minute": 0},
        {"Day": 15, "Hour": 10, "Minute": 0},
    ]
    assert ["launchctl", "bootstrap", "gui/501", str(path)] in run.calls
    code, out, run = go(off=True, platform="macos")
    assert code == 0 and not path.exists()
    assert ["launchctl", "bootout", "gui/501/com.lisa.checkin"] in run.calls


def test_macos_bootout_failure_on_first_install_is_not_an_error(homes, monkeypatch):
    monkeypatch.setattr(remind, "detect_platform", lambda: "macos")
    monkeypatch.setattr(remind, "_uid", lambda: 501)

    def run(cmd):
        return 3 if cmd[1] == "bootout" else 0

    assert go(install=True, platform="macos", run=run)[0] == 0


def test_windows_only_prints_instructions(homes, monkeypatch):
    monkeypatch.setattr(remind, "detect_platform", lambda: "windows")
    code, out, run = go(install=True, every="1w", platform="windows")
    assert code == 0 and run.calls == []
    assert "never changes Task Scheduler" in out
    assert 'schtasks /Create /F /TN "lisa-checkin" /SC WEEKLY /D MON /MO 1' in out
    assert 'schtasks /Delete /TN "lisa-checkin" /F' in out
    assert '-Command \\"Add-Type' in out and out.count('\\"') == 2  # inner quotes escaped
    code, out, _ = go(every="2w", platform="windows")
    assert '/TN "lisa-checkin-1" /SC MONTHLY /D 1 ' in out
    assert '/TN "lisa-checkin-15" /SC MONTHLY /D 15 ' in out
    assert "/D 1,15" not in out


def test_cannot_install_for_another_platform(homes, monkeypatch):
    monkeypatch.setattr(remind, "detect_platform", lambda: "linux")
    code, out, run = go(install=True, platform="macos")
    assert code == 2 and run.calls == []
    assert not (homes / "Library").exists()


def test_install_and_off_together_is_an_error(capsys):
    with pytest.raises(SystemExit):
        cli.main(["remind", "--install", "--off"])


def test_notification_text_is_gentle_and_names_no_condition():
    text = remind.MESSAGE.lower()
    for word in ("depress", "anxi", "suicid", "overdue", "missed", "streak", "must", "should"):
        assert word not in text
    assert "no rush" in text
    assert '"' not in remind.MESSAGE and "'" not in remind.MESSAGE and "$" not in remind.MESSAGE


def test_unsupported_platform(homes, monkeypatch):
    monkeypatch.setattr(remind, "detect_platform", lambda: None)
    assert go()[0] == 2


def test_no_network_or_subprocess_in_preview(homes, network_guard):
    assert go(platform="linux")[0] == 0
    assert network_guard.attempts == []


def test_failed_reinstall_keeps_the_earlier_reminder(homes, monkeypatch):
    monkeypatch.setattr(remind, "detect_platform", lambda: "linux")
    go(install=True, every="1w", platform="linux")
    timer = homes / ".config" / "systemd" / "user" / "lisa-checkin.timer"
    before = timer.read_bytes()
    code, out, _ = go(install=True, every="4w", platform="linux", run=Recorder(code=1))
    assert code == 1 and "earlier reminder was put back" in out
    assert timer.read_bytes() == before


# --- helplines (#57) ---------------------------------------------------------


def test_default_country_shows_the_generic_us_line(homes, monkeypatch, capsys):
    monkeypatch.delenv("LISA_COUNTRY", raising=False)
    assert cli.main(["remind"]) == 0
    out = capsys.readouterr().out
    assert out.rstrip().endswith(crisis_reminder(None)) and "988" in out


@pytest.mark.parametrize("flags", [[], ["--install"], ["--off"]])
def test_given_country_helplines_end_preview_install_and_off(homes, monkeypatch, capsys, flags):
    monkeypatch.setattr(remind, "detect_platform", lambda: "linux")
    monkeypatch.setattr(remind, "_run", Recorder())
    monkeypatch.setattr(remind.shutil, "which", lambda n: None)
    cli.main(["remind", "--country", "nz", *flags])
    out = capsys.readouterr().out
    assert out.rstrip().endswith(crisis_reminder("NZ")) and "1737" in out and "988" not in out


def test_windows_output_also_ends_with_the_helplines_line(homes, capsys):
    cli.main(["remind", "--platform", "windows", "--country", "GB"])
    assert capsys.readouterr().out.rstrip().endswith(crisis_reminder("GB"))


def test_country_comes_from_the_environment_and_flag_wins(homes, monkeypatch, capsys):
    monkeypatch.setenv("LISA_COUNTRY", "GB")
    cli.main(["remind"])
    assert crisis_reminder("GB") in capsys.readouterr().out
    cli.main(["remind", "--country", "AU"])
    out = capsys.readouterr().out
    assert crisis_reminder("AU") in out and crisis_reminder("GB") not in out


def test_unknown_country_is_reported_and_gets_the_generic_help(homes, monkeypatch, capsys):
    monkeypatch.delenv("LISA_COUNTRY", raising=False)
    assert cli.main(["remind", "--country", "ZZ"]) == 0
    captured = capsys.readouterr()
    assert "no verified helplines for country 'ZZ'" in captured.err
    assert captured.out.rstrip().endswith(crisis_reminder("ZZ"))
    assert "findahelpline.com" in captured.out


def test_help_lists_the_country_option(capsys):
    with pytest.raises(SystemExit):
        cli.main(["remind", "--help"])
    assert "--country" in capsys.readouterr().out


def test_failing_install_keeps_its_exit_code_and_still_shows_helplines(homes, monkeypatch):
    monkeypatch.setattr(remind, "detect_platform", lambda: "linux")
    code, out, _ = go(install=True, platform="linux", country="NZ", run=Recorder(code=1))
    assert code == 1 and out.rstrip().endswith(crisis_reminder("NZ"))


@pytest.mark.parametrize("raw", ["uk", " GB "])
def test_uk_alias_and_spaces_give_the_gb_line(homes, monkeypatch, capsys, raw):
    monkeypatch.delenv("LISA_COUNTRY", raising=False)
    cli.main(["remind", "--country", raw])
    assert capsys.readouterr().out.rstrip().endswith(crisis_reminder("GB"))
