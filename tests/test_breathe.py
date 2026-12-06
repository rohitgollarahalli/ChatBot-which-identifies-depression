import io
import socket
import sys

import pytest

from lisa_companion import breathe, cli
from lisa_companion.breathe import EXERCISES, Exercise, Phase


def stdin(monkeypatch, *lines):
    monkeypatch.setattr(sys, "stdin", io.StringIO("".join(f"{x}\n" for x in lines)))


def run(choice, **kw):
    lines, emitted, slept = [], [], []
    code = breathe.cmd_breathe(
        choice,
        sleep=slept.append,
        read=kw.pop("read", lambda _p: ""),
        write=lines.append,
        emit=emitted.append,
        **kw,
    )
    return code, lines, "".join(emitted), slept


def test_published_timings():
    assert [p.seconds for p in EXERCISES["box"].phases] == [4, 4, 4, 4]
    assert [p.seconds for p in EXERCISES["4-7-8"].phases] == [4, 7, 8]
    assert [p.seconds for p in EXERCISES["calm"].phases] == [5, 5]
    assert len(breathe.GROUNDING_STEPS) == 5
    for number, step in zip((5, 4, 3, 2, 1), breathe.GROUNDING_STEPS, strict=True):
        assert f" {number} " in step


def test_every_exercise_cites_a_source():
    for ex in EXERCISES.values():
        assert ex.source.startswith(("NHS", "Cleveland Clinic")) and "https://" in ex.source


def test_box_runs_without_real_sleeping_and_counts_down():
    code, lines, emitted, slept = run("box", rounds=2)
    assert code == 0
    assert sum(slept) == 2 * 16  # four phases of four seconds, twice
    assert set(slept) == {1}  # live countdown ticks once a second
    assert "Breathe in through your nose (4): 4 3 2 1" in emitted
    assert "\nRound 2 of 2" in lines


def test_no_animation_is_one_line_per_step():
    code, lines, emitted, slept = run("4-7-8", rounds=1, animate=False)
    assert code == 0
    assert emitted == ""
    assert slept == [4, 7, 8]
    assert "  Hold gently for 7 seconds." in lines


def test_default_rounds_come_from_the_exercise():
    _, lines, _, _ = run("box", animate=False)
    assert "\nRound 4 of 4" in lines


def test_framing_is_never_a_treatment_claim():
    _, lines, _, _ = run("box", rounds=1, animate=False)
    text = "\n".join(lines).lower()
    assert "not a treatment" in text
    assert "may help you feel calmer" in text
    assert "ctrl-c" in text
    assert "988" in text or "helpline" in text or "emergency" in text
    assert "cure" not in text and "treats" not in text


def test_ctrl_c_during_timing_exits_cleanly():
    lines = []

    def boom(_seconds):
        raise KeyboardInterrupt

    code = breathe.cmd_breathe(
        "box", sleep=boom, read=lambda _p: "", write=lines.append, emit=lambda _t: None
    )
    assert code == 0
    assert breathe.STOPPED in lines
    assert breathe.DONE not in "\n".join(lines)


def test_ctrl_c_at_the_start_prompt_exits_cleanly():
    def read(_p):
        raise KeyboardInterrupt

    code, lines, _, slept = run("calm", read=read)
    assert code == 0 and breathe.STOPPED in lines and slept == []


def test_grounding_walks_five_steps_and_stops_on_eof():
    code, lines, _, slept = run("grounding")
    assert code == 0 and slept == []
    assert sum(line.startswith("\nStep ") for line in lines) == 5

    answers = iter(["", ""])

    def read(_p):
        try:
            return next(answers)
        except StopIteration:
            raise EOFError from None

    code, lines, _, _ = run("grounding", read=read)
    assert code == 0 and breathe.STOPPED in lines


def test_output_is_plain_text():
    _, lines, emitted, _ = run("box", rounds=1)
    text = "\n".join(lines) + emitted
    assert "\x1b" not in text and "\r" not in text


def test_offer_only_for_moderate_or_higher_and_never_with_self_harm():
    assert breathe.should_offer("Moderate", False)
    assert breathe.should_offer("Severe", False)
    assert not breathe.should_offer("Mild", False)
    assert not breathe.should_offer("Minimal", False)
    assert not breathe.should_offer("Severe", True)


def test_custom_exercise_runs():
    ex = Exercise("x", "X", (Phase("In", 2),), 1, "i", "s")
    slept = []
    breathe.run_exercise(ex, animate=False, sleep=slept.append, write=lambda _l: None)
    assert slept == [2]


def test_makes_no_network_calls(monkeypatch):
    def refuse(*a, **k):
        raise AssertionError("network used")

    monkeypatch.setattr(socket, "socket", refuse)
    monkeypatch.setattr(socket, "create_connection", refuse)
    assert run("box", rounds=1)[0] == 0


# --- the CLI wiring ---


def test_cli_runs_with_no_real_sleep(monkeypatch, capsys):
    monkeypatch.setattr(breathe.time, "sleep", lambda _s: None)
    stdin(monkeypatch, *[""] * 10)
    assert cli.main(["breathe", "box", "--rounds", "1", "--no-animation"]) == 0
    out = capsys.readouterr().out
    assert "Box breathing" in out and "Source: Cleveland Clinic" in out


def test_cli_default_is_calm(monkeypatch, capsys):
    monkeypatch.setattr(breathe.time, "sleep", lambda _s: None)
    stdin(monkeypatch, *[""] * 10)
    assert cli.main(["breathe", "--rounds", "1"]) == 0
    assert "Calm breathing" in capsys.readouterr().out


def test_cli_ctrl_c_has_no_traceback(monkeypatch, capsys):
    def boom(_s):
        raise KeyboardInterrupt

    monkeypatch.setattr(breathe.time, "sleep", boom)
    stdin(monkeypatch, *[""] * 10)
    assert cli.main(["breathe", "box"]) == 0
    captured = capsys.readouterr()
    assert "Traceback" not in captured.out + captured.err
    assert breathe.STOPPED in captured.out


@pytest.mark.parametrize("bad", ["0", "21", "x", "-1"])
def test_cli_rejects_bad_rounds(bad, capsys):
    with pytest.raises(SystemExit) as exc:
        cli.main(["breathe", "box", "--rounds", bad])
    assert exc.value.code == 2


def test_cli_rejects_unknown_exercise(capsys):
    with pytest.raises(SystemExit):
        cli.main(["breathe", "yoga"])


def test_checkin_offers_breathe_after_moderate_score(monkeypatch, capsys):
    stdin(monkeypatch, *["2"] * 7, "0", "0", "0")  # PHQ-9 total 14 (Moderate), item 9 = 0
    assert cli.main(["checkin"]) == 0
    assert breathe.OFFER_LINE in capsys.readouterr().out


def test_checkin_does_not_offer_for_minimal_score(monkeypatch, capsys):
    stdin(monkeypatch, *["0"] * 10)
    assert cli.main(["checkin"]) == 0
    assert breathe.OFFER_LINE not in capsys.readouterr().out


def test_checkin_does_not_offer_when_item9_is_above_zero(monkeypatch, capsys):
    stdin(monkeypatch, *["3"] * 8, "1", "0", "q")
    assert cli.main(["checkin"]) == 0
    assert breathe.OFFER_LINE not in capsys.readouterr().out
