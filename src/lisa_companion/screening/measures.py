"""PHQ-9, GAD-7 and PHQ-2, with the published wording, scoring and severity bands.

Wording, scoring and bands verified 2026-12-05 against the PHQ-9 form
(https://www.apa.org/depression-guideline/patient-health-questionnaire.pdf), the GAD-7
form (https://www.dartmouth-hitchcock.org/sites/default/files/2021-02/gad-7-anxiety-scale.pdf),
the PHQ/GAD-7 instructions
(https://www.phqscreeners.com/images/sites/g/files/g10016261/f/201412/instructions.pdf),
Kroenke, Spitzer & Williams 2001 (PHQ-9, https://pmc.ncbi.nlm.nih.gov/articles/PMC1495268/)
and Spitzer, Kroenke, Williams & Loewe 2006 (GAD-7). A change to any wording is a change
to a validated instrument: ``tests/test_screening.py`` pins it on purpose.
"""

from __future__ import annotations

from lisa_companion.screening.model import Band, Questionnaire

_FREQUENCY = ("Not at all", "Several days", "More than half the days", "Nearly every day")
_DIFFICULTY_QUESTION = (
    "If you checked off any problems, how difficult have these problems made it for you "
    "to do your work, take care of things at home, or get along with other people?"
)
_DIFFICULTY_OPTIONS = (
    "Not difficult at all",
    "Somewhat difficult",
    "Very difficult",
    "Extremely difficult",
)

_PHQ9_ITEMS = (
    "Little interest or pleasure in doing things",
    "Feeling down, depressed, or hopeless",
    "Trouble falling or staying asleep, or sleeping too much",
    "Feeling tired or having little energy",
    "Poor appetite or overeating",
    "Feeling bad about yourself \u2014 or that you are a failure or have let yourself "
    "or your family down",
    "Trouble concentrating on things, such as reading the newspaper or watching television",
    "Moving or speaking so slowly that other people could have noticed? Or the opposite "
    "\u2014 being so fidgety or restless that you have been moving around a lot more than usual",
    "Thoughts that you would be better off dead or of hurting yourself in some way",
)

PHQ9 = Questionnaire(
    id="phq9",
    name="PHQ-9",
    stem="Over the last 2 weeks, how often have you been bothered by any of the "
    "following problems?",
    items=_PHQ9_ITEMS,
    options=_FREQUENCY,
    bands=(
        Band(0, 4, "Minimal"),
        Band(5, 9, "Mild"),
        Band(10, 14, "Moderate"),
        Band(15, 19, "Moderately severe"),
        Band(20, 27, "Severe"),
    ),
    citation="Kroenke K, Spitzer RL, Williams JBW. J Gen Intern Med 2001. "
    "https://pmc.ncbi.nlm.nih.gov/articles/PMC1495268/",
    self_harm_item=8,
    difficulty_question=_DIFFICULTY_QUESTION,
    difficulty_options=_DIFFICULTY_OPTIONS,
)

GAD7 = Questionnaire(
    id="gad7",
    name="GAD-7",
    stem="Over the last 2 weeks, how often have you been bothered by the following problems?",
    items=(
        "Feeling nervous, anxious, or on edge",
        "Not being able to stop or control worrying",
        "Worrying too much about different things",
        "Trouble relaxing",
        "Being so restless that it's hard to sit still",
        "Becoming easily annoyed or irritable",
        "Feeling afraid as if something awful might happen",
    ),
    # The published GAD-7 form says "Over half the days" (the PHQ-9 says "More than half").
    options=("Not at all", "Several days", "Over half the days", "Nearly every day"),
    bands=(
        Band(0, 4, "Minimal"),
        Band(5, 9, "Mild"),
        Band(10, 14, "Moderate"),
        Band(15, 21, "Severe"),
    ),
    citation="Spitzer RL, Kroenke K, Williams JBW, Loewe B. Arch Intern Med 2006;166:1092-1097. "
    "https://jamanetwork.com/journals/jamainternalmedicine/fullarticle/410326",
    difficulty_question=_DIFFICULTY_QUESTION,
    difficulty_options=_DIFFICULTY_OPTIONS,
)

PHQ2_CUTPOINT = 3
PHQ2 = Questionnaire(
    id="phq2",
    name="PHQ-2",
    stem=PHQ9.stem,
    items=_PHQ9_ITEMS[:2],  # the first two PHQ-9 items
    options=_FREQUENCY,
    bands=(
        Band(0, PHQ2_CUTPOINT - 1, "Below the cut-point"),
        Band(PHQ2_CUTPOINT, 6, "At or above the cut-point"),
    ),
    citation="Kroenke K, Spitzer RL, Williams JBW. Med Care 2003. "
    "https://pubmed.ncbi.nlm.nih.gov/14583691/",
    follow_up=("phq9", PHQ2_CUTPOINT),
)

MEASURES: dict[str, Questionnaire] = {q.id: q for q in (PHQ9, GAD7, PHQ2)}
