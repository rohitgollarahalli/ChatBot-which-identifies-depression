"""PHQ-9, GAD-7, PHQ-2 and WHO-5, with the published wording, scoring and severity bands.

Wording, scoring and bands verified 2026-12-05 against the PHQ-9 form
(https://www.apa.org/depression-guideline/patient-health-questionnaire.pdf), the GAD-7
form (https://www.dartmouth-hitchcock.org/sites/default/files/2021-02/gad-7-anxiety-scale.pdf),
the PHQ/GAD-7 instructions
(https://www.phqscreeners.com/images/sites/g/files/g10016261/f/201412/instructions.pdf),
Kroenke, Spitzer & Williams 2001 (PHQ-9, https://pmc.ncbi.nlm.nih.gov/articles/PMC1495268/)
and Spitzer, Kroenke, Williams & Loewe 2006 (GAD-7). A change to any wording is a change
to a validated instrument: ``tests/test_screening.py`` pins it on purpose.

WHO-5 Well-Being Index (checked 2026-12-05). Items, the 0-5 response scale and the scoring
(raw score 0-25, times 4 for a 0-100 percentage) are from the WHO Regional Office for Europe
form as reproduced at
https://m3ewb-research.media.uconn.edu/wp-content/uploads/sites/3234/2024/01/who5WellbeingIndex.pdf
(instruction: "regarding how you felt in the last two weeks"; labels "At no time" to "All of
the time"; cites WHO Regional Office for Europe, "Use of Well-Being Measures in Primary Health
Care - The DepCare Project", 1998, and Bech P, QoL Newsletter 2004;32:15-16). The 1998 form
prints item 1 as "cheerful in good spirits"; the review below prints "cheerful and in good
spirits", which is used here. The cut-offs are from Topp CW, Ostergaard SD, Sondergaard S,
Bech P. Psychother Psychosom 2015;84(3):167-176, doi:10.1159/000376585
(https://karger.com/pps/article/84/3/167/282903/): a percentage score of 50 or below is
recommended when screening for depression, and 28 or below is the level of well-being found
in clinical depression. On the raw 0-25 scale that is 12 and 7.

Licence (read from the PDF text, 2026-12-05): the WHO document "The World Health
Organization-Five Well-Being Index (WHO-5)", WHO/UCN/MSD/MHE/2024.1, is (c) World Health
Organization 2024 under CC BY-NC-SA 3.0 IGO: copy, redistribute and adapt for
non-commercial purposes with citation, no suggestion that WHO endorses anyone, no WHO logo,
adaptations under the same or an equivalent licence. The document is at
https://cdn.who.int/media/docs/default-source/mental-health/
(file who-5_english-original4da539d6ed4b49389e3afe47cda2326a.pdf).

The official WHO-5 pages of
the Psychiatric Centre North Zealand could not be fetched (bot check), so the wording rests
on the two sources above. The WHO-5 has no self-harm item.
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

WHO5_NOTICE = (
    "Licensed CC BY-NC-SA 3.0 IGO (non-commercial; see "
    "https://creativecommons.org/licenses/by-nc-sa/3.0/igo). "
    "Source: https://cdn.who.int/media/docs/default-source/mental-health/"
    "who-5_english-original4da539d6ed4b49389e3afe47cda2326a.pdf. "
    "WHO does not endorse Lisa."
)
WHO5_CUTOFF_RAW = 12  # 48 percent; 13 is 52, so "50 or below" is raw 12 or below
WHO5_DEPRESSION_RANGE_RAW = 7  # 28 percent; 8 is 32
WHO5 = Questionnaire(
    id="who5",
    name="WHO-5",
    stem="Please respond to each item regarding how you felt in the last two weeks.",
    items=(
        "I have felt cheerful and in good spirits",
        "I have felt calm and relaxed",
        "I have felt active and vigorous",
        "I woke up feeling fresh and rested",
        "My daily life has been filled with things that interest me",
    ),
    options=(
        "At no time",
        "Some of the time",
        "Less than half of the time",
        "More than half of the time",
        "Most of the time",
        "All of the time",
    ),
    bands=(
        Band(0, WHO5_DEPRESSION_RANGE_RAW, "Very low wellbeing"),
        Band(WHO5_DEPRESSION_RANGE_RAW + 1, WHO5_CUTOFF_RAW, "Low wellbeing"),
        Band(WHO5_CUTOFF_RAW + 1, 25, "Above the low-wellbeing cut-off"),
    ),
    citation="WHO-5 Well-Being Index, WHO Regional Office for Europe 1998 (Bech P, QoL "
    "Newsletter 2004;32:15-16); cut-offs from Topp CW et al. Psychother Psychosom "
    "2015;84:167-176. https://karger.com/pps/article/84/3/167/282903/",
    notice=WHO5_NOTICE,
    credit="The World Health Organization-Five Well-Being Index (WHO-5), WHO/UCN/MSD/MHE/2024.1, "
    "(c) World Health Organization 2024. " + WHO5_NOTICE,
    follow_up=("phq9", WHO5_CUTOFF_RAW),
    follow_up_when_low=True,
    percent_multiplier=4,
    follow_up_keeps_result=True,
    higher_is_better=True,
)

MEASURES: dict[str, Questionnaire] = {q.id: q for q in (PHQ9, GAD7, PHQ2, WHO5)}
