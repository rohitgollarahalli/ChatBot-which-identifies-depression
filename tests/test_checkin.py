import io
import subprocess
import sys

import pytest

from moodcheck import cli
from moodcheck.helplines import crisis_message
from moodcheck.safety import CRISIS_MESSAGE, DISCLAIMER
from moodcheck.screening.flow import run_checkin
from moodcheck.screening.model import CREDIT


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
    assert out.count("Please type one of 0, 1, 2, 3, or q to quit.") == 6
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
    message = crisis_message(None)
    assert message in out
    # shown before the results, i.e. before the difficulty question is even asked
    assert out.index(message) < out.index("how difficult")
    # top and bottom of the results: three appearances in total
    assert out.count(message) == 3
    first_result = out.index("PHQ-9 result")
    assert message in out[:first_result]
    assert out.rindex(message) > out.index("Kroenke")


def test_crisis_shown_even_when_the_total_is_one():
    result, out, _ = _run(["0"] * 8 + ["1"] + ["0"])
    assert result.total == 1 and result.band == "Minimal" and result.self_harm
    assert crisis_message(None) in out


def test_item_nine_zero_shows_no_crisis_message():
    _, out, _ = _run(["3"] * 8 + ["0", "3"])
    assert crisis_message(None) not in out


def test_crisis_message_is_country_aware():
    _, out, _ = _run(["0"] * 8 + ["1"] + ["0"], country="AU")
    assert "13 11 14" in out
    assert crisis_message("AU") in out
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
    assert "moodcheck checkin" in out


def test_checkin_help_does_not_load_sklearn():
    code = (
        "import sys\nfrom moodcheck.cli import main\n"
        "try:\n    main(['checkin', '--help'])\nexcept SystemExit:\n    pass\n"
        "assert 'sklearn' not in sys.modules\n"
    )
    result = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
