"""Opt-in, local check-in reminders: ``lisa remind``.

Nothing is installed unless you pass ``--install``. A reminder is one scheduled desktop
notification from your own computer's scheduler (systemd user timer on Linux, launchd on
macOS; Windows gets copy-paste Task Scheduler commands). Lisa runs no background process, makes
no network calls and sends nothing anywhere. ``--off`` removes it.

The notification text is a fixed string with no user input in it, and it deliberately does not
name any condition, because notifications can show on a lock screen.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from lisa_companion.helplines import crisis_reminder

LABEL = "com.lisa.checkin"
UNIT = "lisa-checkin"
TITLE = "Lisa"
MESSAGE = "Whenever you are ready, you can do a check-in: run lisa checkin. No rush."
PLATFORMS = ("linux", "macos", "windows")
DISCLAIMER = "Lisa is a program, not a person. A reminder is only a nudge, not a diagnosis."


@dataclass(frozen=True)
class Schedule:
    label: str
    describe: str
    systemd: str  # OnCalendar value
    launchd: tuple[dict[str, int], ...]
    windows: tuple[tuple[str, str], ...]  # (task name suffix, schtasks schedule arguments)


SCHEDULES = {
    "1w": Schedule(
        "1w",
        "every Monday at 10:00",
        "Mon *-*-* 10:00:00",
        ({"Weekday": 1, "Hour": 10, "Minute": 0},),
        (("", "/SC WEEKLY /D MON /MO 1"),),
    ),
    "2w": Schedule(
        "2w",
        "on the 1st and 15th of each month at 10:00",
        "*-*-01,15 10:00:00",
        ({"Day": 1, "Hour": 10, "Minute": 0}, {"Day": 15, "Hour": 10, "Minute": 0}),
        (("-1", "/SC MONTHLY /D 1"), ("-15", "/SC MONTHLY /D 15")),
    ),
    "4w": Schedule(
        "4w",
        "on the 1st of each month at 10:00",
        "*-*-01 10:00:00",
        ({"Day": 1, "Hour": 10, "Minute": 0},),
        (("", "/SC MONTHLY /D 1"),),
    ),
}
DEFAULT_EVERY = "2w"


def parse_every(text: str) -> Schedule:
    """Return the schedule for 1w, 2w or 4w (monthly); anything else is an error."""
    try:
        return SCHEDULES[text.strip().lower()]
    except KeyError:
        raise ValueError(
            f"--every must be one of {', '.join(SCHEDULES)} (weekly, twice a month, monthly)"
        ) from None


def detect_platform() -> str | None:
    if sys.platform.startswith("linux"):
        return "linux"
    if sys.platform == "darwin":
        return "macos"
    if sys.platform in ("win32", "cygwin"):
        return "windows"
    return None


def _config_home() -> Path:
    xdg = os.environ.get("XDG_CONFIG_HOME")
    return Path(xdg) if xdg and Path(xdg).is_absolute() else Path.home() / ".config"


def systemd_dir() -> Path:
    return _config_home() / "systemd" / "user"


def plist_path() -> Path:
    return Path.home() / "Library" / "LaunchAgents" / f"{LABEL}.plist"


def render_systemd(schedule: Schedule) -> tuple[str, str]:
    service = f"""[Unit]
Description=Lisa check-in reminder (local, opt-in; remove with: lisa remind --off)

[Service]
Type=oneshot
ExecStart=notify-send "{TITLE}" "{MESSAGE}"
"""
    timer = f"""[Unit]
Description=Lisa check-in reminder timer ({schedule.describe})

[Timer]
OnCalendar={schedule.systemd}
Persistent=true

[Install]
WantedBy=timers.target
"""
    return service, timer


def render_launchd(schedule: Schedule) -> str:
    intervals = "\n".join(
        "    <dict>\n"
        + "".join(f"      <key>{k}</key><integer>{v}</integer>\n" for k, v in item.items())
        + "    </dict>"
        for item in schedule.launchd
    )
    script = f'display notification "{MESSAGE}" with title "{TITLE}"'
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key><string>{LABEL}</string>
  <key>ProgramArguments</key>
  <array>
    <string>/usr/bin/osascript</string>
    <string>-e</string>
    <string>{script}</string>
  </array>
  <key>StartCalendarInterval</key>
  <array>
{intervals}
  </array>
</dict>
</plist>
"""


def windows_commands(schedule: Schedule) -> tuple[list[str], list[str]]:
    """(create, delete) commands to paste into a Command Prompt. Not run by Lisa.

    schtasks allows one day of the month per task, so "twice a month" is two tasks.
    """
    popup = (
        "powershell -NoProfile -WindowStyle Hidden -Command "
        '\\"Add-Type -AssemblyName PresentationFramework; '
        f"[System.Windows.MessageBox]::Show('{MESSAGE}','{TITLE}')\\\""
    )
    create, delete = [], []
    for suffix, args in schedule.windows:
        name = f"{UNIT}{suffix}"
        create.append(f'schtasks /Create /F /TN "{name}" {args} /ST 10:00 /TR "{popup}"')
        delete.append(f'schtasks /Delete /TN "{name}" /F')
    return create, delete


Runner = Callable[[list[str]], int]


def _run(cmd: list[str]) -> int:
    try:
        return subprocess.run(cmd, check=False, capture_output=True, timeout=30).returncode
    except (OSError, subprocess.SubprocessError):
        return 127


def _uid() -> int:
    return os.getuid()


def _intro(schedule: Schedule) -> list[str]:
    return [
        DISCLAIMER,
        f"Reminder: a local desktop notification {schedule.describe}.",
        "It runs on this computer only. Nothing is sent anywhere.",
        "",
    ]


def cmd_remind(
    *,
    every: str = DEFAULT_EVERY,
    install: bool = False,
    off: bool = False,
    platform: str | None = None,
    country: str | None = None,
    write: Callable[[str], None] = print,
    run: Runner = _run,
) -> int:
    """Print (default), install or remove (``off``) the reminder; returns an exit code.

    After the setup, a short helplines reminder for ``country`` is shown. The notification
    text itself stays short and does not change.
    """
    try:
        schedule = parse_every(every)
    except ValueError as exc:
        write(f"lisa: {exc}")
        return 2
    target = platform or detect_platform()
    if target is None:
        write("lisa: reminders are not supported on this system.")
        return 2
    here = detect_platform()
    if (install or off) and target != here:
        write(f"lisa: --install and --off only work for this computer ({here}), not {target}.")
        return 2
    if target == "windows":
        code = _windows(schedule, off, install, write)
    elif off:
        code = _remove(target, write, run)
    elif not install:
        code = _preview(target, schedule, write)
    else:
        code = _install(target, schedule, write, run)
    write("")
    write(crisis_reminder(country))
    return code


def _windows(schedule: Schedule, off: bool, install: bool, write: Callable[[str], None]) -> int:
    create, delete = windows_commands(schedule)
    if install or off:
        write("lisa: on Windows Lisa never changes Task Scheduler itself. Copy the command below.")
    for line in _intro(schedule):
        write(line)
    if off:
        write("Turn the reminder off by pasting this into Command Prompt:")
        for cmd in _all_deletes():
            write(f"  {cmd}")
    else:
        write("To turn it on, paste this into Command Prompt:")
        for cmd in create:
            write(f"  {cmd}")
        write("If you had set this up before with another --every, remove the old tasks first:")
        for cmd in _all_deletes():
            write(f"  {cmd}")
    write("(These commands were written from Microsoft's documentation and not tested on Windows.)")
    return 0


def _all_deletes() -> list[str]:
    return [f'schtasks /Delete /TN "{UNIT}{n}" /F' for n in ("", "-1", "-15")]


def _preview(target: str, schedule: Schedule, write: Callable[[str], None]) -> int:
    for line in _intro(schedule):
        write(line)
    write("Nothing has been changed. To turn it on, run: lisa remind --install")
    write("To turn it off again: lisa remind --off")
    write("")
    if target == "linux":
        service, timer = render_systemd(schedule)
        write(f"--- {systemd_dir() / (UNIT + '.service')}\n{service}")
        write(f"--- {systemd_dir() / (UNIT + '.timer')}\n{timer}")
    else:
        write(f"--- {plist_path()}\n{render_launchd(schedule)}")
    return 0


def _install(target: str, schedule: Schedule, write: Callable[[str], None], run: Runner) -> int:
    for line in _intro(schedule):
        write(line)
    if target == "linux":
        if shutil.which("notify-send") is None:
            write(
                "Note: notify-send was not found, so no notification will appear until you "
                "install it (package libnotify-bin or libnotify)."
            )
        if shutil.which("systemctl") is None:
            write("lisa: systemctl was not found, so no timer can be set up here. Nothing changed.")
            write("You can use your calendar app instead.")
            return 1
        service, timer = render_systemd(schedule)
        directory = systemd_dir()
        previous = _snapshot([directory / f"{UNIT}.service", directory / f"{UNIT}.timer"])
        directory.mkdir(parents=True, exist_ok=True)
        (directory / f"{UNIT}.service").write_text(service, encoding="utf-8")
        (directory / f"{UNIT}.timer").write_text(timer, encoding="utf-8")
        steps = [
            ["systemctl", "--user", "daemon-reload"],
            ["systemctl", "--user", "enable", "--now", f"{UNIT}.timer"],
            ["systemctl", "--user", "restart", f"{UNIT}.timer"],  # pick up a changed schedule
        ]
    else:
        path = plist_path()
        previous = _snapshot([path])
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(render_launchd(schedule), encoding="utf-8")
        domain = f"gui/{_uid()}"
        steps = [
            ["launchctl", "bootout", f"{domain}/{LABEL}"],  # replace an older copy; may fail
            ["launchctl", "bootstrap", domain, str(path)],
        ]
    failed = False
    for step in steps:
        code = run(step)
        if code != 0 and step[1] == "bootstrap":  # bootout may still be finishing; try once more
            code = run(step)
        if code != 0 and step[1] != "bootout":
            failed = True
            write(f"lisa: `{' '.join(step)}` did not succeed (exit {code}).")
    if failed:
        if previous:  # keep an earlier working reminder rather than leave the user with none
            for f, data in previous.items():
                f.write_bytes(data)
            for step in steps[:-1] if target == "linux" else steps[1:]:
                run(step)
            write("The scheduler did not accept the change; your earlier reminder was put back.")
        else:
            write("The scheduler did not accept the reminder, so Lisa is removing its files again.")
            if _remove(target, lambda _line: None, run) != 0:
                write("It may still be loaded; to be sure, run: lisa remind --off")
        return 1
    write("Reminder is on. Turn it off any time with: lisa remind --off")
    return 0


def _snapshot(files: list[Path]) -> dict[Path, bytes]:
    return {f: f.read_bytes() for f in files if f.is_file()}


def _remove(target: str, write: Callable[[str], None], run: Runner) -> int:
    """Stop the job, then delete its files. Say so plainly if the scheduler would not stop it."""
    if target == "linux":
        directory = systemd_dir()
        files = [directory / f"{UNIT}.timer", directory / f"{UNIT}.service"]
        stop = ["systemctl", "--user", "disable", "--now", f"{UNIT}.timer"]
        manual = " ".join(stop)
    else:
        files = [plist_path()]
        stop = ["launchctl", "bootout", f"gui/{_uid()}/{LABEL}"]
        manual = " ".join(stop)
    existed = any(f.exists() for f in files)
    stopped = run(stop) == 0
    for f in files:
        if f.exists():
            f.unlink()
    if target == "linux" and existed:
        run(["systemctl", "--user", "daemon-reload"])
    if existed and not stopped:
        write("Lisa deleted the reminder files, but the scheduler would not confirm it stopped.")
        write(f"To be sure, run: {manual}")
        return 1
    write("Reminder turned off and its files removed." if existed else "No Lisa reminder found.")
    return 0
