"""The ``checkin --save`` and ``history`` commands. Input and output are injected for tests.

Passphrases are read with ``getpass`` (no echo), never from argv or the environment, and
only when standard input is an interactive terminal: otherwise ``getpass`` could echo them
or read them from a pipe, so the commands refuse instead. Ctrl-C and end of input leave
cleanly and change nothing.
"""

from __future__ import annotations

import getpass as _getpass
import sys
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

from lisa_companion import vault
from lisa_companion.helplines import crisis_message
from lisa_companion.screening.guidance import NOT_A_DIAGNOSIS
from lisa_companion.screening.measures import MEASURES
from lisa_companion.screening.model import Questionnaire, Result
from lisa_companion.vault import Vault, VaultError

ReadPass = Callable[[str], str]
Write = Callable[[str], None]
Read = Callable[[str], str]

MAX_TRIES = 3
NOTHING_SAVED_NOTE = "Nothing was saved."


def _err(message: str) -> None:
    print(f"lisa: {message}", file=sys.stderr)


def _stdin_is_tty() -> bool:
    """Whether a passphrase can be typed. Replaced in tests."""
    try:
        return sys.stdin is not None and sys.stdin.isatty()
    except (ValueError, OSError):
        return False


def _default_getpass(prompt: str) -> str:
    if not _stdin_is_tty():
        raise vault.NoTerminalError("A passphrase can only be typed in an interactive terminal.")
    return _getpass.getpass(prompt)


def _interrupted(write: Write) -> None:
    write("")  # finish the half-typed prompt line


def _new_passphrase(getpass: ReadPass, write: Write) -> str | None:
    """Ask twice; ``None`` after too many mistakes."""
    write(vault.NO_RECOVERY_WARNING)
    for _ in range(MAX_TRIES):
        first = getpass(f"New passphrase (at least {vault.MIN_PASSPHRASE_LENGTH} characters): ")
        try:
            vault.check_new_passphrase(first)
        except VaultError as exc:
            write(f"Not accepted: {exc}.")
            continue
        if getpass("Type it again: ") == first:
            return first
        write("The two entries did not match.")
    return None


def _unlock(getpass: ReadPass, write: Write, directory: Path | None) -> Vault | None:
    """Unlock the existing history, with a few tries. ``None`` if it could not be opened."""
    for _ in range(MAX_TRIES):
        try:
            return Vault.open(getpass("History passphrase: "), directory)
        except vault.WrongPassphraseError as exc:
            write(f"{exc}.")
        except VaultError as exc:
            _err(str(exc))
            return None
    _err("too many wrong passphrases.")
    return None


def _as_results(result: Result | Sequence[Result]) -> tuple[Result, ...]:
    return (result,) if isinstance(result, Result) else tuple(result)


def save_result(
    result: Result | Sequence[Result],
    getpass: ReadPass | None = None,
    write: Write = print,
    directory: Path | None = None,
    kdf: vault.Kdf | None = None,
) -> bool:
    """Add ``result`` (one, or several saved in one unlock) to the encrypted history, creating
    it on first use. True if saved."""
    results = _as_results(result)
    getpass = getpass or _default_getpass
    try:
        if Vault.exists(directory):
            opened = _unlock(getpass, write, directory)
            if opened is None:
                write("Nothing was saved. Your existing history file was not changed.")
                return False
            for item in results:
                opened.add(item)
        else:
            write(
                "This creates an encrypted history file on this computer, protected by a "
                "passphrase you choose."
            )
            passphrase = _new_passphrase(getpass, write)
            if passphrase is None:
                write("Nothing was saved.")
                return False
            created = Vault.create(passphrase, directory, kdf)
            for item in results:
                created.add(item)
            opened = created
    except VaultError as exc:
        _err(str(exc))
        write("Nothing was saved.")
        return False
    except (EOFError, KeyboardInterrupt):
        _interrupted(write)
        write("Nothing was saved.")
        return False
    write(f"Saved to {opened.path} (encrypted). Show it with: lisa history show")
    return True


def offer_save(
    result: Result | Sequence[Result],
    read: Read = input,
    getpass: ReadPass | None = None,
    write: Write = print,
    directory: Path | None = None,
    kdf: vault.Kdf | None = None,
) -> bool:
    """Ask once whether to save ``result`` (one or several) and do it if the answer is yes."""
    count = len(_as_results(result))
    what = "this result" if count == 1 else f"these {count} results"
    while True:
        try:
            answer = read(f"\nSave {what} to your encrypted local history? (y/n): ")
        except (EOFError, KeyboardInterrupt):
            write("")
            write("Nothing was saved.")
            return False
        answer = answer.strip().lower()
        if answer in ("y", "yes"):
            return save_result(result, getpass, write, directory, kdf)
        if answer in ("n", "no", "q"):
            write("Nothing was saved.")
            return False
        write("Please type y or n.")


# --- history commands -------------------------------------------------------------------


def _with_percent(measure: Questionnaire, total: int) -> str:
    percent = measure.percent(total)
    return str(total) if percent is None else f"{total} ({percent}%)"


def trend_lines(records: list[dict[str, Any]]) -> list[str]:
    lines = []
    for measure_id, measure in MEASURES.items():
        totals = [r["total"] for r in records if r["measure"] == measure_id]
        if len(totals) >= 2:
            direction = "higher is better" if measure.higher_is_better else "lower is better"
            shown = [_with_percent(measure, t) for t in totals]
            lines.append(f"{measure.name} ({direction}): " + " → ".join(shown))
    return lines


def format_history(
    records: list[dict[str, Any]], measure: str | None, country: str | None
) -> list[str]:
    shown = [r for r in records if measure is None or r["measure"] == measure]
    out: list[str] = []
    if any(r["self_harm"] for r in records):
        out.append(crisis_message(country) + "\n")
    if not shown:
        out.append("No saved results" + (f" for {MEASURES[measure].name}." if measure else "."))
    else:
        for r in shown:
            m = MEASURES.get(r["measure"])
            name = m.name if m else r["measure"]
            top = f"/{m.max_total}" if m else ""
            if m and m.percent(r["total"]) is not None:
                top += f" ({m.percent(r['total'])}%)"
            when = r["timestamp"].replace("T", " ").replace("+00:00", " UTC")
            flag = "  (thoughts of self-harm reported)" if r["self_harm"] else ""
            out.append(f"{when}  {name:<6} {r['total']}{top}  {r['band']}{flag}")
        trend = trend_lines(shown)
        if trend:
            out.append("")
            out.append("Trend (oldest to newest):")
            out.extend(f"  {line}" for line in trend)
    out.append("")
    out.append(f"{NOT_A_DIAGNOSIS} Talk to a health professional about any worries.")
    return out


def cmd_show(
    measure: str | None,
    country: str | None,
    getpass: ReadPass | None = None,
    write: Write = print,
    directory: Path | None = None,
) -> int:
    getpass = getpass or _default_getpass
    try:
        if not Vault.exists(directory):
            write("No saved history yet. Use `lisa checkin --save` to start one.")
            return 0
        opened = _unlock(getpass, write, directory)
    except VaultError as exc:
        _err(str(exc))
        return 1
    except (EOFError, KeyboardInterrupt):
        _interrupted(write)
        return 1
    if opened is None:
        return 1
    for line in format_history(opened.records(), measure, country):
        write(line)
    return 0


def cmd_export(
    out: Path,
    getpass: ReadPass | None = None,
    write: Write = print,
    directory: Path | None = None,
) -> int:
    getpass = getpass or _default_getpass
    try:
        if not Vault.exists(directory):
            write("No saved history yet.")
            return 1
        opened = _unlock(getpass, write, directory)
        if opened is None:
            return 1
        opened.export(out)
    except VaultError as exc:
        _err(str(exc))
        return 1
    except (EOFError, KeyboardInterrupt):
        _interrupted(write)
        return 1
    write(f"Exported to {out}. Your safety plan, if you have one, is not included.")
    write(vault.EXPORT_WARNING)
    return 0


def cmd_passphrase(
    getpass: ReadPass | None = None,
    write: Write = print,
    directory: Path | None = None,
    kdf: vault.Kdf | None = None,
) -> int:
    getpass = getpass or _default_getpass
    try:
        if not Vault.exists(directory):
            write("No saved history yet.")
            return 1
        opened = _unlock(getpass, write, directory)
        if opened is None:
            return 1
        new = _new_passphrase(getpass, write)
        if new is None:
            write("Not changed.")
            return 1
        opened.change_passphrase(new, kdf)
    except VaultError as exc:
        _err(str(exc))
        write("Not changed.")
        return 1
    except (EOFError, KeyboardInterrupt):
        _interrupted(write)
        write("Not changed.")
        return 1
    write(
        "Passphrase changed for this file. Older copies and backups of the file still open "
        "with the old passphrase."
    )
    return 0


def cmd_delete(
    yes: bool,
    read: Read = input,
    write: Write = print,
    directory: Path | None = None,
) -> int:
    try:
        folder = directory or vault.default_data_dir()
        path = folder / vault.history_file_name(folder)
        if not Vault.exists(folder):
            write("No saved history to delete.")
            return 0
    except VaultError as exc:
        _err(str(exc))
        return 1
    if not yes:
        write(
            f"This permanently deletes your saved history ({path}), and a safety plan if you "
            "saved one in it. To remove only the plan, use: lisa safety-plan delete"
        )
        try:
            typed = read("Type DELETE to confirm: ")
        except (EOFError, KeyboardInterrupt):
            write("")
            typed = ""
        if typed.strip() != "DELETE":
            write("Not deleted.")
            return 1
    try:
        vault.delete_vault(directory)
    except VaultError as exc:
        _err(str(exc))
        return 1
    write("Deleted.")
    write(vault.DELETE_NOTE)
    return 0
