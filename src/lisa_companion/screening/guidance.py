"""Plain-language meaning and next steps for each score band.

This is information, not advice for one person, and never a diagnosis. It does not mention
treatments such as medication. Self-care points are paraphrased from the NHS and NIMH pages on
depression (checked 2026-12-05) and are offered as general wellbeing tips for any measure.
"""

from __future__ import annotations

from dataclasses import dataclass

NOT_A_DIAGNOSIS = "This is a screening score, not a diagnosis."


@dataclass(frozen=True)
class Guidance:
    meaning: str
    next_step: str


@dataclass(frozen=True)
class SelfCare:
    text: str
    source: str  # name of the page
    url: str


SELF_CARE_HEADINGS = {
    "phq9": "General wellbeing tips (paraphrased from NHS and NIMH pages on depression):",
    "phq2": "General wellbeing tips (paraphrased from NHS and NIMH pages on depression):",
    "gad7": (
        "General wellbeing tips (from NHS and NIMH pages on depression; many apply to anxiety too):"
    ),
    "who5": (
        "General wellbeing tips (from NHS and NIMH pages on depression; many apply to low "
        "mood and wellbeing in general):"
    ),
}

SELF_HARM_MEANING = (
    "You said you've had thoughts of being better off dead or of hurting yourself. "
    "That matters whatever the total score is."
)
SELF_HARM_NEXT_STEP = (
    "Please talk to someone today: a helpline below, or a doctor or mental-health "
    "professional as soon as you can."
)

_RECHECK = (
    "Keep an eye on how you feel, look after yourself, and take this check-in again "
    "in about 2 weeks."
)
_TALK = (
    "Consider talking to a doctor (a GP in the UK) or a mental-health professional about how "
    "you have been feeling."
)
_TALK_SOON = (
    "Please talk to a doctor (a GP in the UK) or a mental-health professional soon, "
    "and tell them how you have been feeling."
)

_NHS = "NHS: Overview, clinical depression"
_NHS_URL = "https://www.nhs.uk/mental-health/conditions/clinical-depression/overview/"
_NIMH = "NIMH: Depression"
_NIMH_URL = "https://www.nimh.nih.gov/health/publications/depression"

SELF_CARE: tuple[SelfCare, ...] = (
    SelfCare(
        "Be active. Regular exercise, such as a 30-minute walk, can help how you feel.",
        "NHS: Exercise for depression",
        "https://www.nhs.uk/mental-health/self-help/guides-tools-and-activities/exercise-for-depression/",
    ),
    SelfCare(
        "Keep to steady sleep and meal routines, and try to eat healthily.",
        _NIMH,
        _NIMH_URL,
    ),
    SelfCare("Stay in touch with people you trust.", _NIMH, _NIMH_URL),
    SelfCare(
        "Cut down on alcohol and avoid nicotine and other drugs; stopping smoking helps too.",
        _NHS,
        _NHS_URL,
    ),
    SelfCare(
        "Put off big life decisions until you feel better.",
        _NIMH,
        _NIMH_URL,
    ),
    SelfCare(
        "Self-help books, guided self-help and support groups are options some people find useful.",
        "NHS: Support groups",
        "https://www.nhs.uk/mental-health/conditions/depression-in-adults/support-groups/",
    ),
)

_MINIMAL = Guidance(
    "Your answers point to few or no problems over the last 2 weeks.",
    _RECHECK,
)
_MILD = Guidance(
    "Your answers point to some problems over the last 2 weeks, at a mild level.",
    _RECHECK + " If things get worse or last, talk to a doctor or mental-health professional.",
)
_MODERATE = Guidance(
    "Your answers point to a moderate level of problems over the last 2 weeks.",
    _TALK,
)
_MOD_SEVERE = Guidance(
    "Your answers point to a fairly high level of problems over the last 2 weeks.",
    _TALK,
)
_SEVERE = Guidance(
    "Your answers point to a high level of problems over the last 2 weeks.",
    _TALK_SOON,
)

_WHO5_TALK = (
    "Consider taking the PHQ-9 depression questionnaire (Lisa can offer it next), and "
    "talking to a doctor (a GP in the UK) or a mental-health professional about how you "
    "have been feeling."
)
_WHO5_TALK_SOON = (
    "Please take the PHQ-9 depression questionnaire (Lisa can offer it next), and talk to a "
    "doctor (a GP in the UK) or a mental-health professional soon about how you have been "
    "feeling."
)

_GUIDANCE: dict[tuple[str, str], Guidance] = {
    ("phq9", "Minimal"): _MINIMAL,
    ("phq9", "Mild"): _MILD,
    ("phq9", "Moderate"): _MODERATE,
    ("phq9", "Moderately severe"): _MOD_SEVERE,
    ("phq9", "Severe"): _SEVERE,
    ("gad7", "Minimal"): _MINIMAL,
    ("gad7", "Mild"): _MILD,
    ("gad7", "Moderate"): _MODERATE,
    ("gad7", "Severe"): _SEVERE,
    ("who5", "Above the low-wellbeing cut-off"): Guidance(
        "Your answers are above the WHO-5 score (50 out of 100) at or below which a "
        "depression questionnaire is suggested. That points to better wellbeing over the "
        "last two weeks.",
        _RECHECK,
    ),
    ("who5", "Low wellbeing"): Guidance(
        "Your answers are at or below 50 out of 100, the WHO-5 score at or below which a "
        "depression questionnaire is suggested. That points to low wellbeing over the last "
        "two weeks.",
        _WHO5_TALK,
    ),
    ("who5", "Very low wellbeing"): Guidance(
        "Your answers are at or below 28 out of 100, a very low WHO-5 score. That points to "
        "very low wellbeing over the last two weeks.",
        _WHO5_TALK_SOON,
    ),
    ("phq2", "Below the cut-point"): Guidance(
        "Your two answers are below the score (3) at which the PHQ-2 suggests taking the "
        "full PHQ-9.",
        _RECHECK,
    ),
    ("phq2", "At or above the cut-point"): Guidance(
        "Your two answers reach the score (3) at which the PHQ-2 suggests taking the full PHQ-9.",
        "Take the full PHQ-9 for a fuller picture. " + _TALK,
    ),
}


def guidance_for(measure_id: str, band: str) -> Guidance:
    """The guidance for a band label; ``KeyError`` for an unknown measure or band."""
    return _GUIDANCE[(measure_id, band)]
