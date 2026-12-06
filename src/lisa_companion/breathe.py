"""``lisa breathe``: short guided breathing and grounding exercises in the terminal.

The timing core is separate from the clock and the screen: ``run_exercise`` takes ``sleep``
and ``write`` functions, so tests run instantly. Output is plain text (no colour, no cursor
movement, nothing that flashes), so it works in any terminal and with a screen reader.

Lisa makes no claims that these exercises treat anything. They are common relaxation
techniques that may help you feel calmer. Nothing is saved and nothing is sent anywhere.
"""

from __future__ import annotations

import contextlib
import os
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass

from lisa_companion.helplines import crisis_reminder
from lisa_companion.screening.flow import Outcome

Write = Callable[[str], None]
Sleep = Callable[[float], None]
Read = Callable[[str], str]

BEGIN_PROMPT = "\nPress Enter to begin. "
NOT_TREATMENT = (
    "This is a relaxation exercise that may help you feel calmer. It is not a treatment. "
    "Breathe gently and never strain. If you feel dizzy or uncomfortable, stop and breathe "
    "normally. Press Ctrl-C at any time to stop."
)
NO_INPUT = "No input, so nothing was started."
STOPPED = "Stopped. That is fine. You can try again any time."
DONE = "Done. Notice how you feel now. There is no right answer."


@dataclass(frozen=True)
class Phase:
    label: str  # "Breathe in"
    seconds: int


@dataclass(frozen=True)
class Exercise:
    id: str
    name: str
    phases: tuple[Phase, ...]
    rounds: int
    max_rounds: int
    intro: str
    source: str


EXERCISES: dict[str, Exercise] = {
    "calm": Exercise(
        id="calm",
        name="Calm breathing",
        phases=(
            Phase("Breathe in through your nose", 5),
            Phase("Breathe out through your mouth", 5),
        ),
        rounds=30,  # 30 breaths of 10 seconds = 5 minutes (the NHS says at least 5)
        max_rounds=60,
        intro="Breathe in gently through your nose, letting the breath move down into your belly, "
        "then out gently through your mouth. You may not reach the full count at first.",
        source="NHS, Breathing exercises for stress: "
        "https://www.nhs.uk/mental-health/self-help/guides-tools-and-activities/"
        "breathing-exercises-for-stress/",
    ),
    "box": Exercise(
        id="box",
        name="Box breathing (4-4-4-4)",
        phases=(
            Phase("Breathe in through your nose", 4),
            Phase("Hold", 4),
            Phase("Breathe out", 4),
            Phase("Hold", 4),
        ),
        rounds=4,
        max_rounds=4,
        intro="First breathe out fully. Then follow the counts. Stay at a comfortable pace and "
        "do not strain.",
        source="Cleveland Clinic, Box breathing: https://health.clevelandclinic.org/box-breathing-benefits",
    ),
    "4-7-8": Exercise(
        id="4-7-8",
        name="4-7-8 breathing",
        phases=(
            Phase("Breathe in through your nose", 4),
            Phase("Hold gently", 7),
            Phase("Breathe out slowly through your lips", 8),
        ),
        rounds=4,
        max_rounds=4,
        intro="First breathe out fully. Rest the tip of your tongue behind your upper front teeth. "
        "You may feel a little lightheaded at first; if so, slow down or stop.",
        source="Cleveland Clinic, 4-7-8 breathing: https://health.clevelandclinic.org/4-7-8-breathing",
    ),
}

# Grounding is a prompt-and-wait exercise, not a timer.
GROUNDING_NAME = "5-4-3-2-1 grounding"
GROUNDING_INTRO = (
    "This brings your attention to what is around you right now. Take your time with each step. "
    "Perfection is not the goal; the numbers are only a guide."
)
GROUNDING_CLOSING = (
    "If anxiety keeps getting in the way of daily life, talking to a doctor or counsellor can help."
)
GROUNDING_STEPS: tuple[str, ...] = (
    "Look around and name 5 things you can see.",
    "Notice 4 things you can feel, such as your feet on the floor or your back on the chair.",
    "Notice 3 things you can hear.",
    "Notice 2 things you can smell. If you notice little, that is fine.",
    "Notice 1 thing you can taste.",
)
GROUNDING_SOURCE = (
    "Cleveland Clinic, 5-4-3-2-1 grounding technique: "
    "https://health.clevelandclinic.org/54321-grounding-technique"
)
CHOICES = (*EXERCISES, "grounding")
DEFAULT_CHOICE = "calm"

# Bands (see screening/measures.py) after which the check-in points to `lisa breathe`.
OFFER_BANDS = frozenset(
    {
        "Moderate",
        "Moderately severe",
        "Severe",
        "Low wellbeing",
        "Very low wellbeing",
        "At or above the cut-point",
    }
)
OFFER_LINE = "If it would help to slow down for a few minutes, you can run `lisa breathe`."


def rounds_problem(choice: str, rounds: int | None) -> str | None:
    """Why ``--rounds`` is not allowed for ``choice``, or ``None`` if it is fine."""
    if rounds is None:
        return None
    if choice == "grounding":
        return "--rounds does not apply to grounding"
    top = EXERCISES[choice].max_rounds
    if not 1 <= rounds <= top:
        return f"--rounds for {choice} must be a whole number from 1 to {top}"
    return None


def should_offer_after(outcome: Outcome) -> bool:
    """Offer after a check-in only if it was finished, the last completed measure was in a
    moderate-or-higher band, and no self-harm answer above zero was given anywhere in it."""
    if outcome.quit or outcome.self_harm_seen or outcome.result is None:
        return False
    return should_offer(outcome.result.band, outcome.result.self_harm)


def should_offer(band: str, self_harm: bool) -> bool:
    """Offer only after a moderate or higher band. When the self-harm item was above zero the
    crisis resources are the whole message, so nothing else is added."""
    return band in OFFER_BANDS and not self_harm


def run_exercise(
    exercise: Exercise,
    *,
    rounds: int | None = None,
    animate: bool = True,
    sleep: Sleep = time.sleep,
    write: Write = print,
    emit: Write | None = None,
) -> None:
    """Run the timed phases. ``emit`` writes without a newline (for the live countdown); it is
    only used when ``animate`` is true. Raises KeyboardInterrupt if the user presses Ctrl-C."""
    total = rounds if rounds is not None else exercise.rounds
    for number in range(1, total + 1):
        write(f"\nRound {number} of {total}")
        for phase in exercise.phases:
            if animate and emit is not None:
                emit(f"  {phase.label} ({phase.seconds}): ")
                for left in range(phase.seconds, 0, -1):
                    emit(f"{left} ")
                    sleep(1)
                emit("\n")
            else:
                write(f"  {phase.label} for {phase.seconds} seconds.")
                sleep(phase.seconds)


def run_grounding(read: Read, write: Write) -> None:
    for number, step in enumerate(GROUNDING_STEPS, start=1):
        write(f"\nStep {number} of {len(GROUNDING_STEPS)}: {step}")
        read("Press Enter when you are ready for the next step. ")


def _stdout_emit(text: str) -> None:
    sys.stdout.write(text)
    sys.stdout.flush()


def cmd_breathe(
    choice: str,
    *,
    rounds: int | None = None,
    animate: bool = True,
    country: str | None = None,
    sleep: Sleep | None = None,
    read: Read | None = None,
    write: Write = print,
    emit: Write | None = None,
) -> int:
    """Run one exercise. Ctrl-C and end of input leave cleanly with exit code 0."""
    if emit is None:
        emit = _stdout_emit
    if read is None:
        read = input
    if sleep is None:
        sleep = time.sleep  # looked up now, so tests can replace time.sleep
    grounding = choice == "grounding"
    try:
        write(GROUNDING_NAME if grounding else EXERCISES[choice].name)
        write(NOT_TREATMENT)
        write(GROUNDING_INTRO if grounding else EXERCISES[choice].intro)
        write(crisis_reminder(country))
        try:
            read(BEGIN_PROMPT)
        except EOFError:
            write("")
            write(NO_INPUT)
            return 0
        if grounding:
            run_grounding(read, write)
        else:
            run_exercise(
                EXERCISES[choice],
                rounds=rounds,
                animate=animate,
                sleep=sleep,
                write=write,
                emit=emit,
            )
        write(f"\n{DONE}")
        if grounding:
            write(GROUNDING_CLOSING)
        write(f"Source: {GROUNDING_SOURCE if grounding else EXERCISES[choice].source}")
    except (KeyboardInterrupt, EOFError):
        write("")
        write(STOPPED)
    except BrokenPipeError:
        # The reader (for example `head`) went away. Leave quietly, with no traceback.
        with contextlib.suppress(OSError, ValueError):
            os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
    return 0
