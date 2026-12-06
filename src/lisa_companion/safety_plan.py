"""A personal safety plan in the style of the Stanley-Brown Safety Planning Intervention.

``lisa safety-plan create | edit | show | delete``, and the offer to show the plan when the
crisis screen fires (``offer_plan``). The plan is stored encrypted in the same vault as the
check-in history (see ``vault.py``) and is protected by the same passphrase, so it is never
written to disk as plain text.

Source of the structure: Stanley B, Brown GK. Safety Planning Intervention: A Brief
Intervention to Mitigate Suicide Risk. Cognitive and Behavioral Practice. 2012;19(2):256-264.
The paper describes six components, in this order: recognition of warning signs; internal
coping strategies; socialization strategies for distraction and support; social contacts for
assistance in resolving suicidal crises; professional and agency contacts to help resolve
suicidal crises; and means restriction. The authors' site (https://suicidesafetyplan.com/)
words the steps as: recognize warning signs; employ internal coping strategies; use social
contacts as a distraction; contact family or friends who may help; contact professionals or
professional services; make the environment safer.

Licensing: the authors' Safety Plan Template is copyrighted. The copies of its notice we
found (for example from Monterey County, CA, and the Suicide Prevention Lifeline) say
individual use is allowed and that changes to the form need the authors' written permission;
suicidesafetyplan.com itself states no terms. So none of the template's text is copied here:
the section titles and prompts below are written in Lisa's own words, and Lisa describes
the feature as "in the style of" the intervention. It is not the official template, is not
endorsed by the authors, and is not a clinical use of the intervention, which is meant to be
completed with a trained clinician.

Safety rules for this module: Lisa adds no advice. Every item in a shown plan is the user's
own text (apart from the helplines, which come from ``helplines.py``), the prompts only ask
questions, and the offer after the crisis screen never replaces the helplines, which are
always shown first.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from lisa_companion import vault
from lisa_companion.helplines import crisis_reminder, helpline_lines
from lisa_companion.history import (
    NOTHING_SAVED_NOTE,
    ReadPass,
    _default_getpass,
    _err,
    _interrupted,
    _new_passphrase,
    _stdin_is_tty,
    _unlock,
)
from lisa_companion.vault import Vault, VaultError

Read = Callable[[str], str]
Write = Callable[[str], None]

NOT_A_CRISIS_SERVICE = "Lisa is not a crisis service and cannot give advice about your plan."
SUGGEST_CREATE = (
    "If you would like, you can write a personal safety plan for another time: "
    "lisa safety-plan create"
)
OFFER_PROMPT = "\nWant to see your safety plan? (y/N): "
NO_PLAN_YET = (
    "You have not saved a safety plan yet. When you feel up to it, you can write one with: "
    "lisa safety-plan create"
)


@dataclass(frozen=True)
class Section:
    key: str  # the key used in the stored plan
    title: str
    prompt: str


# Titles and prompts are our own wording. See the module docstring for the licensing note.
SECTIONS: tuple[Section, ...] = (
    Section(
        "warning_signs",
        "Warning signs",
        "What tells you that things may be getting worse for you? Thoughts, feelings, "
        "situations or behaviours you have noticed in yourself.",
    ),
    Section(
        "coping",
        "Things I can do on my own",
        "What can you do by yourself that has helped you get through hard moments before?",
    ),
    Section(
        "distraction",
        "People and places that help me think of something else",
        "Which people, or which places, make it easier to take your mind off things?",
    ),
    Section(
        "people",
        "People I can ask for help",
        "Who could you tell that you are struggling? Add names and how to reach them.",
    ),
    Section(
        "professionals",
        "Professionals and services I can contact in a crisis",
        "Who could you contact in a crisis? Add your own doctor, therapist or clinic, with "
        "phone numbers. What you add is kept next to the helplines Lisa has verified for your "
        "country, which are always shown with your plan.",
    ),
    Section(
        "environment",
        "Making my surroundings safer",
        "Is there anything around you that could make a crisis more dangerous? What could "
        "you do about it, or who could help you do it?",
    ),
)
_TITLES = {s.key: s.title for s in SECTIONS}

HEADER = "Your personal safety plan"
FOOTER = (
    "This plan is in your own words. " + NOT_A_CRISIS_SERVICE + " If you are in immediate "
    "danger, call your local emergency number."
)
ONE_PER_LINE = (
    "Type one item per line. Press Enter on an empty line when you are done. Press Enter "
    "straight away to skip this part."
)
CLEAR_HINT = "Type - on its own line to empty this part."


class Cancelled(Exception):
    """Input ended or the user pressed Ctrl-C: nothing is saved."""


def clean_entry(text: str) -> str:
    """One plan item: printable characters only, trimmed, and not longer than the vault allows."""
    return "".join(ch for ch in text if ch.isprintable()).strip()[: vault.MAX_ENTRY_CHARS]


def _ask_entries(
    section: Section, current: list[str] | None, read: Read, write: Write
) -> list[str] | None:
    """Ask for one section. ``None`` means skip (keep what is there)."""
    write(f"\n{section.title}\n{section.prompt}")
    if current:
        write("Now saved here:")
        for item in current:
            write(f"  - {item}")
    write(ONE_PER_LINE + (" " + CLEAR_HINT if current else ""))
    if current:
        write("Anything you type replaces what is saved in this part.")
    entries: list[str] = []
    while True:
        if len(entries) >= vault.MAX_PLAN_ENTRIES:
            write(f"That's the limit for this section ({vault.MAX_PLAN_ENTRIES}). Moving on.")
            break
        try:
            raw = read("> ")
        except (EOFError, KeyboardInterrupt):
            raise Cancelled from None
        if raw.strip() == "":
            break
        if raw.strip() == "-" and not entries:
            return []
        item = clean_entry(raw)
        if item:
            entries.append(item)
    if not entries:
        return None
    return entries


def format_plan(plan: dict[str, list[str]], country: str | None = None) -> list[str]:
    """The plan as lines of text, under fixed titles.

    The professionals part always starts with the helplines Lisa has verified for ``country``
    (current data, never a copy saved earlier), followed by the user's own items. Every
    other item is the user's own text.
    """
    out = [HEADER]
    for section in SECTIONS:
        out.append(f"\n{section.title}")
        items = [f"  - {item}" for item in plan.get(section.key) or []]
        if section.key == "professionals":
            items = [*helpline_lines(country), *items]
        out.extend(items or ["  (left blank)"])
    out.append(f"\n{FOOTER}")
    return out


def _open_for_write(
    getpass: ReadPass, write: Write, directory: Path | None
) -> tuple[Vault | None, str | None, bool]:
    """Unlock the existing vault, or ask for a new passphrase (the file is made later).

    Returns (vault, new passphrase, ok).
    """
    if Vault.exists(directory):
        opened = _unlock(getpass, write, directory)
        return opened, None, opened is not None
    write(
        "This creates an encrypted file on this computer, protected by a passphrase you "
        "choose. It is the same file and passphrase as your check-in history."
    )
    passphrase = _new_passphrase(getpass, write)
    return None, passphrase, passphrase is not None


def _save(
    opened: Vault | None,
    passphrase: str | None,
    plan: dict[str, list[str]],
    directory: Path | None,
    kdf: vault.Kdf | None,
) -> None:
    if opened is None:
        assert passphrase is not None
        opened = Vault.create(passphrase, directory, kdf)
    opened.set_safety_plan(plan)


def cmd_write(
    creating: bool,
    country: str | None,
    read: Read = input,
    getpass: ReadPass | None = None,
    write: Write = print,
    directory: Path | None = None,
    kdf: vault.Kdf | None = None,
) -> int:
    """``lisa safety-plan create`` (``creating``) or ``edit``. Skipping a part is allowed."""
    getpass = getpass or _default_getpass
    try:
        write(
            "This helps you write a personal safety plan, in the style of the Stanley-Brown "
            "Safety Planning Intervention. " + NOT_A_CRISIS_SERVICE + " Nothing is saved "
            "until the end."
        )
        opened, passphrase, ok = _open_for_write(getpass, write, directory)
        if not ok:
            write(NOTHING_SAVED_NOTE)
            return 1
        current = opened.safety_plan() if opened is not None else None
        if creating and current is not None:
            write("You already have a safety plan. Change it with: lisa safety-plan edit")
            return 1
        if not creating and current is None:
            write("There is no safety plan to edit yet. Write one with: lisa safety-plan create")
            return 1
        plan: dict[str, list[str]] = {k: list(v) for k, v in (current or {}).items()}
        write("You can skip any part. Press Ctrl-C at any time to leave without saving.")
        entered = False
        try:
            for section in SECTIONS:
                got = _ask_entries(section, plan.get(section.key), read, write)
                if got is not None:
                    plan[section.key] = got
                    entered = True
        except Cancelled:
            _interrupted(write)
            write(NOTHING_SAVED_NOTE)
            return 1
        if not entered:
            write("Nothing to save.")
            return 1
        if not any(plan.values()):
            write("All sections are empty. Use `lisa safety-plan delete` to remove the plan.")
            return 1
        _save(opened, passphrase, plan, directory, kdf)
    except VaultError as exc:
        _err(str(exc))
        write(NOTHING_SAVED_NOTE)
        return 1
    except (EOFError, KeyboardInterrupt):
        _interrupted(write)
        write(NOTHING_SAVED_NOTE)
        return 1
    write("Your safety plan was saved (encrypted). Show it with: lisa safety-plan show")
    return 0


def cmd_show(
    country: str | None,
    getpass: ReadPass | None = None,
    write: Write = print,
    directory: Path | None = None,
) -> int:
    getpass = getpass or _default_getpass
    try:
        if not Vault.exists(directory):
            write("No safety plan saved yet. " + SUGGEST_CREATE)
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
    plan = opened.safety_plan()
    if plan is None:
        write(NO_PLAN_YET)
        return 0
    for line in format_plan(plan, country):
        write(line)
    write(f"\n{crisis_reminder(country)}")
    return 0


def cmd_delete(
    yes: bool,
    read: Read = input,
    getpass: ReadPass | None = None,
    write: Write = print,
    directory: Path | None = None,
) -> int:
    """Remove the plan. The passphrase is needed so that saved check-ins stay in the file."""
    getpass = getpass or _default_getpass
    try:
        if not Vault.exists(directory):
            write("No safety plan to delete.")
            return 0
        opened = _unlock(getpass, write, directory)
        if opened is None:
            return 1
        if opened.safety_plan() is None:
            write("No safety plan to delete.")
            return 0
        if not yes:
            write(
                "This permanently deletes your safety plan. Your saved check-in history, "
                "if any, is kept."
            )
            try:
                typed = read("Type DELETE to confirm: ")
            except (EOFError, KeyboardInterrupt):
                write("")
                typed = ""
            if typed.strip() != "DELETE":
                write("Not deleted.")
                return 1
        opened.clear_safety_plan()
    except VaultError as exc:
        _err(str(exc))
        return 1
    except (EOFError, KeyboardInterrupt):
        _interrupted(write)
        return 1
    write("Deleted.")
    write(vault.DELETE_NOTE)
    return 0


def offer_plan(
    country: str | None = None,
    read: Read = input,
    write: Write = print,
    getpass: ReadPass | None = None,
    directory: Path | None = None,
    interactive: bool | None = None,
) -> str | None:
    """After the helplines have been shown: offer the user's own plan, or point to ``create``.

    Never raises and never gets in the way: a declined offer, a wrong passphrase, a missing
    terminal or an unreadable file all end quietly, and the helplines (already shown) stay
    the first thing on screen. The passphrase is only asked for in an interactive terminal.

    The question is asked once and only ``y`` or ``yes`` means yes. Any other line is a
    decline. If it is more than a plain no (it could be the user's next message, perhaps
    about their crisis), it is returned so the caller can treat it as the next message
    instead of losing it. ``None`` means nothing is left over.
    """
    getpass = getpass or _default_getpass
    try:
        if not Vault.exists(directory):
            write("\n" + SUGGEST_CREATE)
            return None
        if interactive is None:
            interactive = _stdin_is_tty()
        if not interactive:
            return None
        answer = read(OFFER_PROMPT)
        word = answer.strip().lower()
        if word not in ("y", "yes"):
            return None if word in ("", "n", "no") else answer
        opened = _unlock(getpass, write, directory)
        if opened is None:
            write("The plan could not be opened. The helplines above are still here for you.")
            return None
        plan = opened.safety_plan()
        if plan is None:
            write(NO_PLAN_YET)
            return None
        for line in format_plan(plan, country):
            write(line)
    except (VaultError, OSError):
        write("The plan could not be opened. The helplines above are still here for you.")
    except (EOFError, KeyboardInterrupt):
        _interrupted(write)
    return None
