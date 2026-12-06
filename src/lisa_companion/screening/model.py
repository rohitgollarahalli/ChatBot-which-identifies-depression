"""A small, generic model of a self-report screening questionnaire.

The questionnaires built on it (PHQ-9, GAD-7, PHQ-2) are published instruments:

- PHQ-9: Kroenke K, Spitzer RL, Williams JBW. J Gen Intern Med 2001.
  https://pmc.ncbi.nlm.nih.gov/articles/PMC1495268/
- GAD-7: Spitzer RL, Kroenke K, Williams JBW, Loewe B. Arch Intern Med
  2006;166:1092-1097. https://jamanetwork.com/journals/jamainternalmedicine/fullarticle/410326
- PHQ-2: Kroenke et al. Med Care 2003. https://pubmed.ncbi.nlm.nih.gov/14583691/
- WHO-5 (a wellbeing index, not a symptom scale): see ``measures.py`` for its sources.

A score here is a screening result, never a diagnosis.
"""

from __future__ import annotations

from dataclasses import dataclass

NOTICE = "No permission required to reproduce, translate, display or distribute."
CREDIT = (
    "Developed by Drs. Robert L. Spitzer, Janet B.W. Williams, Kurt Kroenke and "
    "colleagues, with an educational grant from Pfizer Inc. " + NOTICE
)


@dataclass(frozen=True)
class Band:
    """An inclusive score range and its published label."""

    low: int
    high: int
    label: str


@dataclass(frozen=True)
class Questionnaire:
    id: str
    name: str
    stem: str
    items: tuple[str, ...]
    options: tuple[str, ...]  # the label at index n is the answer worth n points
    bands: tuple[Band, ...]
    citation: str
    notice: str = NOTICE
    credit: str = CREDIT
    # Index of the item that asks about thoughts of death or self-harm. Any answer
    # above 0 raises the self-harm flag, whatever the total.
    self_harm_item: int | None = None
    # Asked after the items, recorded, never added to the total.
    difficulty_question: str | None = None
    difficulty_options: tuple[str, ...] = ()
    # (id of the longer measure, total at which it is offered; see ``follow_up_when_low``)
    follow_up: tuple[str, int] | None = None
    # False: the follow-up is offered at or above the threshold (PHQ-2). True: at or below
    # it (WHO-5, where a low score means low wellbeing).
    follow_up_when_low: bool = False
    # Set when the published score is shown as a percentage (WHO-5: raw 0-25 times 4).
    percent_multiplier: int | None = None
    # True: a result from the longer follow-up is saved in addition to this one (WHO-5).
    # False: the follow-up's result supersedes this one (PHQ-2).
    follow_up_keeps_result: bool = False
    # Trend direction: a rising WHO-5 is better, a rising PHQ-9 or GAD-7 is worse.
    higher_is_better: bool = False

    @property
    def max_total(self) -> int:
        return (len(self.options) - 1) * len(self.items)

    def percent(self, total: int) -> int | None:
        """The 0-100 percentage of a raw ``total`` for measures published that way."""
        return None if self.percent_multiplier is None else total * self.percent_multiplier

    @property
    def max_answer(self) -> int:
        return len(self.options) - 1

    def band_for(self, total: int) -> Band:
        for band in self.bands:
            if band.low <= total <= band.high:
                return band
        raise ValueError(f"total {total} is outside the scale")  # pragma: no cover

    def score(self, answers: list[int] | tuple[int, ...], difficulty: int | None = None) -> Result:
        """Validate ``answers`` and score them. Raises ``ValueError`` on bad input."""
        if len(answers) != len(self.items):
            raise ValueError(f"{self.name} needs {len(self.items)} answers, got {len(answers)}")
        for answer in answers:
            _check(answer, self.max_answer, "answer")
        if difficulty is not None:
            if not self.difficulty_options:
                raise ValueError(f"{self.name} has no difficulty question")
            _check(difficulty, len(self.difficulty_options) - 1, "difficulty answer")
        total = sum(answers)
        self_harm = self.self_harm_item is not None and answers[self.self_harm_item] > 0
        offer = None
        if self.follow_up is not None and (
            total <= self.follow_up[1] if self.follow_up_when_low else total >= self.follow_up[1]
        ):
            offer = self.follow_up[0]
        return Result(
            measure_id=self.id,
            total=total,
            max_total=self.max_total,
            band=self.band_for(total).label,
            answers=tuple(answers),
            self_harm=self_harm,
            difficulty=difficulty,
            offer_full=offer,
        )


def _check(value: object, top: int, what: str) -> None:
    # bool is a subclass of int; True is not a valid answer.
    if type(value) is not int or not 0 <= value <= top:
        raise ValueError(f"each {what} must be a whole number from 0 to {top}, got {value!r}")


@dataclass(frozen=True)
class Result:
    measure_id: str
    total: int
    max_total: int
    band: str
    answers: tuple[int, ...]
    self_harm: bool
    difficulty: int | None = None  # recorded, never part of ``total``
    offer_full: str | None = None  # id of the longer measure to offer, if any
