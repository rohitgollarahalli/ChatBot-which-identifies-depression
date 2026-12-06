import io
import random
import sys

import pytest

from lisa_companion import cli, history, safety_plan, vault
from lisa_companion.conversation.eliza import ElizaEngine
from lisa_companion.conversation.session import run
from lisa_companion.screening.flow import run_checkin_outcome
from lisa_companion.vault import Vault

PASS = "correct horse battery"
SECRET = "Call Aunt Zorbaluna on 555-0123"
WARNING = "Zebrafish dreams at midnight"
CRISIS_TEXT = "i want to kill myself"
PHQ9_FLAG = ["0"] * 8 + ["3", "1"]


class Passwords:
    def __init__(self, *answers):
        self.answers = list(answers)
        self.prompts = []

    def __call__(self, prompt):
        self.prompts.append(prompt)
        return self.answers.pop(0)


def feeder(lines):
    feed = iter(lines)

    def read(_prompt):
        try:
            return next(feed)
        except StopIteration:
            raise EOFError from None

    return read


# one section's answers: items, then a blank line to finish
FULL = [
    WARNING,
    "",
    "walk",
    "",
    "park",
    "",
    SECRET,
    "",
    "my clinic 555-0100",
    "",
    "ask a friend",
    "",
]


def make_plan(directory, with_history=False):
    out = []
    getpass = Passwords(PASS, PASS)
    code = safety_plan.cmd_write(
        True, "US", read=feeder(FULL), getpass=getpass, write=out.append, directory=directory
    )
    assert code == 0, out
    return out


# --- CRUD -------------------------------------------------------------------------------


def test_create_show_roundtrip(fast_kdf, isolated_data_dir):
    make_plan(isolated_data_dir)
    out = []
    assert (
        safety_plan.cmd_show(
            "US", getpass=Passwords(PASS), write=out.append, directory=isolated_data_dir
        )
        == 0
    )
    text = "\n".join(out)
    assert WARNING in text and SECRET in text and "my clinic 555-0100" in text
    assert "988" in text  # pre-filled helpline for the country
    for section in safety_plan.SECTIONS:
        assert section.title in text
    assert "not a crisis service" in text


def test_helplines_are_shown_above_users_entries_and_never_lost(fast_kdf, isolated_data_dir):
    code = safety_plan.cmd_write(
        True,
        "GB",
        read=feeder([WARNING, "", "", "", "", "Dr Quill 555-0199", "", ""]),
        getpass=Passwords(PASS, PASS),
        write=lambda _t: None,
        directory=isolated_data_dir,
    )
    assert code == 0
    plan = Vault.open(PASS, isolated_data_dir).safety_plan()
    assert plan["professionals"] == ["Dr Quill 555-0199"]  # nothing copied into the file
    out = []
    safety_plan.cmd_show(
        "GB", getpass=Passwords(PASS), write=out.append, directory=isolated_data_dir
    )
    text = "\n".join(out)
    assert "116 123" in text and "Dr Quill 555-0199" in text  # current Samaritans line
    assert "988" not in text.split("Making my surroundings safer")[0]
    assert text.index("116 123") < text.index("Dr Quill")


def test_skip_everything_saves_nothing(fast_kdf, isolated_data_dir):
    out = []
    code = safety_plan.cmd_write(
        True,
        "US",
        read=feeder([""] * 6),
        getpass=Passwords(PASS, PASS),
        write=out.append,
        directory=isolated_data_dir,
    )
    assert code == 1
    assert not isolated_data_dir.exists() or not any(isolated_data_dir.glob("history.*"))


def test_create_twice_refused_and_edit_without_plan_refused(fast_kdf, isolated_data_dir):
    out = []
    assert (
        safety_plan.cmd_write(
            False,
            "US",
            read=feeder([]),
            getpass=Passwords(PASS, PASS),
            write=out.append,
            directory=isolated_data_dir,
        )
        == 1
    )
    make_plan(isolated_data_dir)
    out.clear()
    assert (
        safety_plan.cmd_write(
            True,
            "US",
            read=feeder([]),
            getpass=Passwords(PASS),
            write=out.append,
            directory=isolated_data_dir,
        )
        == 1
    )
    assert "lisa safety-plan edit" in "\n".join(out)


def test_edit_replaces_and_skips(fast_kdf, isolated_data_dir):
    make_plan(isolated_data_dir)
    answers = ["new warning", "", "", "", "-", "", "", ""]
    code = safety_plan.cmd_write(
        False,
        "US",
        read=feeder(answers),
        getpass=Passwords(PASS),
        write=lambda _t: None,
        directory=isolated_data_dir,
    )
    assert code == 0
    plan = Vault.open(PASS, isolated_data_dir).safety_plan()
    assert plan["warning_signs"] == ["new warning"]
    assert plan["coping"] == ["walk"]
    assert plan["people"] == []
    assert "my clinic 555-0100" in plan["professionals"]


def test_cancel_midway_saves_nothing(fast_kdf, isolated_data_dir):
    out = []
    code = safety_plan.cmd_write(
        True,
        "US",
        read=feeder([WARNING, ""]),
        getpass=Passwords(PASS, PASS),
        write=out.append,
        directory=isolated_data_dir,
    )
    assert code == 1 and "Nothing was saved" in "\n".join(out)
    assert not Vault.exists(isolated_data_dir)


def test_control_characters_are_removed(fast_kdf, isolated_data_dir):
    safety_plan.cmd_write(
        True,
        "US",
        read=feeder(["a\x1b[31mred\x07", "", *[""] * 5]),
        getpass=Passwords(PASS, PASS),
        write=lambda _t: None,
        directory=isolated_data_dir,
    )
    plan = Vault.open(PASS, isolated_data_dir).safety_plan()
    assert plan["warning_signs"] == ["a[31mred"]


def test_delete_keeps_history_and_removes_plan(fast_kdf, isolated_data_dir):
    v = Vault.create(PASS, isolated_data_dir)
    from lisa_companion.screening.measures import MEASURES

    v.add(MEASURES["phq9"].score([1] * 9, 1))
    v.set_safety_plan({"warning_signs": [SECRET]})
    out = []
    assert (
        safety_plan.cmd_delete(
            False,
            read=feeder(["no"]),
            getpass=Passwords(PASS),
            write=out.append,
            directory=isolated_data_dir,
        )
        == 1
    )
    assert Vault.open(PASS, isolated_data_dir).safety_plan() is not None
    assert (
        safety_plan.cmd_delete(
            False,
            read=feeder(["DELETE"]),
            getpass=Passwords(PASS),
            write=out.append,
            directory=isolated_data_dir,
        )
        == 0
    )
    reopened = Vault.open(PASS, isolated_data_dir)
    assert reopened.safety_plan() is None
    assert len(reopened.records()) == 1


def test_delete_removes_file_when_nothing_else_is_in_it(fast_kdf, isolated_data_dir):
    make_plan(isolated_data_dir)
    assert (
        safety_plan.cmd_delete(
            True, getpass=Passwords(PASS), write=lambda _t: None, directory=isolated_data_dir
        )
        == 0
    )
    assert not (isolated_data_dir / "history.lisa").exists()


def test_delete_without_plan(fast_kdf, isolated_data_dir):
    out = []
    assert safety_plan.cmd_delete(True, write=out.append, directory=isolated_data_dir) == 0
    Vault.create(PASS, isolated_data_dir)
    assert (
        safety_plan.cmd_delete(
            True, getpass=Passwords(PASS), write=out.append, directory=isolated_data_dir
        )
        == 0
    )
    assert (isolated_data_dir / "history.lisa").exists()
    assert out.count("No safety plan to delete.") == 2


# --- encryption at rest -----------------------------------------------------------------


def test_nothing_readable_on_disk(fast_kdf, isolated_data_dir):
    make_plan(isolated_data_dir)
    blob = b"".join(p.read_bytes() for p in isolated_data_dir.iterdir() if p.is_file())
    for needle in (SECRET, WARNING, "Zorbaluna", "clinic", "walk", "safety_plan"):
        assert needle.encode() not in blob


def test_history_and_plan_survive_each_other(fast_kdf, isolated_data_dir):
    from lisa_companion.screening.measures import MEASURES

    v = Vault.create(PASS, isolated_data_dir)
    v.set_safety_plan({"coping": ["tea"]})
    v.add(MEASURES["phq9"].score([1] * 9, 1))  # add keeps the plan
    other = Vault.open(PASS, isolated_data_dir)
    assert other.safety_plan() == {"coping": ["tea"]}
    other.change_passphrase("another long phrase")  # re-encrypt keeps the plan
    assert Vault.open("another long phrase", isolated_data_dir).safety_plan() == {"coping": ["tea"]}
    assert len(Vault.open("another long phrase", isolated_data_dir).records()) == 1


def test_oversized_plan_refused(fast_kdf, isolated_data_dir):
    v = Vault.create(PASS, isolated_data_dir)
    with pytest.raises(vault.VaultError):
        v.set_safety_plan({"coping": ["x" * (vault.MAX_ENTRY_CHARS + 1)]})


def test_wrong_passphrase_shows_nothing(fast_kdf, isolated_data_dir):
    make_plan(isolated_data_dir)
    out = []
    code = safety_plan.cmd_show(
        "US",
        getpass=Passwords("wrong one 1", "wrong one 2", "wrong one 3"),
        write=out.append,
        directory=isolated_data_dir,
    )
    assert code == 1
    assert SECRET not in "\n".join(out)


def test_no_tty_refuses_passphrase(monkeypatch, fast_kdf, isolated_data_dir, capsys):
    make_plan(isolated_data_dir)
    monkeypatch.setattr(sys, "stdin", io.StringIO("whatever\n"))
    assert cli.main(["safety-plan", "show"]) == 1
    assert "interactive terminal" in capsys.readouterr().err


def test_cli_wiring_show_without_plan(monkeypatch, capsys, isolated_data_dir):
    monkeypatch.setattr(sys, "stdin", io.StringIO(""))
    assert cli.main(["safety-plan", "show"]) == 0
    assert "lisa safety-plan create" in capsys.readouterr().out
    assert cli.main(["safety-plan", "delete", "--yes"]) == 0


# --- the crisis trigger -----------------------------------------------------------------


def chat(lines, hook):
    out = []
    run(
        ElizaEngine(random.Random(0)),
        read=feeder(lines),
        write=out.append,
        country="US",
        on_crisis=hook,
    )
    return out


def hook_with(directory, answers, passwords, interactive=True):
    def hook(read, write):
        return safety_plan.offer_plan(
            "US",
            read=read,
            write=write,
            getpass=passwords,
            directory=directory,
            interactive=interactive,
        )

    return hook


def test_chat_shows_helplines_before_plan(fast_kdf, isolated_data_dir):
    make_plan(isolated_data_dir)
    out = chat([CRISIS_TEXT, "y", "good-bye"], hook_with(isolated_data_dir, None, Passwords(PASS)))
    joined = "\n".join(out)
    assert SECRET in joined
    first_crisis = next(i for i, line in enumerate(out) if "988" in line)
    plan_at = next(i for i, line in enumerate(out) if SECRET in line)
    assert first_crisis < plan_at
    assert out[-1].startswith("Please remember")  # the reminder stays last


def test_chat_declined_offer_still_shows_helplines(fast_kdf, isolated_data_dir):
    make_plan(isolated_data_dir)
    out = chat([CRISIS_TEXT, "n"], hook_with(isolated_data_dir, None, Passwords()))
    joined = "\n".join(out)
    assert "988" in joined and SECRET not in joined


def test_chat_wrong_passphrase_does_not_break(fast_kdf, isolated_data_dir):
    make_plan(isolated_data_dir)
    out = chat(
        [CRISIS_TEXT, "y"],
        hook_with(isolated_data_dir, None, Passwords("bad pass 1", "bad pass 2", "bad pass 3")),
    )
    joined = "\n".join(out)
    assert "988" in joined and SECRET not in joined
    assert "still here for you" in joined


def test_chat_no_plan_suggests_create(fast_kdf, isolated_data_dir):
    out = chat([CRISIS_TEXT], hook_with(isolated_data_dir, None, Passwords()))
    assert any("lisa safety-plan create" in line for line in out)
    assert not isolated_data_dir.exists()


def test_chat_vault_without_plan(fast_kdf, isolated_data_dir):
    Vault.create(PASS, isolated_data_dir)
    out = chat([CRISIS_TEXT, "y"], hook_with(isolated_data_dir, None, Passwords(PASS)))
    assert any("lisa safety-plan create" in line for line in out)


def test_no_terminal_never_prompts(fast_kdf, isolated_data_dir):
    make_plan(isolated_data_dir)
    out = chat([CRISIS_TEXT], hook_with(isolated_data_dir, None, Passwords(), interactive=False))
    assert SECRET not in "\n".join(out)
    assert "Show my safety plan?" not in "\n".join(out)


def test_only_offered_once_per_chat(fast_kdf, isolated_data_dir):
    calls = []
    chat([CRISIS_TEXT, CRISIS_TEXT, "good-bye"], lambda r, w: calls.append(1))
    assert calls == [1]


def test_hook_error_does_not_end_chat(fast_kdf):
    def boom(read, write):
        raise RuntimeError("x")

    out = chat([CRISIS_TEXT, "hello there", "good-bye"], boom)
    assert any("988" in line for line in out)
    assert len(out) > 6


def test_not_triggered_without_crisis():
    calls = []
    chat(["i am a bit tired today", "good-bye"], lambda r, w: calls.append(1))
    assert calls == []


def test_checkin_item9_offers_plan_after_helplines(fast_kdf, isolated_data_dir):
    make_plan(isolated_data_dir)
    out = []
    answers = feeder([*PHQ9_FLAG, "y"])
    outcome = run_checkin_outcome(
        "phq9",
        "US",
        read=answers,
        write=out.append,
        on_crisis=hook_with(isolated_data_dir, None, Passwords(PASS)),
    )
    assert outcome.result.self_harm
    header_at = out.index(safety_plan.HEADER)
    closing = max(
        i for i, line in enumerate(out) if "Please reach out to one of them first" in line
    )
    assert closing < header_at


def test_checkin_without_item9_has_no_offer(fast_kdf, isolated_data_dir):
    calls = []
    run_checkin_outcome(
        "phq9",
        "US",
        read=feeder(["0"] * 9 + ["0"]),
        write=lambda _t: None,
        on_crisis=lambda r, w: calls.append(1),
    )
    assert calls == []


def test_checkin_quit_after_item9_offers_once(fast_kdf):
    calls = []
    run_checkin_outcome(
        "phq9",
        "US",
        read=feeder(["0"] * 8 + ["2", "q"]),
        write=lambda _t: None,
        on_crisis=lambda r, w: calls.append(1),
    )
    assert calls == [1]


def test_cli_chat_crisis_without_plan_suggests_create(monkeypatch, capsys, isolated_data_dir):
    monkeypatch.setattr(sys, "stdin", io.StringIO(f"{CRISIS_TEXT}\ngood-bye\n"))
    assert cli.main(["chat", "--country", "US"]) == 0
    assert "lisa safety-plan create" in capsys.readouterr().out


# --- the offer prompt must never swallow a user's message --------------------------------


def test_offer_is_asked_once_and_only_yes_means_yes(fast_kdf, isolated_data_dir):
    make_plan(isolated_data_dir)
    prompts = []

    def read(prompt):
        prompts.append(prompt)
        return "maybe"

    out = []
    left = safety_plan.offer_plan(
        "US",
        read=read,
        write=out.append,
        getpass=Passwords(),
        directory=isolated_data_dir,
        interactive=True,
    )
    assert len(prompts) == 1 and left == "maybe"
    assert "y/N" in prompts[0]
    assert SECRET not in "\n".join(out)


@pytest.mark.parametrize("answer", ["", "n", "No", "  "])
def test_plain_no_leaves_nothing_over(fast_kdf, isolated_data_dir, answer):
    make_plan(isolated_data_dir)
    left = safety_plan.offer_plan(
        "US",
        read=lambda _p: answer,
        write=lambda _t: None,
        getpass=Passwords(),
        directory=isolated_data_dir,
        interactive=True,
    )
    assert left is None


@pytest.mark.parametrize("exc", [EOFError, KeyboardInterrupt])
def test_eof_and_ctrl_c_at_offer_are_quiet(fast_kdf, isolated_data_dir, exc):
    make_plan(isolated_data_dir)

    def read(_p):
        raise exc

    out = []
    left = safety_plan.offer_plan(
        "US",
        read=read,
        write=out.append,
        getpass=Passwords(),
        directory=isolated_data_dir,
        interactive=True,
    )
    assert left is None and SECRET not in "\n".join(out)


def test_crisis_line_typed_at_offer_prompt_gets_helplines(fast_kdf, isolated_data_dir):
    make_plan(isolated_data_dir)
    out = chat(
        [CRISIS_TEXT, "I really do want to die", "good-bye"],
        hook_with(isolated_data_dir, None, Passwords()),
    )
    joined = "\n".join(out)
    assert "Please type y or n" not in joined
    assert SECRET not in joined
    # the second crisis message was screened: the short reminder with the helpline was shown
    assert sum("988" in line for line in out) >= 3


def test_plain_text_at_offer_prompt_gets_a_normal_reply(fast_kdf, isolated_data_dir):
    make_plan(isolated_data_dir)
    out = chat(
        [CRISIS_TEXT, "i feel very tired of everything lately", "good-bye"],
        hook_with(isolated_data_dir, None, Passwords()),
    )
    crisis_end = next(i for i, line in enumerate(out) if "988" in line)
    # an engine reply to that line follows the crisis message
    assert len(out) > crisis_end + 3
    assert "Please type y or n" not in "\n".join(out)


def test_eof_at_offer_prompt_ends_chat_cleanly(fast_kdf, isolated_data_dir):
    make_plan(isolated_data_dir)
    out = chat([CRISIS_TEXT], hook_with(isolated_data_dir, None, Passwords()))
    assert any("988" in line for line in out)


# --- later review fixes ------------------------------------------------------------------


def test_plan_file_has_newer_version_so_old_lisa_refuses_it(fast_kdf, isolated_data_dir):
    v = Vault.create(PASS, isolated_data_dir)
    path = isolated_data_dir / "history.lisa"

    def version():
        import json

        return json.loads(path.read_bytes().split(b"\n")[0])["version"]

    assert version() == 1
    v.set_safety_plan({"coping": ["tea"]})
    assert version() == vault.PLAN_FORMAT_VERSION == 2
    assert Vault.open(PASS, isolated_data_dir).safety_plan() == {"coping": ["tea"]}


def test_clear_plan_goes_back_to_version_1_when_history_remains(fast_kdf, isolated_data_dir):
    import json

    from lisa_companion.screening.measures import MEASURES

    v = Vault.create(PASS, isolated_data_dir)
    v.add(MEASURES["phq9"].score([1] * 9, 1))
    v.set_safety_plan({"coping": ["tea"]})
    v.clear_safety_plan()
    header = json.loads((isolated_data_dir / "history.lisa").read_bytes().split(b"\n")[0])
    assert header["version"] == 1


def test_clear_rechecks_records_under_the_lock(fast_kdf, isolated_data_dir):
    """A record added by another process after this vault was opened is never wiped."""
    from lisa_companion.screening.measures import MEASURES

    mine = Vault.create(PASS, isolated_data_dir)
    mine.set_safety_plan({"coping": ["tea"]})
    Vault.open(PASS, isolated_data_dir).add(MEASURES["phq9"].score([1] * 9, 1))
    mine.clear_safety_plan()  # mine saw no records
    assert len(Vault.open(PASS, isolated_data_dir).records()) == 1


def test_edit_clearing_everything_points_to_delete(fast_kdf, isolated_data_dir):
    safety_plan.cmd_write(
        True,
        "US",
        read=feeder([WARNING, "", *[""] * 5]),
        getpass=Passwords(PASS, PASS),
        write=lambda _t: None,
        directory=isolated_data_dir,
    )
    out = []
    code = safety_plan.cmd_write(
        False,
        "US",
        read=feeder(["-", *[""] * 5]),
        getpass=Passwords(PASS),
        write=out.append,
        directory=isolated_data_dir,
    )
    text = "\n".join(out)
    assert code == 1
    assert "All sections are empty. Use `lisa safety-plan delete` to remove the plan." in text
    assert "nothing was saved" not in text.lower()
    assert Vault.open(PASS, isolated_data_dir).safety_plan()["warning_signs"] == [WARNING]


def test_history_delete_warning_and_export_note(monkeypatch, capsys, fast_kdf, isolated_data_dir):
    Vault.create(PASS, isolated_data_dir)
    monkeypatch.setattr(sys, "stdin", io.StringIO("no\n"))
    cli.main(["history", "delete"])
    assert "if you saved one" in capsys.readouterr().out
    out = []
    history.cmd_export(
        isolated_data_dir.parent / "x.json",
        getpass=Passwords(PASS),
        write=out.append,
        directory=isolated_data_dir,
    )
    assert "safety plan" in "\n".join(out) and "not included" in "\n".join(out)


# --- round 2: check-in offer, limits, symlink ---------------------------------------------


def checkin_with_offer(isolated_data_dir, typed, answers=None):
    make_plan(isolated_data_dir)
    out = []
    run_checkin_outcome(
        "phq9",
        "US",
        read=feeder([*(answers or [*["0"] * 8, "1", "1"]), typed]),
        write=out.append,
        on_crisis=hook_with(isolated_data_dir, None, Passwords()),
    )
    return out


def test_checkin_crisis_line_at_offer_shows_helplines(fast_kdf, isolated_data_dir):
    from lisa_companion.helplines import crisis_reminder

    out = checkin_with_offer(isolated_data_dir, "I want to die")
    assert crisis_reminder("US") in out
    assert out.index(crisis_reminder("US")) > max(
        i for i, line in enumerate(out) if "Please reach out to one of them first" in line
    )
    assert any("run `lisa chat`" in line for line in out)
    assert (
        out[-1].startswith("The check-in is just the questionnaire")
        or "Nothing was saved" in out[-1]
    )


def test_checkin_plain_text_at_offer_gets_gentle_line(fast_kdf, isolated_data_dir):
    from lisa_companion.helplines import crisis_reminder

    out = checkin_with_offer(isolated_data_dir, "thanks, tell me more")
    assert any("run `lisa chat`" in line for line in out)
    assert crisis_reminder("US") not in out  # not a crisis line, so no extra reminder


def test_checkin_quit_after_item9_same_behaviour(fast_kdf, isolated_data_dir):
    from lisa_companion.helplines import crisis_reminder

    out = checkin_with_offer(isolated_data_dir, "I want to die", [*["0"] * 8, "2", "q"][:10])
    assert any("run `lisa chat`" in line for line in out)
    assert crisis_reminder("US") in out
    assert not any("Please type y or n" in line for line in out)


def test_create_with_nothing_entered_says_nothing_to_save(fast_kdf, isolated_data_dir):
    out = []
    safety_plan.cmd_write(
        True,
        "US",
        read=feeder([""] * 6),
        getpass=Passwords(PASS, PASS),
        write=out.append,
        directory=isolated_data_dir,
    )
    assert "Nothing to save." in out
    assert not any("delete" in line for line in out)


def test_section_limit_message(fast_kdf, isolated_data_dir):
    out = []
    safety_plan._ask_entries(
        safety_plan.SECTIONS[0],
        None,
        feeder([f"item {i}" for i in range(vault.MAX_PLAN_ENTRIES + 5)]),
        out.append,
    )
    assert "That's the limit for this section (30). Moving on." in out


def test_clear_refuses_symlinked_file(fast_kdf, isolated_data_dir, tmp_path):
    v = Vault.create(PASS, isolated_data_dir)
    v.set_safety_plan({"coping": ["tea"]})
    real = tmp_path / "real.lisa"
    path = isolated_data_dir / "history.lisa"
    path.rename(real)
    path.symlink_to(real)
    with pytest.raises(vault.VaultError):
        v.clear_safety_plan()
    assert real.exists()


def test_who5_then_phq9_item9_offers_plan_once(fast_kdf, isolated_data_dir):
    make_plan(isolated_data_dir)
    out = []
    outcome = run_checkin_outcome(
        "who5",
        "US",
        read=feeder(["0"] * 5 + ["y", *PHQ9_FLAG, "y"]),
        write=out.append,
        on_crisis=hook_with(isolated_data_dir, None, Passwords(PASS)),
    )
    assert [r.measure_id for r in outcome.results] == ["who5", "phq9"]
    assert out.count(safety_plan.HEADER) == 1 and SECRET in "\n".join(out)
