"""The interactive check-in. Input and output are injected so it can be tested.

Nothing is ever written to disk. Quitting, Ctrl-C and end of input all leave without a score.
"""

from __future__ import annotations

from collections.abc import Callable

from moodcheck.helplines import crisis_message, helpline_lines
from moodcheck.safety import DISCLAIMER
from moodcheck.screening.guidance import NOT_A_DIAGNOSIS, SELF_CARE, guidance_for
from moodcheck.screening.measures import MEASURES
from moodcheck.screening.model import Questionnaire, Result

QUIT = "q"
NOTHING_SAVED = "Nothing was saved."


class _Quit(Exception):
    """The user asked to leave, or input ended."""


def _ask(prompt: str, top: int, read: Callable[[str], str], write: Callable[[str], None]) -> int:
    valid = ", ".join(str(n) for n in range(top + 1))
    while True:
        try:
            raw = read(prompt).strip()
        except (EOFError, KeyboardInterrupt):
            write("")
            raise _Quit from None
        if raw.lower() == QUIT:
            raise _Quit
        if len(raw) == 1 and raw in "0123456789"[: top + 1]:
            return int(raw)
        write(f"Please type one of {valid}, or q to quit.")


def _show_options(options: tuple[str, ...], write: Callable[[str], None]) -> None:
    for value, label in enumerate(options):
        write(f"    {value} = {label}")


def _ask_questionnaire(
    q: Questionnaire,
    country: str | None,
    read: Callable[[str], str],
    write: Callable[[str], None],
) -> Result:
    write(f"\n{q.name}\n{q.stem}")
    answers: list[int] = []
    for number, item in enumerate(q.items, start=1):
        write(f"\n{number}. {item}")
        _show_options(q.options, write)
        answer = _ask(f"Your answer (0-{q.max_answer}, q to quit): ", q.max_answer, read, write)
        answers.append(answer)
        if q.self_harm_item == number - 1 and answer > 0:
            # Right away, before the rest of the questions.
            write("\n" + crisis_message(country) + "\n")
    difficulty = None
    if q.difficulty_question and any(answers):
        write(f"\n{q.difficulty_question}")
        _show_options(q.difficulty_options, write)
        top = len(q.difficulty_options) - 1
        difficulty = _ask(f"Your answer (0-{top}, q to quit): ", top, read, write)
    return q.score(answers, difficulty)


def format_results(q: Questionnaire, result: Result, country: str | None) -> list[str]:
    """The results screen. Crisis resources open and close it when ``result.self_harm``."""
    guidance = guidance_for(q.id, result.band)
    out: list[str] = []
    crisis = "\n" + crisis_message(country)
    if result.self_harm:
        out.append(crisis)
    out.append(f"\n{q.name} result: {result.total} out of {result.max_total}, {result.band}")
    out.append(NOT_A_DIAGNOSIS)
    if result.self_harm:
        out.append(
            "You said you have had thoughts of being better off dead or of hurting yourself. "
            "That matters whatever the total: please reach out to the people above."
        )
    if result.difficulty is not None:
        label = q.difficulty_options[result.difficulty]
        out.append(f'Difficulty these problems cause (not part of the score): "{label}".')
    out.append(f"\nWhat it means: {guidance.meaning}")
    out.append(f"What to do next: {guidance.next_step}")
    out.append("\nThings that can help:")
    for tip in SELF_CARE:
        out.append(f"  - {tip.text} ({tip.source}: {tip.url})")
    out.append("\nIf you need to talk to someone:")
    out.extend(helpline_lines(country))
    out.append(f"\n{NOT_A_DIAGNOSIS} {DISCLAIMER}")
    out.append(f"\n{q.name} source: {q.citation}")
    out.append(q.credit)
    if result.self_harm:
        out.append(crisis)
    return out


def _yes(read: Callable[[str], str], write: Callable[[str], None], prompt: str) -> bool:
    while True:
        try:
            raw = read(prompt).strip().lower()
        except (EOFError, KeyboardInterrupt):
            write("")
            raise _Quit from None
        if raw in ("y", "yes"):
            return True
        if raw in ("n", "no", QUIT):
            return False
        write("Please type y or n.")


def run_checkin(
    measure: str = "phq9",
    country: str | None = None,
    read: Callable[[str], str] = input,
    write: Callable[[str], None] = print,
) -> Result | None:
    """Run a check-in and show the result; return it, or ``None`` if the user left early.

    The result is never saved. After a PHQ-2 at or above its cut-point the full PHQ-9 is
    offered, and the PHQ-9 result is returned if it is taken.
    """
    q = MEASURES[measure]
    write(DISCLAIMER)
    write(f"\n{NOT_A_DIAGNOSIS} Nothing you answer is saved. Type q at any time to quit.")
    try:
        result = _ask_questionnaire(q, country, read, write)
        for line in format_results(q, result, country):
            write(line)
        if result.offer_full is not None:
            full = MEASURES[result.offer_full]
            if _yes(read, write, f"\nTake the {full.name} now? (y/n): "):
                result = _ask_questionnaire(full, country, read, write)
                for line in format_results(full, result, country):
                    write(line)
        return result
    except _Quit:
        write(NOTHING_SAVED)
        return None
