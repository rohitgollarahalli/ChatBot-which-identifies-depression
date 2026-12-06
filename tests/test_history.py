import io
import json
import os
import sys
from pathlib import Path

import pytest

from lisa_companion import cli, history, vault
from lisa_companion.vault import Vault

PASS = "correct horse battery"
# Eight 1s, item 9 = 0, difficulty = 1: PHQ-9 total 8, Mild, no self-harm.
PHQ9_MILD = ["1"] * 8 + ["0", "1"]
# Item 9 = 3 raises the self-harm flag.
PHQ9_FLAG = ["0"] * 8 + ["3", "1"]


class Passwords:
    """A fake getpass that records its prompts and never echoes."""

    def __init__(self, *answers):
        self.answers = list(answers)
        self.prompts = []

    def __call__(self, prompt):
        self.prompts.append(prompt)
        return self.answers.pop(0)


def _stdin(monkeypatch, lines):
    monkeypatch.setattr(sys, "stdin", io.StringIO("".join(f"{x}\n" for x in lines)))


def _fake_getpass(monkeypatch, *answers):
    fake = Passwords(*answers)
    monkeypatch.setattr(history, "_default_getpass", fake)
    return fake


def _data_dir():
    return vault.default_data_dir()


def test_checkin_without_save_writes_nothing(monkeypatch, capsys, fast_kdf, isolated_data_dir):
    _stdin(monkeypatch, PHQ9_MILD)
    assert cli.main(["checkin"]) == 0
    assert "Save this result" not in capsys.readouterr().out
    assert not isolated_data_dir.exists()
    assert not os.path.exists(isolated_data_dir.parent) or not any(
        isolated_data_dir.parent.iterdir()
    )


def test_checkin_save_declined_writes_nothing(monkeypatch, capsys, fast_kdf, isolated_data_dir):
    _stdin(monkeypatch, [*PHQ9_MILD, "n"])
    pw = _fake_getpass(monkeypatch)
    assert cli.main(["checkin", "--save"]) == 0
    out = capsys.readouterr().out
    assert "Save this result to your encrypted local history?" in out
    assert "Nothing was saved." in out
    assert pw.prompts == [] and not isolated_data_dir.exists()


def test_checkin_save_creates_vault_then_appends(monkeypatch, capsys, fast_kdf):
    _stdin(monkeypatch, [*PHQ9_MILD, "y"])
    pw = _fake_getpass(monkeypatch, PASS, PASS)
    assert cli.main(["checkin", "--save"]) == 0
    out = capsys.readouterr().out
    assert "NO recovery" in out and "(encrypted)" in out
    assert len(pw.prompts) == 2
    _stdin(monkeypatch, [*PHQ9_FLAG, "yes"])
    _fake_getpass(monkeypatch, PASS)
    assert cli.main(["checkin", "--save"]) == 0
    records = Vault.open(PASS).records()
    assert [r["total"] for r in records] == [8, 3]
    assert records[1]["self_harm"] is True


def test_saved_file_has_no_chat_text_or_plaintext(monkeypatch, fast_kdf):
    _stdin(monkeypatch, [*PHQ9_MILD, "y"])
    _fake_getpass(monkeypatch, PASS, PASS)
    cli.main(["checkin", "--save"])
    blob = (_data_dir() / "history.lisa").read_bytes()
    assert b"Mild" not in blob
    assert sorted(Vault.open(PASS).records()[0]) == sorted(vault.RECORD_KEYS)


def test_mismatched_or_short_passphrase_saves_nothing(
    monkeypatch, capsys, fast_kdf, isolated_data_dir
):
    _stdin(monkeypatch, [*PHQ9_MILD, "y"])
    _fake_getpass(monkeypatch, "short", PASS, "different one", PASS, "x", "y", "z")
    assert cli.main(["checkin", "--save"]) == 0
    out = capsys.readouterr().out
    assert "at least 8 characters" in out and "did not match" in out
    assert "Nothing was saved." in out
    assert not (isolated_data_dir / "history.lisa").exists()


def test_save_with_wrong_passphrase_keeps_existing_file(monkeypatch, capsys, fast_kdf):
    _stdin(monkeypatch, [*PHQ9_MILD, "y"])
    _fake_getpass(monkeypatch, PASS, PASS)
    cli.main(["checkin", "--save"])
    before = (_data_dir() / "history.lisa").read_bytes()
    _stdin(monkeypatch, [*PHQ9_MILD, "y"])
    _fake_getpass(monkeypatch, "bad passphrase 1", "bad passphrase 2", "bad passphrase 3")
    assert cli.main(["checkin", "--save"]) == 0
    assert "Your existing history file was not changed" in capsys.readouterr().out
    assert (_data_dir() / "history.lisa").read_bytes() == before


def test_save_to_corrupt_file_never_overwrites(monkeypatch, capsys, fast_kdf):
    _stdin(monkeypatch, [*PHQ9_MILD, "y"])
    _fake_getpass(monkeypatch, PASS, PASS)
    cli.main(["checkin", "--save"])
    path = _data_dir() / "history.lisa"
    blob = bytearray(path.read_bytes())
    blob[-3] ^= 1
    path.write_bytes(bytes(blob))
    _stdin(monkeypatch, [*PHQ9_MILD, "y"])
    _fake_getpass(monkeypatch, PASS)
    cli.main(["checkin", "--save"])
    cap = capsys.readouterr()
    assert "changed or is damaged" in cap.err
    assert path.read_bytes() == bytes(blob)


def _seed(monkeypatch, *runs):
    for measure, lines in runs:
        _stdin(monkeypatch, [*lines, "y"])
        first = not Vault.exists()
        _fake_getpass(monkeypatch, *([PASS, PASS] if first else [PASS]))
        cli.main(["checkin", "--measure", measure, "--save"])


def test_history_show_lists_and_trends(monkeypatch, capsys, fast_kdf):
    _seed(
        monkeypatch,
        ("phq9", ["2"] * 8 + ["0", "1"]),  # 16
        ("phq9", ["1"] * 8 + ["0", "1"]),  # 8
        ("gad7", ["1"] * 7 + ["0"]),  # 7
    )
    capsys.readouterr()
    _fake_getpass(monkeypatch, PASS)
    assert cli.main(["history", "show"]) == 0
    out = capsys.readouterr().out
    assert "PHQ-9" in out and "16/27" in out and "8/27" in out and "GAD-7" in out
    assert "PHQ-9 (lower is better): 16 → 8" in out
    assert "GAD-7:" not in out.split("Trend")[1]  # one result is not a trend
    assert "not a diagnosis" in out
    assert "988" not in out  # no self-harm result, no crisis block

    _fake_getpass(monkeypatch, PASS)
    assert cli.main(["history", "show", "--measure", "gad7"]) == 0
    out = capsys.readouterr().out
    assert "GAD-7" in out and "16/27" not in out


def test_history_show_crisis_line_for_self_harm(monkeypatch, capsys, fast_kdf):
    _seed(monkeypatch, ("phq9", PHQ9_FLAG))
    capsys.readouterr()
    _fake_getpass(monkeypatch, PASS)
    cli.main(["history", "show", "--country", "gb"])
    out = capsys.readouterr().out
    assert "116 123" in out and "thoughts of self-harm" in out


def test_history_show_without_history(capsys):
    assert cli.main(["history", "show"]) == 0
    assert "No saved history yet" in capsys.readouterr().out


def test_history_show_wrong_passphrase(monkeypatch, capsys, fast_kdf):
    _seed(monkeypatch, ("phq9", PHQ9_MILD))
    capsys.readouterr()
    _fake_getpass(monkeypatch, "nope nope 1", "nope nope 2", "nope nope 3")
    assert cli.main(["history", "show"]) == 1
    cap = capsys.readouterr()
    assert "wrong passphrase" in cap.out and "too many" in cap.err


def test_history_export(monkeypatch, capsys, fast_kdf, tmp_path):
    _seed(monkeypatch, ("phq9", PHQ9_MILD))
    capsys.readouterr()
    out_file = tmp_path / "export.json"
    _fake_getpass(monkeypatch, PASS)
    assert cli.main(["history", "export", str(out_file)]) == 0
    assert "NOT encrypted" in capsys.readouterr().out
    assert json.loads(out_file.read_text())["records"][0]["total"] == 8
    _fake_getpass(monkeypatch, PASS)
    assert cli.main(["history", "export", str(out_file)]) == 1
    assert "already exists" in capsys.readouterr().err


def test_history_passphrase_change(monkeypatch, capsys, fast_kdf):
    _seed(monkeypatch, ("phq9", PHQ9_MILD))
    new = "another long passphrase"
    _fake_getpass(monkeypatch, PASS, new, new)
    assert cli.main(["history", "passphrase"]) == 0
    with pytest.raises(vault.WrongPassphraseError):
        Vault.open(PASS)
    assert len(Vault.open(new).records()) == 1


def test_history_delete_requires_typing_delete(monkeypatch, capsys, fast_kdf):
    _seed(monkeypatch, ("phq9", PHQ9_MILD))
    capsys.readouterr()
    _stdin(monkeypatch, ["no"])
    assert cli.main(["history", "delete"]) == 1
    assert (_data_dir() / "history.lisa").exists()
    _stdin(monkeypatch, ["DELETE"])
    assert cli.main(["history", "delete"]) == 0
    out = capsys.readouterr().out
    assert "full-disk encryption" in out
    assert not _data_dir().exists()


def test_history_delete_yes(monkeypatch, capsys, fast_kdf):
    _seed(monkeypatch, ("phq9", PHQ9_MILD))
    assert cli.main(["history", "delete", "--yes"]) == 0
    assert not (_data_dir() / "history.lisa").exists()
    assert cli.main(["history", "delete", "--yes"]) == 0
    assert "No saved history" in capsys.readouterr().out


def test_no_passphrase_option_in_argv_or_env():
    parser = cli.build_parser()
    for argv in (
        ["checkin", "--save", "--passphrase", "x"],
        ["history", "show", "--passphrase", "x"],
    ):
        with pytest.raises(SystemExit):
            parser.parse_args(argv)


def test_real_getpass_is_used_without_echo(monkeypatch):
    calls = []
    monkeypatch.setattr(history, "_stdin_is_tty", lambda: True)
    monkeypatch.setattr(history._getpass, "getpass", lambda prompt: calls.append(prompt) or "pw")
    assert history._default_getpass("Prompt: ") == "pw" and calls == ["Prompt: "]


def test_checkin_save_prompt_eof_saves_nothing(monkeypatch, capsys, isolated_data_dir):
    _stdin(monkeypatch, PHQ9_MILD)  # input ends before the y/n answer
    assert cli.main(["checkin", "--save"]) == 0
    assert "Nothing was saved." in capsys.readouterr().out
    assert not isolated_data_dir.exists()


def test_history_help_does_not_load_sklearn():
    import subprocess

    code = (
        "import sys\nfrom lisa_companion.cli import main\n"
        "try:\n    main(['history', '--help'])\nexcept SystemExit:\n    pass\n"
        "assert 'sklearn' not in sys.modules\n"
    )
    subprocess.run([sys.executable, "-c", code], check=True, capture_output=True)


# --- review fixes ---------------------------------------------------------------------


class Interrupt:
    """A getpass that gives some answers, then raises (EOFError or KeyboardInterrupt)."""

    def __init__(self, exc, *answers):
        self.exc, self.answers = exc, list(answers)

    def __call__(self, prompt):
        if self.answers:
            return self.answers.pop(0)
        raise self.exc


@pytest.mark.parametrize("exc", [EOFError, KeyboardInterrupt])
def test_interrupted_passphrase_prompts_exit_cleanly(monkeypatch, capsys, fast_kdf, exc):
    out = []
    # first save: new passphrase prompt interrupted
    assert history.save_result(_res(), Interrupt(exc), out.append) is False
    assert "Nothing was saved." in out and not Vault.exists()
    # second prompt ("Type it again") interrupted
    out.clear()
    assert history.save_result(_res(), Interrupt(exc, PASS), out.append) is False
    assert "Nothing was saved." in out and not Vault.exists()
    Vault.create(PASS)
    # unlock interrupted: save, show, export, passphrase
    out.clear()
    assert history.save_result(_res(), Interrupt(exc), out.append) is False
    assert "Nothing was saved." in out
    assert history.cmd_show(None, None, Interrupt(exc), out.append) == 1
    assert history.cmd_export(Path("x.json"), Interrupt(exc), out.append) == 1
    assert history.cmd_passphrase(Interrupt(exc), out.append) == 1
    out.clear()
    assert history.cmd_passphrase(Interrupt(exc, PASS), out.append) == 1
    assert "Not changed." in out
    assert history.cmd_passphrase(Interrupt(exc, PASS, "new passphrase 1"), out.append) == 1
    assert len(Vault.open(PASS).records()) == 0
    capsys.readouterr()


def _res():
    from lisa_companion.screening.measures import PHQ9

    return PHQ9.score([1] * 9, 1)


def test_no_terminal_refuses_to_ask_for_a_passphrase(monkeypatch, capsys, fast_kdf):
    monkeypatch.setattr(history, "_stdin_is_tty", lambda: False)
    monkeypatch.setattr(
        history._getpass, "getpass", lambda prompt: pytest.fail("must not read a passphrase")
    )
    _stdin(monkeypatch, [*PHQ9_MILD, "y"])
    assert cli.main(["checkin", "--save"]) == 0
    cap = capsys.readouterr()
    assert "only be typed in an interactive terminal" in cap.err
    assert "Nothing was saved." in cap.out and not Vault.exists()
    Vault.create(PASS)
    assert cli.main(["history", "show"]) == 1
    assert "only be typed in an interactive terminal" in capsys.readouterr().err


def test_vault_errors_are_reported_not_raised(monkeypatch, capsys, fast_kdf, tmp_path):
    def boom(cls, directory=None):
        raise vault.VaultError("cannot check for the history file: Permission denied")

    monkeypatch.setattr(Vault, "exists", classmethod(boom))
    _fake_getpass(monkeypatch)
    out = []
    assert history.save_result(_res(), None, out.append) is False
    assert "Nothing was saved." in out
    assert history.cmd_show(None, None, None, out.append) == 1
    assert history.cmd_export(tmp_path / "e.json", None, out.append) == 1
    assert history.cmd_passphrase(None, out.append) == 1
    assert history.cmd_delete(True, write=out.append) == 1
    assert "Permission denied" in capsys.readouterr().err


def test_delete_says_deleted_only_when_gone(monkeypatch, capsys, fast_kdf):
    _seed(monkeypatch, ("phq9", PHQ9_MILD))
    capsys.readouterr()
    monkeypatch.setattr(vault.Path, "unlink", lambda self, missing_ok=False: None)
    assert cli.main(["history", "delete", "--yes"]) == 1
    assert "Deleted." not in capsys.readouterr().out


def test_passphrase_change_message_is_honest(monkeypatch, capsys, fast_kdf):
    _seed(monkeypatch, ("phq9", PHQ9_MILD))
    capsys.readouterr()
    _fake_getpass(monkeypatch, PASS, "another long passphrase", "another long passphrase")
    assert cli.main(["history", "passphrase"]) == 0
    out = capsys.readouterr().out
    assert "Older copies and backups of the file still open with the old passphrase" in out


# the check-in flow does not offer to save after a quit


def test_quit_during_phq9_after_phq2_does_not_offer_save(monkeypatch, capsys, isolated_data_dir):
    _stdin(monkeypatch, ["3", "3", "y", "1", "q"])
    assert cli.main(["checkin", "--measure", "phq2", "--save"]) == 0
    out = capsys.readouterr().out
    assert "Nothing was saved." in out and "Save this result" not in out
    assert not isolated_data_dir.exists()


def test_eof_at_phq9_offer_does_not_offer_save(monkeypatch, capsys):
    _stdin(monkeypatch, ["3", "3"])
    assert cli.main(["checkin", "--measure", "phq2", "--save"]) == 0
    assert "Save this result" not in capsys.readouterr().out


def test_declining_the_phq9_still_offers_to_save_the_phq2(monkeypatch, capsys):
    _stdin(monkeypatch, ["3", "3", "n", "n"])
    assert cli.main(["checkin", "--measure", "phq2", "--save"]) == 0
    assert "Save this result" in capsys.readouterr().out


def test_who5_saves_and_shows_with_trend(monkeypatch, capsys, fast_kdf, isolated_data_dir):
    _stdin(monkeypatch, ["3"] * 5 + ["y"])
    _fake_getpass(monkeypatch, PASS, PASS)
    assert cli.main(["checkin", "--measure", "who5", "--save"]) == 0
    for answers in (["4"] * 5 + ["y"], ["2"] * 5 + ["n", "y"]):  # the low one is offered the PHQ-9
        _stdin(monkeypatch, answers)
        _fake_getpass(monkeypatch, PASS)
        assert cli.main(["checkin", "--measure", "who5", "--save"]) == 0
    capsys.readouterr()
    _fake_getpass(monkeypatch, PASS)
    assert cli.main(["history", "show", "--measure", "who5"]) == 0
    out = capsys.readouterr().out
    assert "WHO-5  15/25 (60%)  Above the low-wellbeing cut-off" in out
    assert "WHO-5 (higher is better): 15 (60%) → 20 (80%) → 10 (40%)" in out


def _saved_measures():
    return [r["measure"] for r in Vault.open(PASS).records()]


def test_who5_then_phq9_follow_up_saves_both_with_one_prompt(
    monkeypatch, capsys, fast_kdf, isolated_data_dir
):
    _stdin(monkeypatch, ["1"] * 5 + ["y"] + ["0"] * 9 + ["y"])
    _fake_getpass(monkeypatch, PASS, PASS)
    assert cli.main(["checkin", "--measure", "who5", "--save"]) == 0
    out = capsys.readouterr().out
    assert out.count("Save these 2 results") == 1 and "Save this result" not in out
    assert _saved_measures() == ["who5", "phq9"]


def test_quitting_the_phq9_follow_up_still_lets_the_who5_be_saved(
    monkeypatch, capsys, fast_kdf, isolated_data_dir
):
    _stdin(monkeypatch, ["1"] * 5 + ["y", "1", "q", "y"])
    _fake_getpass(monkeypatch, PASS, PASS)
    assert cli.main(["checkin", "--measure", "who5", "--save"]) == 0
    out = capsys.readouterr().out
    assert "PHQ-9 was not completed" in out and "Save this result" in out
    assert _saved_measures() == ["who5"]


def test_phq2_then_phq9_still_saves_only_the_phq9(monkeypatch, capsys, fast_kdf, isolated_data_dir):
    _stdin(monkeypatch, ["3", "3", "y"] + ["1"] * 8 + ["0", "1", "y"])
    _fake_getpass(monkeypatch, PASS, PASS)
    assert cli.main(["checkin", "--measure", "phq2", "--save"]) == 0
    assert _saved_measures() == ["phq9"]


def test_history_show_uses_lisa_country(monkeypatch, capsys, fast_kdf):
    _seed(monkeypatch, ("phq9", PHQ9_FLAG))
    capsys.readouterr()
    _fake_getpass(monkeypatch, PASS)
    monkeypatch.setenv("LISA_COUNTRY", "GB")
    cli.main(["history", "show"])
    assert "116 123" in capsys.readouterr().out
