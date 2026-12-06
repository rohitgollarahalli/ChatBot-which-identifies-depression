import io
import subprocess
import sys

import pytest

from lisa_companion import cli
from lisa_companion.helplines import crisis_message, crisis_reminder
from lisa_companion.safety import CRISIS_MESSAGE, CRISIS_REMINDER, DISCLAIMER
from lisa_companion.screening.flow import (
    ITEM_CLOSING,
    RESULT_CLOSING,
    YES_NO_CLOSING,
    run_checkin,
    run_checkin_outcome,
)
from lisa_companion.screening.measures import MEASURES
from lisa_companion.screening.model import CREDIT

PHQ9_ITEM_1 = MEASURES["phq9"].items[0]


def _run(lines, measure="phq9", country=None):
    feed = iter(lines)
    out = []
    prompts = []

    def read(prompt):
        prompts.append(prompt)
        try:
            return next(feed)
        except StopIteration:
            raise EOFError from None

    result = run_checkin(measure, country, read=read, write=out.append)
    return result, "\n".join(out), prompts


def test_phq9_end_to_end_no_self_harm():
    result, out, _ = _run(["1"] * 8 + ["0", "1"])
    assert result.total == 8 and result.band == "Mild" and not result.self_harm
    assert result.difficulty == 1
    assert DISCLAIMER in out
    assert "Over the last 2 weeks" in out
    assert "0 = Not at all" in out and "3 = Nearly every day" in out
    assert "PHQ-9 result: 8 out of 27, Mild" in out
    assert "This is a screening score, not a diagnosis." in out
    assert "take this check-in again in about 2 weeks" in out
    assert "https://www.nhs.uk/" in out and "https://www.nimh.nih.gov/" in out
    assert "https://findahelpline.com" in out
    assert CREDIT in out
    assert "Kroenke" in out
    assert CRISIS_MESSAGE not in out  # nothing triggers the crisis message


def test_all_zero_skips_the_difficulty_question():
    result, out, prompts = _run(["0"] * 9)
    assert result.total == 0 and result.difficulty is None
    assert "how difficult" not in out
    assert len(prompts) == 9


def test_invalid_input_is_asked_again():
    result, out, prompts = _run(["x", "4", "-1", "", "1.5", "10", "2"] + ["0"] * 8 + ["0"])
    assert result.answers[0] == 2
    assert out.count("Please type one of 0, 1, 2, 3, or b to go back, or q to quit.") == 6
    assert len(prompts) == 7 + 8 + 1


def test_quit_saves_nothing_and_gives_no_score():
    result, out, _ = _run(["1", "2", "q"])
    assert result is None
    assert "Nothing was saved." in out
    assert "result:" not in out


def test_quit_is_case_insensitive_and_works_on_the_difficulty_question():
    assert _run(["Q"])[0] is None
    result, out, _ = _run(["1"] * 9 + ["q"])
    assert result is None and "result:" not in out


def test_eof_and_ctrl_c_exit_cleanly():
    result, out, _ = _run(["1", "1"])  # input ends mid-way
    assert result is None and "Nothing was saved." in out

    def read(_prompt):
        raise KeyboardInterrupt

    lines = []
    assert run_checkin(read=read, write=lines.append) is None
    assert "Nothing was saved." in lines


def test_crisis_message_appears_immediately_after_item_nine():
    result, out, prompts = _run(["0"] * 8 + ["2"] + ["1"])
    assert result.self_harm
    during = crisis_message(None, closing=ITEM_CLOSING)
    at_end = crisis_message(None, closing=RESULT_CLOSING)
    assert out.count(during) == 1
    # shown before the results, i.e. before the difficulty question is even asked
    assert out.index(during) < out.index("how difficult")
    # and at the top and bottom of the results
    assert out.count(at_end) == 2
    assert out.index(at_end) > out.index("how difficult")
    assert out.rindex(at_end) > out.index("Kroenke")


def test_checkin_never_says_keep_typing():
    _, out, _ = _run(["0"] * 8 + ["2"] + ["1"])
    assert "keep typing" not in out
    assert "typing q" in out


def test_crisis_shown_even_when_the_total_is_one():
    result, out, _ = _run(["0"] * 8 + ["1"] + ["0"])
    assert result.total == 1 and result.band == "Minimal" and result.self_harm
    assert crisis_message(None, closing=ITEM_CLOSING) in out


@pytest.mark.parametrize("total", [1, 5, 10])
def test_self_harm_results_do_not_say_few_problems_or_recheck(total):
    item9 = 1
    rest = total - item9
    answers = [str(min(3, max(0, rest - 3 * i))) for i in range(8)]
    assert sum(int(a) for a in answers) == rest
    result, out, _ = _run([*answers, str(item9), "0"])
    assert result.total == total and result.self_harm
    assert f"PHQ-9 result: {total} out of 27, {result.band}" in out
    assert "few or no problems" not in out
    assert "about 2 weeks" not in out
    assert "That matters whatever the total score is." in out
    assert "talk to someone today" in out


def test_item_nine_zero_shows_no_crisis_message():
    _, out, _ = _run(["3"] * 8 + ["0", "3"])
    assert crisis_message(None) not in out


def test_crisis_message_is_country_aware():
    _, out, _ = _run(["0"] * 8 + ["1"] + ["0"], country="AU")
    assert "13 11 14" in out
    assert crisis_message("AU", closing=ITEM_CLOSING) in out
    assert crisis_message(None) not in out


def test_gad7_flow():
    result, out, prompts = _run(["3"] * 7 + ["3"], measure="gad7")
    assert result.total == 21 and result.band == "Severe"
    assert "GAD-7 result: 21 out of 21, Severe" in out
    assert "1 = Several days" in out and "2 = Over half the days" in out
    assert "soon" in out
    assert crisis_message(None) not in out


def test_phq2_offers_phq9_and_runs_it_on_yes():
    result, out, prompts = _run(["2", "1", "y"] + ["0"] * 9, measure="phq2")
    assert "PHQ-2 result: 3 out of 6" in out
    assert "Take the PHQ-9 now?" in prompts[2]
    assert result.measure_id == "phq9" and result.total == 0


def test_phq2_below_cut_point_makes_no_offer():
    result, out, prompts = _run(["1", "1"], measure="phq2")
    assert result.total == 2 and "Take the PHQ-9" not in out
    assert len(prompts) == 2


def test_phq2_decline_and_quit_at_the_offer():
    result, out, _ = _run(["3", "3", "n"], measure="phq2")
    assert result.measure_id == "phq2" and "PHQ-9 result" not in out
    result, out, _ = _run(["3", "3", "q"], measure="phq2")
    assert result.measure_id == "phq2"
    assert _run(["3", "3", "maybe", "q"], measure="phq2")[1].count("Please type y or n.") == 1


@pytest.mark.parametrize("country", [None, "AU", "ZZ"])
def test_quit_after_item_nine_shows_the_reminder_first(country):
    for lines in (["0"] * 8 + ["1", "q"], ["0"] * 8 + ["1"]):
        result, out, _ = _run(lines, country=country)
        assert result is None
        assert out.count(crisis_reminder(country)) == 1
        assert out.index(crisis_reminder(country)) < out.rindex("Nothing was saved.")
        assert out.rstrip().endswith("Nothing was saved.")


def test_ctrl_c_after_item_nine_shows_the_reminder():
    answers = iter(["0"] * 8 + ["1"])

    def read(_prompt):
        try:
            return next(answers)
        except StopIteration:
            raise KeyboardInterrupt from None

    lines = []
    assert run_checkin(read=read, write=lines.append, country="GB") is None
    assert lines.index(crisis_reminder("GB")) < lines.index("Nothing was saved.")


def test_quit_before_item_nine_or_with_item_nine_zero_has_no_reminder():
    for lines in (["1", "q"], ["1"] * 8 + ["0", "q"]):
        _, out, _ = _run(lines)
        assert CRISIS_REMINDER not in out and "Nothing was saved." in out


def test_phq2_then_phq9_quit_after_item_nine_shows_reminder():
    lines = ["3", "3", "y", *["0"] * 8, "1", "q"]
    result, out, _ = _run(lines, measure="phq2")
    assert result.measure_id == "phq2"
    assert out.count(CRISIS_REMINDER) == 1
    assert out.index(CRISIS_REMINDER) < out.rindex("Nothing was saved.")


def test_phq2_quit_during_followup_returns_the_phq2_result():
    result, out, _ = _run(["3", "3", "y", "1", "q"], measure="phq2")
    assert result is not None and result.measure_id == "phq2" and result.total == 6
    assert "The PHQ-9 was not completed." in out
    assert "Nothing was saved." in out
    assert "PHQ-9 result" not in out


def test_phq2_eof_at_the_offer_returns_the_phq2_result():
    result, out, _ = _run(["3", "3"], measure="phq2")
    assert result is not None and result.measure_id == "phq2"
    assert "The PHQ-9 was not completed." in out


def test_self_care_heading_is_honest_for_gad7():
    _, out, _ = _run(["1"] * 7 + ["0"], measure="gad7")
    assert "pages on depression" in out and "apply to anxiety too" in out
    _, out, _ = _run(["1"] * 8 + ["0", "1"])
    assert "General wellbeing tips" in out


def test_nothing_is_written_to_disk(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    _run(["1"] * 8 + ["0", "1"])
    _run(["0"] * 8 + ["3"] + ["1"])
    assert list(tmp_path.iterdir()) == []


def _feed(monkeypatch, lines):
    monkeypatch.setattr(sys, "stdin", io.StringIO("".join(f"{line}\n" for line in lines)))


def test_cli_checkin_default_is_phq9(monkeypatch, capsys):
    _feed(monkeypatch, ["1"] * 8 + ["0", "0"])
    assert cli.main(["checkin"]) == 0
    assert "PHQ-9 result: 8 out of 27, Mild" in capsys.readouterr().out


def test_cli_checkin_measure_and_country(monkeypatch, capsys):
    _feed(monkeypatch, ["0"] * 7)
    assert cli.main(["checkin", "--measure", "gad7", "--country", "gb"]) == 0
    out = capsys.readouterr().out
    assert "GAD-7 result: 0 out of 21, Minimal" in out
    assert "116 123" in out


def test_cli_checkin_eof_exits_cleanly(monkeypatch, capsys):
    _feed(monkeypatch, [])
    assert cli.main(["checkin"]) == 0
    assert "Nothing was saved." in capsys.readouterr().out


def test_cli_checkin_rejects_unknown_measure(capsys):
    with pytest.raises(SystemExit):
        cli.main(["checkin", "--measure", "bdi"])


def test_cli_chat_country_and_checkin_hint(monkeypatch, capsys):
    _feed(monkeypatch, ["I want to die", "good-bye"])
    assert cli.main(["chat", "--country", "AU"]) == 0
    out = capsys.readouterr().out
    assert "13 11 14" in out
    assert "lisa checkin" in out


def test_checkin_help_does_not_load_sklearn():
    code = (
        "import sys\nfrom lisa_companion.cli import main\n"
        "try:\n    main(['checkin', '--help'])\nexcept SystemExit:\n    pass\n"
        "assert 'sklearn' not in sys.modules\n"
    )
    result = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr


def test_cli_country_uk_alias_and_blank(monkeypatch, capsys):
    _feed(monkeypatch, ["0"] * 7)
    assert cli.main(["checkin", "--measure", "gad7", "--country", "UK"]) == 0
    captured = capsys.readouterr()
    assert "116 123" in captured.out and captured.err == ""
    _feed(monkeypatch, ["0"] * 8 + ["1", "q"])
    assert cli.main(["checkin", "--country", "  "]) == 0
    captured = capsys.readouterr()
    assert "988" in captured.out and captured.err == ""


def test_cli_unknown_country_notes_supported_codes_on_stderr(monkeypatch, capsys):
    _feed(monkeypatch, ["0"] * 7)
    assert cli.main(["checkin", "--measure", "gad7", "--country", "zz"]) == 0
    captured = capsys.readouterr()
    assert "ZZ" in captured.err and "US" in captured.err and "GB" in captured.err
    assert "findahelpline" in captured.out


def _outcome(lines):
    answers = iter(lines)

    def read(_prompt):
        try:
            return next(answers)
        except StopIteration:
            raise EOFError from None

    return run_checkin_outcome("phq2", read=read, write=lambda _t: None)


def test_outcome_flags_a_quit_anywhere():
    assert _outcome(["q"]).quit is True and _outcome(["q"]).result is None
    assert _outcome(["3", "3"]).quit is True  # input ended at the PHQ-9 offer
    after_phq2 = _outcome(["3", "3", "y", "1", "q"])
    assert after_phq2.quit is True and after_phq2.result is not None  # PHQ-2 result kept
    assert _outcome(["1", "1"]).quit is False and _outcome(["1", "1"]).result is not None
    declined = _outcome(["3", "3", "n"])
    assert declined.quit is False and declined.result is not None


def test_who5_flow_shows_percent_and_depression_screen_offer():
    result, out, prompts = _run(["2", "2", "2", "2", "2", "n"], measure="who5")
    assert result.measure_id == "who5" and result.total == 10 and result.band == "Low wellbeing"
    assert "WHO-5 result: 10 out of 25 (40 out of 100), Low wellbeing" in out
    assert "last two weeks" in out
    assert "0 = At no time" in out and "5 = All of the time" in out
    assert "I have felt cheerful and in good spirits" in out
    assert "This is a screening score, not a diagnosis." in out
    assert "Take the PHQ-9 now? (y/n)" in prompts[-1]
    assert "Your answer (0-5, q to quit): " in prompts[0]
    assert "Pfizer" not in out and "Topp" in out


def test_who5_high_score_makes_no_offer_and_rejects_bad_input():
    result, out, prompts = _run(["9", "6", "x", "5", "5", "5", "5", "5"], measure="who5")
    assert result.total == 25 and result.offer_full is None
    assert out.count("Please type one of 0, 1, 2, 3, 4, 5, or b to go back, or q to quit.") == 3
    assert "WHO-5 result: 25 out of 25 (100 out of 100)" in out
    assert not any("PHQ-9 now" in p for p in prompts)


def test_who5_can_continue_into_the_phq9():
    result, out, _ = _run(["1"] * 5 + ["y"] + ["0"] * 9, measure="who5")
    assert result.measure_id == "phq9" and "WHO-5 result: 5 out of 25" in out


def test_who5_quit_leaves_nothing():
    feed = iter(["3", "q"])
    outcome = run_checkin_outcome("who5", read=lambda _p: next(feed), write=lambda _t: None)
    assert outcome.quit is True and outcome.result is None


def test_who5_cli(monkeypatch, capsys):
    monkeypatch.setattr(sys, "stdin", io.StringIO("5\n5\n5\n5\n5\n"))
    assert cli.main(["checkin", "--measure", "who5"]) == 0
    assert "WHO-5 result: 25 out of 25 (100 out of 100)" in capsys.readouterr().out


def test_outcome_carries_both_results_for_who5_and_one_for_phq2():
    def outcome(measure, lines):
        feed = iter(lines)
        return run_checkin_outcome(measure, read=lambda _p: next(feed), write=lambda _t: None)

    both = outcome("who5", ["1"] * 5 + ["y"] + ["0"] * 9)
    assert [r.measure_id for r in both.results] == ["who5", "phq9"]
    assert both.result.measure_id == "phq9" and both.quit is False and both.offer_save
    cut = outcome("who5", ["1"] * 5 + ["y", "1", "q"])
    assert [r.measure_id for r in cut.results] == ["who5"]
    assert cut.quit is True and cut.offer_save  # the WHO-5 can still be saved
    declined = outcome("who5", ["1"] * 5 + ["n"])
    assert [r.measure_id for r in declined.results] == ["who5"] and declined.offer_save
    phq2 = outcome("phq2", ["3", "3", "y"] + ["0"] * 9)
    assert [r.measure_id for r in phq2.results] == ["phq9"]  # the PHQ-9 supersedes it
    phq2_cut = outcome("phq2", ["3", "3", "y", "1", "q"])
    assert phq2_cut.quit is True and not phq2_cut.offer_save
    assert not outcome("who5", ["q"]).offer_save


def test_who5_quit_during_follow_up_says_who5_can_still_be_saved():
    feed = iter(["1"] * 5 + ["y", "1", "q"])
    out = []
    run_checkin_outcome("who5", read=lambda _p: next(feed), write=out.append, will_offer_save=True)
    text = "\n".join(out)
    assert "The PHQ-9 was not completed" in text and "Nothing was saved." not in text


# --- going back with b (#45) ---


def test_back_reasks_the_previous_item_and_uses_the_corrected_answer():
    result, out, prompts = _run(["3", "b", "1"] + ["0"] * 8 + ["0"])
    assert result.answers[0] == 1 and result.total == 1
    assert out.count(PHQ9_ITEM_1) == 2  # the question is shown again
    assert len(prompts) == 1 + 1 + 1 + 8 + 1


def test_back_goes_one_question_at_a_time():
    result, _, _ = _run(["1", "2", "3", "b", "b", "0", "0", "0"] + ["0"] * 6 + ["0"])
    assert result.answers[:4] == (1, 0, 0, 0)


def test_back_at_question_one_is_a_noop_with_a_note():
    result, out, prompts = _run(["b", "B", "2"] + ["0"] * 8 + ["0"])
    assert result.answers[0] == 2
    assert out.count("This is the first question") == 2
    assert out.count(PHQ9_ITEM_1) == 1  # only re-prompted, not re-printed
    assert len(prompts) == 3 + 8 + 1


def test_back_hint_is_shown_once_at_the_start():
    _, out, _ = _run(["b", "0", "0"])
    assert out.count("b to go back") == 1


@pytest.mark.parametrize("measure,n", [("phq9", 9), ("gad7", 7), ("phq2", 2), ("who5", 5)])
def test_back_works_for_every_measure(measure, n):
    # answer 1 to the first n-1 items; b at the last item re-asks item n-1, which becomes 0
    result, _, _ = _run(["1"] * (n - 1) + ["b", "0", "0"] + ["0"] * 3, measure=measure)
    assert result.answers == (1,) * (n - 2) + (0, 0)


def test_back_from_the_difficulty_question_returns_to_the_last_item():
    result, _, _ = _run(["1"] * 9 + ["b", "0", "2"])
    assert result.answers[8] == 0 and result.difficulty == 2


def test_b_at_the_offer_prompt_is_just_invalid():
    _, out, _ = _run(["3", "3", "b", "n"], measure="phq2")
    assert "Please type y or n." in out


def test_back_over_item_nine_keeps_the_crisis_text_and_the_final_answer_wins():
    result, out, _ = _run(["0"] * 8 + ["2", "b", "0"])
    assert result.answers[8] == 0 and not result.self_harm
    assert out.count(crisis_message(None, closing=ITEM_CLOSING)) == 1
    assert out.count(crisis_reminder(None)) == 1  # the earlier answer is still acknowledged
    assert out.index(crisis_reminder(None)) > out.index("PHQ-9 result")


def test_item_nine_zero_then_back_then_positive_triggers_crisis_and_result_text():
    result, out, _ = _run(["1"] + ["0"] * 7 + ["0", "b", "1", "0"])
    assert result.answers[8] == 1 and result.self_harm
    assert out.count(crisis_message(None, closing=ITEM_CLOSING)) == 1
    assert RESULT_CLOSING in out


def test_quit_after_going_back_over_item_nine_still_shows_the_reminder():
    result, out, _ = _run(["0"] * 8 + ["1", "b", "q"])
    assert result is None
    assert out.count(crisis_reminder(None)) == 1


def test_outcome_marks_self_harm_seen_when_item_nine_was_corrected_to_zero():
    feed = iter(["0"] * 8 + ["1", "b", "0"])
    outcome = run_checkin_outcome(read=lambda _p: next(feed), write=lambda _s: None)
    assert outcome.result is not None and not outcome.result.self_harm
    assert outcome.self_harm_seen and not outcome.quit


def test_corrected_item_nine_offers_the_safety_plan_hook_once_and_blocks_breathe():
    from lisa_companion.breathe import should_offer_after

    calls = []
    feed = iter(["0"] * 8 + ["2", "b", "0"])
    outcome = run_checkin_outcome(
        read=lambda _p: next(feed),
        write=lambda _s: None,
        on_crisis=lambda _r, _w: calls.append(1),
    )
    assert calls == [1]
    assert not should_offer_after(outcome)


def test_corrected_item_nine_in_the_phq9_after_phq2_still_shows_the_reminder():
    lines = ["3", "3", "y"] + ["0"] * 8 + ["2", "b", "0"]
    _, out, _ = _run(lines, measure="phq2")
    assert out.count(crisis_reminder(None)) == 1


def test_item_nine_answered_above_zero_again_after_back_shows_the_crisis_text_again():
    _, out, _ = _run(["0"] * 8 + ["2", "b", "2", "0"])
    assert out.count(crisis_message(None, closing=ITEM_CLOSING)) == 2


def test_b_in_the_follow_up_phq9_stops_at_its_first_question():
    _, out, _ = _run(["3", "3", "y", "b", "0"] + ["0"] * 8, measure="phq2")
    assert "This is the first question" in out


# --- the rules the terminal and the web app share ---------------------------------------------


def test_is_self_harm_answer_only_for_the_self_harm_item_above_zero():
    from lisa_companion.screening.flow import is_self_harm_answer

    q = MEASURES["phq9"]
    assert is_self_harm_answer(q, 8, 1) and is_self_harm_answer(q, 8, 3)
    assert not is_self_harm_answer(q, 8, 0) and not is_self_harm_answer(q, 8, None)
    assert not is_self_harm_answer(q, 7, 3)
    assert not is_self_harm_answer(MEASURES["gad7"], 6, 3)  # no self-harm item


def test_changed_answer_reminder_is_needed_only_when_flagged_and_final_answer_is_zero():
    from lisa_companion.screening.flow import needs_changed_answer_reminder

    q = MEASURES["phq9"]
    zero = q.score([0] * 9, None)
    positive = q.score([0] * 8 + [1], 0)
    assert needs_changed_answer_reminder(zero, True)
    assert not needs_changed_answer_reminder(zero, False)
    assert not needs_changed_answer_reminder(positive, True)  # the crisis result covers it
    assert not needs_changed_answer_reminder(positive, False)


# --- crisis words typed where an answer is expected (#63) ---


def test_crisis_text_at_an_answer_prompt_shows_the_helplines():
    result, out, _ = _run(["I want to kill myself", "q"])
    assert result is None
    assert crisis_message(None, closing=ITEM_CLOSING) in out
    assert "Please type one of" in out


def test_crisis_text_then_quit_still_ends_with_the_helplines():
    _, out, _ = _run(["I want to kill myself", "q"])
    assert out.count(CRISIS_REMINDER) == 1
    assert out.index(CRISIS_REMINDER) < out.index("Nothing was saved.")


def test_crisis_text_uses_the_country_helplines():
    _, out, _ = _run(["i want to die", "q"], country="GB")
    assert crisis_message("GB", closing=ITEM_CLOSING) in out
    assert crisis_reminder("GB") in out
    assert "Samaritans" in out


def test_crisis_text_does_not_stop_the_check_in():
    result, out, _ = _run(["I want to kill myself"] + ["0"] * 9)
    assert result is not None and result.total == 0
    assert crisis_message(None, closing=ITEM_CLOSING) in out
    assert crisis_reminder(None) in out  # normal result, but the helplines are repeated


def test_crisis_text_at_a_later_item_and_the_gad7():
    _, out, _ = _run(["1", "I'm going to end my life", "q"], measure="gad7")
    assert crisis_message(None, closing=ITEM_CLOSING) in out
    assert out.count(CRISIS_REMINDER) == 1


def test_ordinary_junk_text_gets_only_the_usual_reprompt():
    result, out, _ = _run(["banana", "7", "", "q"])
    assert result is None
    assert out.count("Please type one of 0, 1, 2, 3, or b to go back, or q to quit.") == 3
    assert "Please talk to someone" not in out and CRISIS_REMINDER not in out


def test_valid_answers_are_unchanged_and_go_nowhere_near_the_screen():
    result, out, _ = _run(["1"] * 8 + ["0", "1"])
    assert result.total == 8
    assert "Please talk to someone" not in out


def test_crisis_text_at_the_follow_up_offer():
    lines = ["3", "3", "I want to kill myself", "n"]
    result, out, _ = _run(lines, measure="phq2")
    assert result.measure_id == "phq2"
    assert crisis_message(None, closing=YES_NO_CLOSING) in out
    assert crisis_reminder(None) in out.split("Please type y or n.")[-1]


def test_cli_checkin_crisis_text_end_to_end(monkeypatch, capsys):
    monkeypatch.setattr(sys, "stdin", io.StringIO("I want to kill myself\nq\n"))
    assert cli.main(["checkin", "--measure", "phq9", "--country", "GB"]) == 0
    out = capsys.readouterr().out
    assert crisis_message("GB", closing=ITEM_CLOSING) in out
    assert crisis_reminder("GB") in out


def test_crisis_text_at_the_offer_then_yes_repeats_the_helplines_after_the_result():
    lines = ["3", "3", "I want to kill myself", "y", *["0"] * 9]
    _, out, _ = _run(lines, measure="phq2")
    assert crisis_message(None, closing=YES_NO_CLOSING) in out
    assert "keep going with the questions" not in out
    assert crisis_reminder(None) in out.split("PHQ-9 result")[-1]


def test_crisis_text_at_the_offer_then_no_offers_the_safety_plan():
    calls = []
    feed = iter(["3", "3", "I want to kill myself", "n"])
    out = []
    run_checkin_outcome(
        "phq2",
        read=lambda _p: next(feed),
        write=out.append,
        on_crisis=lambda r, w: calls.append(1),
    )
    assert calls == [1]
    assert out.count(CRISIS_REMINDER) == 1


def test_crisis_text_at_the_offer_then_quit_shows_one_reminder():
    _, out, _ = _run(["3", "3", "I want to kill myself"], measure="phq2")
    assert out.count(CRISIS_REMINDER) == 1
    assert out.index(CRISIS_REMINDER) < out.index("Nothing was saved.")
