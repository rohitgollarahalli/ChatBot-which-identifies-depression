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
    ex = Exercise("x", "X", (Phase("In", 2),), 1, 1, "i", "s")
    slept = []
    breathe.run_exercise(ex, animate=False, sleep=slept.append, write=lambda _l: None)
    assert slept == [2]


def test_makes_no_network_calls(monkeypatch):
    # PR #32 adds a suite-wide no-network guard that will cover this; kept until it merges.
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


@pytest.mark.parametrize(
    "args",
    [
        ["box", "--rounds", "0"],
        ["box", "--rounds", "5"],
        ["4-7-8", "--rounds", "5"],
        ["calm", "--rounds", "61"],
        ["calm", "--rounds", "x"],
        ["box", "--rounds", "-1"],
        ["grounding", "--rounds", "1"],
    ],
)
def test_cli_rejects_bad_rounds(args, capsys):
    with pytest.raises(SystemExit) as exc:
        cli.main(["breathe", *args])
    assert exc.value.code == 2


@pytest.mark.parametrize(("choice", "top"), [("calm", 60), ("box", 4), ("4-7-8", 4)])
def test_cli_accepts_the_top_round_count(choice, top, monkeypatch, capsys):
    monkeypatch.setattr(breathe.time, "sleep", lambda _s: None)
    stdin(monkeypatch, "")
    assert cli.main(["breathe", choice, "--rounds", str(top), "--no-animation"]) == 0
    assert f"Round {top} of {top}" in capsys.readouterr().out


def test_calm_default_is_five_minutes():
    assert EXERCISES["calm"].rounds == 30
    _, _, _, slept = run("calm", animate=False)
    assert sum(slept) == 300


def test_no_input_at_the_start_says_nothing_was_started(monkeypatch, capsys):
    stdin(monkeypatch)  # empty
    assert cli.main(["breathe", "box"]) == 0
    out = capsys.readouterr().out
    assert breathe.NO_INPUT in out and breathe.STOPPED not in out


def test_ctrl_c_during_the_opening_text_exits_cleanly():
    lines = []
    fired = []

    def write(line):
        if len(lines) == 2 and not fired:
            fired.append(True)
            raise KeyboardInterrupt
        lines.append(line)

    assert breathe.cmd_breathe("box", write=write, read=lambda _p: "", emit=lambda _t: None) == 0
    assert breathe.STOPPED in lines


def test_broken_pipe_is_quiet(monkeypatch):
    redirected = []
    monkeypatch.setattr(breathe.os, "dup2", lambda *a: redirected.append(a))

    def write(_line):
        raise BrokenPipeError

    assert breathe.cmd_breathe("box", write=write, read=lambda _p: "") == 0
    assert redirected


def test_cli_without_stdin_is_a_usage_error(monkeypatch, capsys):
    monkeypatch.setattr(sys, "stdin", None)
    assert cli.main(["breathe", "box"]) == 2


def test_grounding_ends_with_the_pointer_to_a_professional(monkeypatch, capsys):
    _, lines, _, _ = run("grounding")
    assert breathe.GROUNDING_CLOSING in lines
    assert "doctor or counsellor" in breathe.GROUNDING_CLOSING


# --- the offer after a check-in ---

PHQ9_BAD_ITEM9 = [*["3"] * 8, "1"]


def _checkin(monkeypatch, capsys, args, *lines):
    stdin(monkeypatch, *lines)
    assert cli.main(["checkin", *args]) == 0
    return capsys.readouterr().out


@pytest.mark.parametrize(
    ("args", "lines", "offered"),
    [
        # PHQ-9 and GAD-7
        (["--measure", "phq9"], [*["2"] * 7, "0", "0", "0"], True),  # 14 Moderate
        (["--measure", "phq9"], [*["3"] * 7, "0", "0", "0"], True),  # 21 Moderately severe
        (["--measure", "phq9"], [*["3"] * 9, "0"], False),  # item 9 above zero
        (["--measure", "phq9"], ["1"] * 9 + ["0"], False),  # 9 Mild
        (["--measure", "phq9"], ["0"] * 9 + ["0"], False),  # Minimal
        (["--measure", "gad7"], [*["2"] * 5, "0", "0", "0"], True),  # 10 Moderate
        (["--measure", "gad7"], [*["3"] * 6, "0", "0"], True),  # 18 Severe
        (["--measure", "gad7"], [*["1"] * 7, "0"], False),  # 7 Mild
        # WHO-5 (declining the PHQ-9 offer with n)
        (["--measure", "who5"], ["0"] * 5 + ["n"], True),  # Very low
        (["--measure", "who5"], ["1", "1", "1", "1", "1", "n"], True),  # 5 Very low
        (["--measure", "who5"], ["2", "2", "2", "2", "2", "n"], True),  # 10 Low
        (["--measure", "who5"], ["3"] * 5, False),  # 15 above the cut-off
        # PHQ-2 (declining the PHQ-9 offer with n)
        (["--measure", "phq2"], ["2", "1", "n"], True),  # 3 at the cut-point
        (["--measure", "phq2"], ["3", "3", "n"], True),
        (["--measure", "phq2"], ["1", "1"], False),  # 2 below
        (["--measure", "phq2"], ["0", "0"], False),
    ],
)
def test_offer_by_band(monkeypatch, capsys, args, lines, offered):
    out = _checkin(monkeypatch, capsys, args, *lines)
    assert (breathe.OFFER_LINE in out) is offered


def test_offer_depends_on_the_last_completed_measure(monkeypatch, capsys):
    # Low WHO-5, then a PHQ-9 taken from the offer that scores minimal: no offer.
    out = _checkin(monkeypatch, capsys, ["--measure", "who5"], *["0"] * 5, "y", *["0"] * 9)
    assert "Minimal" in out and breathe.OFFER_LINE not in out


def test_no_offer_after_item9_then_quit_following_a_who5(monkeypatch, capsys):
    out = _checkin(
        monkeypatch, capsys, ["--measure", "who5"], *["0"] * 5, "y", *PHQ9_BAD_ITEM9, "q"
    )
    assert "988" in out and breathe.OFFER_LINE not in out


def test_no_offer_after_item9_then_quit_following_a_phq2(monkeypatch, capsys):
    out = _checkin(monkeypatch, capsys, ["--measure", "phq2"], "3", "3", "y", *["1"] * 8, "2", "q")
    assert "988" in out and breathe.OFFER_LINE not in out


def test_no_offer_after_item9_then_quit_with_no_earlier_result(monkeypatch, capsys):
    out = _checkin(monkeypatch, capsys, ["--measure", "phq9"], *PHQ9_BAD_ITEM9, "q")
    assert "988" in out and breathe.OFFER_LINE not in out


def test_no_offer_on_a_plain_quit_after_a_qualifying_result(monkeypatch, capsys):
    out = _checkin(monkeypatch, capsys, ["--measure", "who5"], *["0"] * 5, "y", "0", "q")
    assert breathe.OFFER_LINE not in out


def test_cli_rejects_unknown_exercise(capsys):
    with pytest.raises(SystemExit):
        cli.main(["breathe", "yoga"])
