"""The interactive check-in. Input and output are injected so it can be tested.

Nothing is written to disk here. Quitting, Ctrl-C and end of input all leave without a score.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from lisa_companion.conversation.session import needs_crisis_reply
from lisa_companion.helplines import crisis_message, crisis_reminder, helpline_lines
from lisa_companion.safety import DISCLAIMER
from lisa_companion.screening.guidance import (
    NOT_A_DIAGNOSIS,
    SELF_CARE,
    SELF_CARE_HEADINGS,
    SELF_HARM_MEANING,
    SELF_HARM_NEXT_STEP,
    SelfCare,
    guidance_for,
)
from lisa_companion.screening.measures import MEASURES
from lisa_companion.screening.model import Questionnaire, Result

TALK_NOTE = (
    "The check-in is just the questionnaire. If you want to talk, run `lisa chat`. "
    "The helplines above are there any time."
)
QUIT = "q"
BACK = "b"
FIRST_QUESTION_NOTE = "This is the first question, so there is nothing to go back to."
_BACK = -1  # what ``_ask`` returns when the user asked to go back
NOTHING_SAVED = "Nothing was saved."


# The crisis message's last line differs here: the chat's "keep typing" does not fit.
YES_NO_CLOSING = "You can answer y or n below, or type q to skip it."
ITEM_CLOSING = "You can keep going with the questions, or stop at any time by typing q."
RESULT_CLOSING = "Please reach out to one of them first."


def is_self_harm_answer(q: Questionnaire, step: int, answer: int | None) -> bool:
    """True if ``answer`` to the item at 0-based position ``step`` is a self-harm answer above
    zero. The terminal and the web app both ask this, so they cannot drift apart."""
    return q.self_harm_item == step and answer is not None and answer > 0


def needs_changed_answer_reminder(result: Result, flagged: bool) -> bool:
    """True when a self-harm answer was given and later changed to zero: the crisis message
    was shown then and cannot be taken back, the result is normal, and a short helpline
    reminder must still follow it. If the final answer is above zero, the result itself is the
    crisis result and no reminder is needed."""
    return flagged and not result.self_harm


CrisisHook = Callable[[Callable[[str], str], Callable[[str], None]], str | None]


@dataclass(frozen=True)
class Outcome:
    """What a check-in produced, oldest first. ``quit`` is true if the user left (q, Ctrl-C
    or end of input) at any point, even after a result was shown. After a quit nothing is
    offered for saving, except the first result of a measure whose follow-up result is saved
    in addition (``save_after_quit``: the WHO-5 when the PHQ-9 is left unfinished)."""

    results: tuple[Result, ...]
    quit: bool
    save_after_quit: bool = False
    # a self-harm answer above zero was given, or crisis words were typed at a prompt
    self_harm_seen: bool = False

    @property
    def result(self) -> Result | None:
        """The last result shown, or ``None``."""
        return self.results[-1] if self.results else None

    @property
    def offer_save(self) -> bool:
        """Whether the caller should offer to save ``results`` (all of them, at once)."""
        return bool(self.results) and (not self.quit or self.save_after_quit)


class _Quit(Exception):
    """The user asked to leave, or input ended."""

    def __init__(self) -> None:
        super().__init__()
        self.self_harm_answered = False  # a non-zero answer to the self-harm item was given


def _ask(
    prompt: str,
    top: int,
    read: Callable[[str], str],
    write: Callable[[str], None],
    first: bool = False,
    on_text: Callable[[str], None] | None = None,
) -> int:
    """Ask one question. Returns the answer, or ``_BACK`` if the user typed ``b`` (on the first
    question there is nowhere to go, so it says so and asks again). Any other text goes to
    ``on_text`` (the crisis screen) before the usual "please type one of" line."""
    valid = ", ".join(str(n) for n in range(top + 1))
    while True:
        try:
            raw = read(prompt).strip()
        except (EOFError, KeyboardInterrupt):
            write("")
            raise _Quit from None
        if raw.lower() == QUIT:
            raise _Quit
        if raw.lower() == BACK:
            if first:
                write(FIRST_QUESTION_NOTE)
                continue
            return _BACK
        if len(raw) == 1 and raw in "0123456789"[: top + 1]:
            return int(raw)
        if on_text is not None:
            on_text(raw)
        write(f"Please type one of {valid}, or b to go back, or q to quit.")


def _show_options(options: tuple[str, ...], write: Callable[[str], None]) -> None:
    for value, label in enumerate(options):
        write(f"    {value} = {label}")


def _screen_text(
    raw: str, country: str | None, write: Callable[[str], None], closing: str = ITEM_CLOSING
) -> bool:
    """Run text typed where an answer was expected through the chat's crisis screen. On a
    match, show the same crisis message (country helplines) and return True."""
    if not needs_crisis_reply(raw):
        return False
    write("\n" + crisis_message(country, closing=closing) + "\n")
    return True


def _ask_questionnaire(
    q: Questionnaire,
    country: str | None,
    read: Callable[[str], str],
    write: Callable[[str], None],
) -> tuple[Result, bool]:
    """Ask every item (and the difficulty question). ``b`` steps back one question, over the
    difficulty question too. Returns the result of the FINAL answers and whether a self-harm
    answer above zero was given at any point: the crisis message is shown the moment such an
    answer is given and cannot be taken back, so changing it later does not undo that."""
    write(f"\n{q.name}\n{q.stem}")
    n_items = len(q.items)
    answers: list[int] = []  # answers[i] is item i+1; its length is the question being asked
    difficulty: int | None = None
    flagged = False

    def on_text(raw: str) -> None:
        nonlocal flagged
        if _screen_text(raw, country, write):
            flagged = True

    try:
        while True:
            step = len(answers)
            if step < n_items:
                write(f"\n{step + 1}. {q.items[step]}")
                _show_options(q.options, write)
                top = q.max_answer
            elif q.difficulty_question and any(answers):
                write(f"\n{q.difficulty_question}")
                _show_options(q.difficulty_options, write)
                top = len(q.difficulty_options) - 1
            else:
                break
            answer = _ask(
                f"Your answer (0-{top}, q to quit): ", top, read, write, step == 0, on_text
            )
            if answer == _BACK:
                answers.pop()  # step > 0 here, so there is an answer to drop
                continue
            if step >= n_items:
                difficulty = answer
                break
            answers.append(answer)
            if is_self_harm_answer(q, step, answer):
                # Right away, before the rest of the questions.
                flagged = True
                write("\n" + crisis_message(country, closing=ITEM_CLOSING) + "\n")
    except _Quit as quit_:
        quit_.self_harm_answered = flagged
        raise
    return q.score(answers, difficulty), flagged


@dataclass(frozen=True)
class ResultsView:
    """The parts of a results screen, so the terminal and the web app say the same things."""

    title: str  # "PHQ-9 result: 12 out of 27, Moderate"
    not_a_diagnosis: str
    difficulty_line: str | None
    meaning: str
    next_step: str
    self_care_heading: str
    self_care: tuple[SelfCare, ...]
    helplines: tuple[str, ...]  # one line each, without bullets
    disclaimer_line: str
    source_line: str
    credit: str
    crisis: str | None  # the crisis message, set when the self-harm item was above zero


def describe_results(q: Questionnaire, result: Result, country: str | None) -> ResultsView:
    """The wording of a results screen. Item 9 overrides the band's meaning and next step:
    "few or no problems" or "recheck in 2 weeks" must never be shown to someone who reported
    thoughts of self-harm."""
    guidance = guidance_for(q.id, result.band)
    percent = ""
    if q.percent_multiplier is not None:
        m = q.percent_multiplier
        percent = f" ({result.total * m} out of {result.max_total * m})"
    difficulty = None
    if result.difficulty is not None:
        label = q.difficulty_options[result.difficulty]
        difficulty = f'Difficulty these problems cause (not part of the score): "{label}".'
    return ResultsView(
        title=f"{q.name} result: {result.total} out of {result.max_total}{percent}, {result.band}",
        not_a_diagnosis=NOT_A_DIAGNOSIS,
        difficulty_line=difficulty,
        meaning=SELF_HARM_MEANING if result.self_harm else guidance.meaning,
        next_step=SELF_HARM_NEXT_STEP if result.self_harm else guidance.next_step,
        self_care_heading=SELF_CARE_HEADINGS[q.id],
        self_care=SELF_CARE,
        helplines=tuple(line.removeprefix("  - ") for line in helpline_lines(country)),
        disclaimer_line=f"{NOT_A_DIAGNOSIS} {DISCLAIMER}",
        source_line=f"{q.name} source: {q.citation}",
        credit=q.credit,
        crisis=crisis_message(country, closing=RESULT_CLOSING) if result.self_harm else None,
    )


def format_results(q: Questionnaire, result: Result, country: str | None) -> list[str]:
    """The results screen. Crisis resources open and close it when ``result.self_harm``."""
    view = describe_results(q, result, country)
    out: list[str] = []
    crisis = None if view.crisis is None else "\n" + view.crisis
    if crisis is not None:
        out.append(crisis)
    out.append(f"\n{view.title}")
    out.append(view.not_a_diagnosis)
    if view.difficulty_line is not None:
        out.append(view.difficulty_line)
    out.append(f"\nWhat it means: {view.meaning}")
    out.append(f"What to do next: {view.next_step}")
    out.append(f"\n{view.self_care_heading}")
    for tip in view.self_care:
        out.append(f"  - {tip.text} ({tip.source}: {tip.url})")
    out.append("\nIf you need to talk to someone:")
    out.extend(f"  - {line}" for line in view.helplines)
    out.append(f"\n{view.disclaimer_line}")
    out.append(f"\n{view.source_line}")
    out.append(view.credit)
    if crisis is not None:
        out.append(crisis)
    return out


def _yes(
    read: Callable[[str], str],
    write: Callable[[str], None],
    prompt: str,
    on_text: Callable[[str], None] | None = None,
) -> bool:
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
        if on_text is not None:
            on_text(raw)
        write("Please type y or n.")


def run_checkin(
    measure: str = "phq9",
    country: str | None = None,
    read: Callable[[str], str] = input,
    write: Callable[[str], None] = print,
    will_offer_save: bool = False,
) -> Result | None:
    """Like ``run_checkin_outcome`` but returns only the result (``None`` if none)."""
    return run_checkin_outcome(measure, country, read, write, will_offer_save).result


def run_checkin_outcome(
    measure: str = "phq9",
    country: str | None = None,
    read: Callable[[str], str] = input,
    write: Callable[[str], None] = print,
    will_offer_save: bool = False,
    on_crisis: CrisisHook | None = None,
) -> Outcome:
    """Run a check-in and show the result; return it with a flag for "the user left".

    This function never saves anything. After a PHQ-2 at or above its cut-point, or a WHO-5 at
    or below its cut-off, the full PHQ-9 is offered (``q`` at that prompt means no). If it is
    taken, the PHQ-9 supersedes the PHQ-2 (``results`` holds only the PHQ-9), but the WHO-5 is
    kept next to it (``results`` holds both, so the caller can save both at once). If the user
    quits during that PHQ-9, the earlier result already shown is returned; for the WHO-5 it
    can still be saved (``save_after_quit``), for the PHQ-2 nothing is offered. If a non-zero
    answer to the self-harm item was given and the user then quits, the crisis reminder is
    shown before the "not saved" line. Saving is done by the caller
    (``lisa_companion.history``) when ``offer_save`` is true.
    ``on_crisis``, if given, is called once with ``read`` and ``write`` after the helplines of
    a self-harm result (or the reminder, when the user quit after answering the self-harm
    item) have been shown, so it can offer the user's own safety plan. It never changes the
    outcome, and an error in it is ignored.
    """
    q = MEASURES[measure]
    write(DISCLAIMER)
    saved = (
        "Nothing you answer is saved unless you choose to at the end."
        if will_offer_save
        else "Nothing you answer is saved."
    )
    write(f"\n{NOT_A_DIAGNOSIS} {saved} Type b to go back one question, or q at any time to quit.")
    results: list[Result] = []
    flagged_any = False  # a self-harm answer above zero was given, even if later changed
    offered = False

    def offer() -> None:
        nonlocal offered
        if on_crisis is None or offered:
            return
        offered = True
        try:
            left = on_crisis(read, write)
        except KeyboardInterrupt:
            write("")
            return
        except Exception:  # noqa: BLE001 - the helplines are already shown; carry on
            write("")
            return
        if left is not None and left.strip():
            # The user typed something at the offer instead of answering it. The check-in
            # has no conversation to hand it to, so screen it, and say where to talk.
            if needs_crisis_reply(left):
                write(crisis_reminder(country))
            write(TALK_NOTE)

    def _acknowledge_changed_answer() -> None:
        # The crisis message was shown when the answer was first given; the final answers no
        # longer include it, so the result is normal, but the helplines are repeated here.
        write(crisis_reminder(country))
        offer()

    typed_crisis_at_yes = False

    def on_yes_text(raw: str) -> None:
        nonlocal flagged_any, typed_crisis_at_yes
        if _screen_text(raw, country, write, YES_NO_CLOSING):
            flagged_any = typed_crisis_at_yes = True

    try:
        result, flagged = _ask_questionnaire(q, country, read, write)
        flagged_any = flagged_any or flagged
        results.append(result)
        for line in format_results(q, result, country):
            write(line)
        if result.self_harm:
            offer()
        elif needs_changed_answer_reminder(result, flagged):
            _acknowledge_changed_answer()
        if result.offer_full is not None:
            full = MEASURES[result.offer_full]
            took = _yes(read, write, f"\nTake the {full.name} now? (y/n): ", on_yes_text)
            if typed_crisis_at_yes and not took:
                write(crisis_reminder(country))  # the helplines stay the last word
                offer()
            if took:
                followed, flagged = _ask_questionnaire(full, country, read, write)
                flagged_any = flagged_any or flagged
                if not q.follow_up_keeps_result:
                    results.clear()
                results.append(followed)
                for line in format_results(full, followed, country):
                    write(line)
                if followed.self_harm:
                    offer()
                elif needs_changed_answer_reminder(followed, flagged or typed_crisis_at_yes):
                    _acknowledge_changed_answer()
        return Outcome(tuple(results), quit=False, self_harm_seen=flagged_any)
    except _Quit as quit_:
        first = results[0] if results else None
        keep = first is not None and q.follow_up_keeps_result
        if first is not None and first.offer_full is not None:
            full_name = MEASURES[first.offer_full].name
            write(f"\nThe {full_name} was not completed. Your {q.name} result is above.")
        seen = flagged_any or quit_.self_harm_answered or any(r.self_harm for r in results)
        if seen:
            write(crisis_reminder(country))
            offer()
        if keep and will_offer_save:
            write(f"Your {q.name} result can still be saved.")
        else:
            write(NOTHING_SAVED)
        return Outcome(tuple(results), quit=True, save_after_quit=keep, self_harm_seen=seen)
