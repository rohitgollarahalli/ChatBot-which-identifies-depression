# Check-in reminders

Repeating a check-in every couple of weeks shows a trend, and it is easy to forget. `lisa remind`
sets up an optional, gentle reminder. It is **off by default**: until you run it with
`--install`, nothing on your computer changes. Lisa is a program, not a person, and a reminder
is only a nudge. It is not a diagnosis and it does not watch over you.

## Commands

| Command | What it does |
| --- | --- |
| `lisa remind` | Shows what a reminder would be and the exact files it would create. Changes nothing. |
| `lisa remind --every 1w\|2w\|4w` | Same, for a different schedule. `1w` is every Monday, `2w` (default) is the 1st and 15th of each month, `4w` is the 1st of each month. All at 10:00. |
| `lisa remind --install` | Creates the reminder on this computer (Linux or macOS). |
| `lisa remind --off` | Turns it off and deletes the files it made. Safe to run when there is no reminder. |
| `lisa remind --platform windows` | Preview the setup for another system (preview only). |
| `lisa remind --country CC` | Chooses the country for the helplines line shown at the end of the setup output (preview, `--install`, `--off`, and the Windows instructions; not after a usage error such as a bad `--every`). Same codes and `LISA_COUNTRY` default as the other commands; without either, the US line and findahelpline.com are shown. |

The helplines line is in the setup output only; the notification text itself stays short and does not change. Lisa is not a crisis service.

Run `lisa remind --install` again with another `--every` to change the schedule. `--every` picks calendar days, not an exact number of weeks: `2w` is the 1st and 15th, so the gap is 14 to 17 days. `--off` always asks the scheduler to stop the job, and says so (exit code 1) if files existed and the scheduler would not confirm. If you deleted the files by hand and the reminder still shows up, run `systemctl --user disable --now lisa-checkin.timer` (Linux) or `launchctl bootout gui/$(id -u)/com.lisa.checkin` (macOS).

## What it does on each system

- **Linux:** two small files in `~/.config/systemd/user/` (`lisa-checkin.service` and
  `lisa-checkin.timer`), enabled with `systemctl --user`. The notification comes from
  `notify-send` (package `libnotify-bin` on Debian and Ubuntu, `libnotify` elsewhere); Lisa warns
  if it is missing. `Persistent=true` means a reminder missed while you were logged out or the computer
  was off shows at your next login. Needs a systemd user session.
- **macOS:** one file, `~/Library/LaunchAgents/com.lisa.checkin.plist`, loaded with `launchctl`.
  The notification comes from `osascript`. macOS may ask whether to allow notifications.
- **Windows:** Lisa never changes Task Scheduler itself. `lisa remind` prints a `schtasks`
  command to paste into Command Prompt (two tasks for `2w`, since Windows allows one day of the month per task), and the ones that remove it. These commands were written
  from Microsoft's documentation and have not been tested on Windows.

If you would rather not use any of this, a calendar reminder does the same job.

## Privacy

- Local only: no network calls, no account, no telemetry. The scheduler on your own computer
  runs the notification; Lisa itself runs no background process.
- The notification is a fixed sentence, with nothing from your history or answers in it:
  "Whenever you are ready, you can do a check-in: run lisa checkin. No rush." It names no
  condition, because notifications can show on a lock screen. No streaks, no counting missed
  check-ins.
- Lisa does not know whether you did a check-in, and nothing is saved when you ignore a reminder.
  Dismiss it and nothing happens.
- The title and the files still say "Lisa", so someone who sees them can tell you use a
  check-in tool. The files are plain text and contain only that sentence and the schedule. Remove them any time
  with `lisa remind --off`, or delete them by hand.

If you are in crisis or thinking about harming yourself, please contact a helpline or emergency
services now: `lisa helplines --country CC`, or your local emergency number.
