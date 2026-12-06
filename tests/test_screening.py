import pytest

from lisa_companion.screening import GAD7, MEASURES, PHQ2, PHQ9, WHO5
from lisa_companion.screening.guidance import NOT_A_DIAGNOSIS, SELF_CARE, guidance_for
from lisa_companion.screening.model import CREDIT, NOTICE


def _total(q, total):
    """Answers that sum to ``total`` without touching PHQ-9 item 9."""
    answers = [0] * len(q.items)
    left = total
    for i in range(len(answers) - (1 if q.self_harm_item is not None else 0)):
        answers[i] = min(3, left)
        left -= answers[i]
    assert left == 0
    return answers


@pytest.mark.parametrize(
    ("total", "band"),
    [
        (0, "Minimal"),
        (4, "Minimal"),
        (5, "Mild"),
        (9, "Mild"),
        (10, "Moderate"),
        (14, "Moderate"),
        (15, "Moderately severe"),
        (19, "Moderately severe"),
        (20, "Severe"),
        (24, "Severe"),
    ],
)
def test_phq9_band_edges(total, band):
    result = PHQ9.score(_total(PHQ9, total))
    assert (result.total, result.band) == (total, band)
    assert not result.self_harm


def test_phq9_max_total():
    result = PHQ9.score([3] * 9)
    assert (result.total, result.max_total, result.band) == (27, 27, "Severe")


@pytest.mark.parametrize(
    ("total", "band"),
    [(0, "Minimal"), (4, "Minimal"), (5, "Mild"), (9, "Mild"), (10, "Moderate"),
     (14, "Moderate"), (15, "Severe"), (21, "Severe")],
)  # fmt: skip
def test_gad7_band_edges(total, band):
    answers = [0] * 7
    left = total
    for i in range(7):
        answers[i] = min(3, left)
        left -= answers[i]
    result = GAD7.score(answers)
    assert (result.total, result.band, result.max_total) == (total, band, 21)
    assert not result.self_harm


@pytest.mark.parametrize("item9", [1, 2, 3])
def test_item_nine_sets_self_harm_even_with_total_one_or_more(item9):
    result = PHQ9.score([0] * 8 + [item9])
    assert result.self_harm
    assert result.total == item9
    assert result.band == "Minimal"


def test_item_nine_zero_does_not_set_flag_and_other_items_do_not():
    assert not PHQ9.score([3] * 8 + [0]).self_harm
    assert not PHQ9.score([0, 0, 0, 0, 0, 0, 0, 3, 0]).self_harm


def test_other_measures_have_no_self_harm_flag():
    assert not GAD7.score([3] * 7).self_harm
    assert not PHQ2.score([3, 3]).self_harm


@pytest.mark.parametrize(
    ("answers", "offer"), [([0, 0], None), ([1, 1], None), ([2, 1], "phq9"), ([3, 3], "phq9")]
)
def test_phq2_offers_the_full_phq9_at_three_or_more(answers, offer):
    result = PHQ2.score(answers)
    assert result.offer_full == offer
    assert result.max_total == 6


def test_phq2_bands():
    assert PHQ2.score([1, 1]).band == "Below the cut-point"
    assert PHQ2.score([2, 1]).band == "At or above the cut-point"


@pytest.mark.parametrize(
    "answers",
    [[], [0] * 8, [0] * 10, [4] + [0] * 8, [-1] + [0] * 8, [1.0] + [0] * 8, ["1"] + [0] * 8,
     [True] + [0] * 8, [None] + [0] * 8],
)  # fmt: skip
def test_invalid_answers_raise(answers):
    with pytest.raises(ValueError):
        PHQ9.score(answers)


def test_difficulty_is_recorded_but_never_scored():
    plain = PHQ9.score([1] * 9)
    with_difficulty = PHQ9.score([1] * 9, difficulty=3)
    assert with_difficulty.total == plain.total == 9
    assert with_difficulty.band == plain.band
    assert with_difficulty.difficulty == 3
    assert plain.difficulty is None


@pytest.mark.parametrize("bad", [4, -1, True, 1.5])
def test_invalid_difficulty_raises(bad):
    with pytest.raises(ValueError):
        PHQ9.score([0] * 9, difficulty=bad)


def test_phq2_has_no_difficulty_question():
    with pytest.raises(ValueError):
        PHQ2.score([0, 0], difficulty=0)


def test_questionnaire_wording_is_pinned():
    """The published wording. A change here is a change to a validated instrument."""
    assert PHQ9.stem == (
        "Over the last 2 weeks, how often have you been bothered by any of the following problems?"
    )
    assert PHQ9.options == (
        "Not at all",
        "Several days",
        "More than half the days",
        "Nearly every day",
    )
    assert PHQ9.items == (
        "Little interest or pleasure in doing things",
        "Feeling down, depressed, or hopeless",
        "Trouble falling or staying asleep, or sleeping too much",
        "Feeling tired or having little energy",
        "Poor appetite or overeating",
        "Feeling bad about yourself — or that you are a failure or have let yourself or your "
        "family down",
        "Trouble concentrating on things, such as reading the newspaper or watching television",
        "Moving or speaking so slowly that other people could have noticed? Or the opposite "
        "— being so fidgety or restless that you have been moving around a lot more than usual",
        "Thoughts that you would be better off dead or of hurting yourself in some way",
    )
    assert PHQ9.difficulty_question == (
        "If you checked off any problems, how difficult have these problems made it for you to do "
        "your work, take care of things at home, or get along with other people?"
    )
    assert PHQ9.difficulty_options == (
        "Not difficult at all",
        "Somewhat difficult",
        "Very difficult",
        "Extremely difficult",
    )
    assert GAD7.stem == (
        "Over the last 2 weeks, how often have you been bothered by the following problems?"
    )
    assert GAD7.options == ("Not at all", "Several days", "Over half the days", "Nearly every day")
    assert GAD7.items == (
        "Feeling nervous, anxious, or on edge",
        "Not being able to stop or control worrying",
        "Worrying too much about different things",
        "Trouble relaxing",
        "Being so restless that it's hard to sit still",
        "Becoming easily annoyed or irritable",
        "Feeling afraid as if something awful might happen",
    )
    assert PHQ2.items == PHQ9.items[:2]
    assert NOTICE == "No permission required to reproduce, translate, display or distribute."
    assert CREDIT.endswith(NOTICE)
    assert "Kroenke" in PHQ9.citation and "Spitzer" in GAD7.citation


def test_every_band_has_guidance_that_is_safe():
    for q in MEASURES.values():
        covered = sorted((b.low, b.high) for b in q.bands)
        assert covered[0][0] == 0 and covered[-1][1] == q.max_total
        assert all(a[1] + 1 == b[0] for a, b in zip(covered, covered[1:], strict=False))
        for band in q.bands:
            g = guidance_for(q.id, band.label)
            text = (g.meaning + g.next_step).lower()
            assert "medicat" not in text and "antidepress" not in text
            assert "diagnos" not in text.replace("not a diagnosis", "")


def test_next_steps_follow_the_band():
    for label in ("Minimal", "Mild"):
        assert "2 weeks" in guidance_for("phq9", label).next_step
    for label in ("Moderate", "Moderately severe", "Severe"):
        assert "doctor" in guidance_for("phq9", label).next_step
    assert "soon" in guidance_for("phq9", "Severe").next_step
    assert "soon" in guidance_for("gad7", "Severe").next_step


def test_self_care_has_sources():
    assert SELF_CARE
    for tip in SELF_CARE:
        assert tip.url.startswith("https://www.nhs.uk/") or tip.url.startswith(
            "https://www.nimh.nih.gov/"
        )
        assert "medicat" not in tip.text.lower()
    assert NOT_A_DIAGNOSIS == "This is a screening score, not a diagnosis."


# --- WHO-5 Well-Being Index --------------------------------------------------------------


def _who5_answers(total):
    answers = [0] * 5
    left = total
    for i in range(5):
        answers[i] = min(5, left)
        left -= answers[i]
    assert left == 0
    return answers


@pytest.mark.parametrize(
    ("raw", "percent", "band"),
    [
        (0, 0, "Very low wellbeing"),
        (7, 28, "Very low wellbeing"),  # 28 or below
        (8, 32, "Low wellbeing"),
        (12, 48, "Low wellbeing"),  # 50 or below
        (13, 52, "Above the low-wellbeing cut-off"),
        (25, 100, "Above the low-wellbeing cut-off"),
    ],
)
def test_who5_bands_and_percent(raw, percent, band):
    result = WHO5.score(_who5_answers(raw))
    assert (result.total, result.max_total, result.band) == (raw, 25, band)
    assert result.total * WHO5.percent_multiplier == percent
    assert not result.self_harm


def test_who5_offers_phq9_only_at_or_below_50_percent():
    assert WHO5.score(_who5_answers(12)).offer_full == "phq9"
    assert WHO5.score(_who5_answers(0)).offer_full == "phq9"
    assert WHO5.score(_who5_answers(13)).offer_full is None
    # PHQ-2 behaviour is unchanged: it offers at or above its cut-point.
    assert PHQ2.score([1, 2]).offer_full == "phq9"
    assert PHQ2.score([1, 1]).offer_full is None


@pytest.mark.parametrize(
    "bad", [[1] * 4, [1] * 6, [6] * 5, [-1] * 5, [True] * 5, [1.0] * 5, ["1"] * 5]
)
def test_who5_rejects_invalid_answers(bad):
    with pytest.raises(ValueError):
        WHO5.score(bad)


def test_who5_has_no_difficulty_question_or_self_harm_item():
    assert WHO5.self_harm_item is None and WHO5.difficulty_question is None
    with pytest.raises(ValueError):
        WHO5.score([0] * 5, difficulty=0)


def test_who5_wording_is_pinned():
    """WHO Regional Office for Europe 1998 form; see the citation in measures.py."""
    assert WHO5.stem == "Please respond to each item regarding how you felt in the last two weeks."
    assert WHO5.options == (
        "At no time",
        "Some of the time",
        "Less than half of the time",
        "More than half of the time",
        "Most of the time",
        "All of the time",
    )
    assert WHO5.items == (
        "I have felt cheerful and in good spirits",
        "I have felt calm and relaxed",
        "I have felt active and vigorous",
        "I woke up feeling fresh and rested",
        "My daily life has been filled with things that interest me",
    )
    assert WHO5.percent_multiplier == 4
    assert "Topp" in WHO5.citation and "WHO" in WHO5.citation
    assert "Pfizer" not in WHO5.credit and "Spitzer" not in WHO5.credit
    assert MEASURES["who5"] is WHO5
    assert "CC BY-NC-SA 3.0 IGO" in WHO5.notice and "2024" in WHO5.credit
    assert "free to use" not in (WHO5.notice + WHO5.credit).lower()
    assert WHO5.higher_is_better and not PHQ9.higher_is_better


def test_who5_guidance_is_not_a_diagnosis_and_suggests_a_depression_screen():
    low = guidance_for("who5", "Low wellbeing")
    assert "PHQ-9" in low.next_step and "doctor" in low.next_step
    assert "PHQ-9" in guidance_for("who5", "Very low wellbeing").next_step
    assert "diagnos" not in (low.meaning + low.next_step).lower()
