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
    windows: str  # schtasks /SC and /MO arguments


SCHEDULES = {
    "1w": Schedule(
        "1w",
        "every Monday at 10:00",
        "Mon *-*-* 10:00:00",
        ({"Weekday": 1, "Hour": 10, "Minute": 0},),
        "/SC WEEKLY /D MON /MO 1",
    ),
    "2w": Schedule(
        "2w",
        "on the 1st and 15th of each month at 10:00",
        "*-*-01,15 10:00:00",
        ({"Day": 1, "Hour": 10, "Minute": 0}, {"Day": 15, "Hour": 10, "Minute": 0}),
        "/SC MONTHLY /D 1,15",
    ),
    "4w": Schedule(
        "4w",
        "on the 1st of each month at 10:00",
        "*-*-01 10:00:00",
        ({"Day": 1, "Hour": 10, "Minute": 0},),
        "/SC MONTHLY /D 1",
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


def windows_commands(schedule: Schedule) -> tuple[str, str]:
    """(create, delete) commands to paste into a Command Prompt. Not run by Lisa."""
    popup = (
        "powershell -NoProfile -WindowStyle Hidden -Command "
        '"Add-Type -AssemblyName PresentationFramework; '
        f"[System.Windows.MessageBox]::Show('{MESSAGE}','{TITLE}')\""
    )
    create = f'schtasks /Create /TN "{UNIT}" {schedule.windows} /ST 10:00 /TR "{popup}"'
    return create, f'schtasks /Delete /TN "{UNIT}" /F'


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
    write: Callable[[str], None] = print,
    run: Runner = _run,
) -> int:
    """Print (default), install (``install``) or remove (``off``) the reminder; returns an exit code."""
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
        return _windows(schedule, off, install, write)
    if off:
        return _remove(target, write, run)
    if not install:
        return _preview(target, schedule, write)
    return _install(target, schedule, write, run)


def _windows(schedule: Schedule, off: bool, install: bool, write: Callable[[str], None]) -> int:
    create, delete = windows_commands(schedule)
    if install or off:
        write("lisa: on Windows Lisa never changes Task Scheduler itself. Copy the command below.")
    for line in _intro(schedule):
        write(line)
    if off:
        write("Turn the reminder off by pasting this into Command Prompt:")
        write(f"  {delete}")
    else:
        write("To turn it on, paste this into Command Prompt:")
        write(f"  {create}")
        write("Turn it off later with:")
        write(f"  {delete}")
    write("(These commands were written from Microsoft's documentation and not tested on Windows.)")
    return 0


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
        service, timer = render_systemd(schedule)
        directory = systemd_dir()
        directory.mkdir(parents=True, exist_ok=True)
        (directory / f"{UNIT}.service").write_text(service, encoding="utf-8")
        (directory / f"{UNIT}.timer").write_text(timer, encoding="utf-8")
        steps = [
            ["systemctl", "--user", "daemon-reload"],
            ["systemctl", "--user", "enable", "--now", f"{UNIT}.timer"],
        ]
    else:
        path = plist_path()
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
        if code != 0 and step[1] != "bootout":
            failed = True
            write(f"lisa: `{' '.join(step)}` did not succeed (exit {code}).")
    if failed:
        write("The reminder files were written, but the scheduler did not accept them.")
        write("Remove them with: lisa remind --off")
        return 1
    write("Reminder is on. Turn it off any time with: lisa remind --off")
    return 0


def _remove(target: str, write: Callable[[str], None], run: Runner) -> int:
    removed = False
    if target == "linux":
        directory = systemd_dir()
        files = [directory / f"{UNIT}.timer", directory / f"{UNIT}.service"]
        if any(f.exists() for f in files):
            run(["systemctl", "--user", "disable", "--now", f"{UNIT}.timer"])
        for f in files:
            if f.exists():
                f.unlink()
                removed = True
        if removed:
            run(["systemctl", "--user", "daemon-reload"])
    else:
        path = plist_path()
        if path.exists():
            run(["launchctl", "bootout", f"gui/{_uid()}/{LABEL}"])
            path.unlink()
            removed = True
    write("Reminder turned off and its files removed." if removed else "No Lisa reminder found.")
    return 0
