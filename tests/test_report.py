import os
import socket
import stat
import sys
from datetime import date, datetime, timezone

import pytest

from lisa_companion import cli, history, report
from lisa_companion.screening.measures import GAD7, MEASURES, PHQ2, PHQ9, WHO5
from lisa_companion.vault import Vault

PASS = "correct horse battery"


class Passwords:
    def __init__(self, *answers):
        self.answers = list(answers)

    def __call__(self, prompt):
        return self.answers.pop(0)


def _pass(monkeypatch, *answers):
    monkeypatch.setattr(history, "_default_getpass", Passwords(*answers))


def _at(day, hour=9):
    return datetime(2026, 11, day, hour, 0, tzinfo=timezone.utc)


def _seed(q, answers, when, difficulty=None):
    """Add one result at a chosen time; creates the history on first use."""
    opened = Vault.open(PASS) if Vault.exists() else Vault.create(PASS)
    opened.add(q.score(answers, difficulty), now=when)


@pytest.fixture
def seeded(fast_kdf, isolated_data_dir):
    _seed(PHQ9, [2] * 8 + [0], _at(1), difficulty=2)  # 16
    _seed(PHQ9, [1] * 8 + [0], _at(15))  # 8
    _seed(GAD7, [1] * 7, _at(10))  # 7
    _seed(PHQ2, [1, 1], _at(12))  # 2


def test_empty_history_says_so_and_writes_nothing(capsys, tmp_path):
    out = tmp_path / "r.md"
    assert cli.main(["report", "--out", str(out)]) == 0
    assert "No saved history yet" in capsys.readouterr().out
    assert not out.exists()


def test_history_with_no_results_in_range(seeded, monkeypatch, capsys, tmp_path):
    _pass(monkeypatch, PASS)
    out = tmp_path / "r.md"
    assert cli.main(["report", "--since", "2027-01-01", "--out", str(out)]) == 0
    text = out.read_text()
    assert "No saved results" in text
    assert "not a diagnosis" in text


def test_one_result(fast_kdf, isolated_data_dir, monkeypatch, capsys):
    _seed(GAD7, [1] * 7, _at(10))
    _pass(monkeypatch, PASS)
    assert cli.main(["report"]) == 0
    out = capsys.readouterr().out
    assert "GAD-7" in out and "7 / 21" in out and "Mild" in out and "2026-11-10" in out
    assert "PHQ-9" not in out.split("Severity bands")[0]
    assert "→" not in out.split("Severity bands")[0]  # one result is not a trend
    assert "item 9" not in out.lower().split("severity bands")[0]


def test_many_results_across_measures(seeded, monkeypatch, capsys):
    _pass(monkeypatch, PASS)
    assert cli.main(["report"]) == 0
    out = capsys.readouterr().out
    for name in ("PHQ-9", "GAD-7", "PHQ-2"):
        assert name in out
    assert "16 / 27" in out and "8 / 27" in out
    assert "16 → 8" in out
    assert out.index("2026-11-01") < out.index("2026-11-15")  # oldest first
    assert "Moderately severe" in out  # band of 16


def test_severity_bands_come_from_the_screening_code(seeded, monkeypatch, capsys):
    _pass(monkeypatch, PASS)
    cli.main(["report"])
    out = capsys.readouterr().out
    for band in PHQ9.bands:
        assert f"{band.low}-{band.high}" in out and band.label in out
    for q in MEASURES.values():
        assert q.name in out


@pytest.mark.parametrize("answer", [1, 2, 3])
def test_item_9_flag(answer, fast_kdf, isolated_data_dir, monkeypatch, capsys):
    _seed(PHQ9, [0] * 8 + [answer], _at(3))
    _pass(monkeypatch, PASS)
    assert cli.main(["report", "--country", "gb"]) == 0
    out = capsys.readouterr().out
    assert "item 9" in out.lower() and "2026-11-03" in out
    assert "Thoughts that you would be better off dead" in out
    assert "116 123" in out
    assert PHQ9.options[answer] in out
    assert out.index("item 9") < out.index("PHQ-9 results")  # flag comes first


def _rec(**over):
    base = {
        "measure": "phq9",
        "timestamp": "2026-11-01T09:00:00+00:00",
        "answers": [0] * 9,
        "total": 0,
        "band": "Minimal",
        "self_harm": False,
        "difficulty": None,
    }
    return {**base, **over}


def test_flag_is_derived_from_the_answer_even_if_the_stored_flag_is_false():
    rec = _rec(answers=[0] * 8 + [1], total=1, self_harm=False)
    assert report.build([rec]).flags


def test_since_does_not_hide_an_earlier_item_9_flag(
    fast_kdf, isolated_data_dir, monkeypatch, capsys
):
    _seed(PHQ9, [0] * 8 + [2], _at(1))  # 2026-11-01, flagged
    _seed(PHQ9, [1] * 8 + [0], _at(15))
    _pass(monkeypatch, PASS)
    assert cli.main(["report", "--since", "2026-11-02"]) == 0
    out = capsys.readouterr().out
    assert "item 9" in out and "2026-11-01" in out and "before this period" in out
    assert out.index("item 9") < out.index("PHQ-9 results")
    assert "1 earlier result not shown" in out
    assert "8 / 27" in out


def test_earlier_results_count_is_plural_and_absent_without_since(seeded, monkeypatch, capsys):
    _pass(monkeypatch, PASS)
    cli.main(["report", "--since", "2026-11-14"])
    assert "3 earlier results not shown" in capsys.readouterr().out
    _pass(monkeypatch, PASS)
    cli.main(["report"])
    assert "earlier result" not in capsys.readouterr().out


def test_generated_date_is_utc_not_local(monkeypatch):
    from datetime import timedelta

    class Fake(datetime):
        @classmethod
        def now(cls, tz=None):
            # 23:30 on 5 Dec at UTC-5 is already 6 Dec in UTC
            return datetime(2026, 12, 5, 23, 30, tzinfo=timezone(timedelta(hours=-5))).astimezone(
                tz
            )

    monkeypatch.setattr(report, "datetime", Fake)
    assert report.build([]).generated.isoformat() == "2026-12-06"


def test_unparsable_timestamps_are_dropped_by_since_and_escaped():
    rec = _rec(timestamp="not|a date")
    assert report.build([rec], since=date(2026, 1, 1)).empty
    shown = report.build([rec])
    assert shown.first_day is None
    assert "not\\|a date" in report.render_markdown(shown)


def test_unknown_measure_only_shows_no_results_line():
    page = report.render_markdown(report.build([_rec(measure="zzz")]))
    assert "No saved results" in page
    assert "<html" not in page


def test_quotes_and_newlines_are_escaped_in_html():
    page = report.render_html(report.build([_rec(band='a"b\n<b onload="x">c')]))
    assert "<b onload" not in page and "&quot;" in page and "&lt;b onload" in page


def test_no_flag_when_item_9_is_zero(seeded, monkeypatch, capsys):
    _pass(monkeypatch, PASS)
    cli.main(["report"])
    assert "item 9" not in capsys.readouterr().out.lower()


def test_since_filters_by_date_inclusive(seeded, monkeypatch, capsys):
    _pass(monkeypatch, PASS)
    assert cli.main(["report", "--since", "2026-11-10"]) == 0
    out = capsys.readouterr().out
    assert "2026-11-01" not in out and "16 / 27" not in out
    assert "2026-11-10" in out and "2026-11-15" in out
    assert "since 2026-11-10" in out


@pytest.mark.parametrize("bad", ["yesterday", "2026-13-01", "11/01/2026", ""])
def test_bad_since_is_a_usage_error(bad, capsys):
    with pytest.raises(SystemExit) as exc:
        cli.main(["report", "--since", bad])
    assert exc.value.code == 2
    assert "YYYY-MM-DD" in capsys.readouterr().err


def test_writes_markdown_and_warns_not_encrypted(seeded, monkeypatch, capsys, tmp_path):
    _pass(monkeypatch, PASS)
    out = tmp_path / "report.md"
    assert cli.main(["report", "--out", str(out)]) == 0
    shown = capsys.readouterr().out
    assert "NOT encrypted" in shown and str(out) in shown
    text = out.read_text()
    assert text.startswith("# ")
    assert "not a diagnosis" in text
    assert "findahelpline.com" in text
    assert "| 2026-11-01 |" in text
    assert "<html" not in text
    assert stat.S_IMODE(out.stat().st_mode) == 0o600


def test_html_by_extension_is_self_contained(seeded, monkeypatch, capsys, tmp_path):
    _pass(monkeypatch, PASS)
    out = tmp_path / "report.html"
    assert cli.main(["report", "--out", str(out)]) == 0
    text = out.read_text()
    assert text.lower().startswith("<!doctype html>")
    assert "<style>" in text and "@media print" in text
    for forbidden in ("<script", "<link", "<img", "<iframe", "@import", "url(", "src="):
        assert forbidden not in text.lower()
    assert "href" not in text.lower()  # plain text only; nothing to click or fetch
    assert "not a diagnosis" in text


def test_format_option_overrides_extension(seeded, monkeypatch, capsys, tmp_path):
    _pass(monkeypatch, PASS)
    out = tmp_path / "report.txt"
    assert cli.main(["report", "--out", str(out), "--format", "html"]) == 0
    assert out.read_text().lower().startswith("<!doctype html>")


def test_user_derived_text_is_escaped():
    record = {
        "measure": "phq9",
        "timestamp": "2026-11-01T09:00:00+00:00",
        "answers": [0] * 9,
        "total": 0,
        "band": '<script>alert("x")</script>|**',
        "self_harm": False,
        "difficulty": None,
    }
    page = report.render_html(report.build([record]))
    assert "<script>" not in page and "&lt;script&gt;" in page
    md = report.render_markdown(report.build([record]))
    assert "<script>" not in md and "\\|" in md


def test_refuses_to_overwrite_without_force(seeded, monkeypatch, capsys, tmp_path):
    out = tmp_path / "r.md"
    out.write_text("precious")
    _pass(monkeypatch, PASS)
    assert cli.main(["report", "--out", str(out)]) == 1
    assert "already exists" in capsys.readouterr().err
    assert out.read_text() == "precious"


def test_refuses_before_asking_for_a_passphrase(seeded, monkeypatch, capsys, tmp_path):
    out = tmp_path / "r.md"
    out.write_text("precious")

    def boom(prompt):
        raise AssertionError("asked for a passphrase")

    monkeypatch.setattr(history, "_default_getpass", boom)
    assert cli.main(["report", "--out", str(out)]) == 1


def test_force_overwrites(seeded, monkeypatch, capsys, tmp_path):
    out = tmp_path / "r.md"
    out.write_text("old")
    _pass(monkeypatch, PASS)
    assert cli.main(["report", "--out", str(out), "--force"]) == 0
    assert out.read_text().startswith("# ")


@pytest.mark.skipif(sys.platform == "win32", reason="symlinks")
def test_force_replaces_a_symlink_instead_of_writing_through_it(
    seeded, monkeypatch, capsys, tmp_path
):
    target = tmp_path / "target.txt"
    target.write_text("keep")
    link = tmp_path / "r.md"
    os.symlink(target, link)
    _pass(monkeypatch, PASS)
    assert cli.main(["report", "--out", str(link), "--force"]) == 0
    assert target.read_text() == "keep"
    assert not link.is_symlink()


def test_missing_folder_and_directory_targets_are_errors(seeded, monkeypatch, capsys, tmp_path):
    _pass(monkeypatch, PASS)
    assert cli.main(["report", "--out", str(tmp_path / "nope" / "r.md")]) == 1
    assert "cannot write" in capsys.readouterr().err
    _pass(monkeypatch, PASS)
    assert cli.main(["report", "--out", str(tmp_path), "--force"]) == 1
    assert "cannot write" in capsys.readouterr().err


def test_wrong_passphrase_writes_nothing(seeded, monkeypatch, capsys, tmp_path):
    _pass(monkeypatch, "nope nope 1", "nope nope 2", "nope nope 3")
    out = tmp_path / "r.md"
    assert cli.main(["report", "--out", str(out)]) == 1
    assert not out.exists()


def test_no_terminal_refuses(seeded, monkeypatch, capsys, tmp_path):
    monkeypatch.setattr(history, "_stdin_is_tty", lambda: False)
    out = tmp_path / "r.md"
    assert cli.main(["report", "--out", str(out)]) == 1
    assert not out.exists()


def test_no_network(seeded, monkeypatch, capsys, tmp_path):
    def deny(*a, **k):
        raise AssertionError("network used")

    monkeypatch.setattr(socket.socket, "connect", deny)
    monkeypatch.setattr(socket, "create_connection", deny)
    monkeypatch.setattr(socket, "getaddrinfo", deny)
    _pass(monkeypatch, PASS)
    assert cli.main(["report", "--out", str(tmp_path / "r.html")]) == 0


def test_report_help_does_not_load_sklearn():
    import subprocess

    code = (
        "import sys; from lisa_companion import cli\n"
        "try: cli.main(['report','--help'])\nexcept SystemExit: pass\n"
        "assert 'sklearn' not in sys.modules"
    )
    assert subprocess.run([sys.executable, "-c", code], capture_output=True).returncode == 0


def test_out_may_not_be_the_vault_file_or_inside_the_data_dir(
    seeded, isolated_data_dir, monkeypatch, capsys
):
    vault_file = next(p for p in isolated_data_dir.iterdir() if p.is_file())
    before = vault_file.read_bytes()
    for target in (vault_file, isolated_data_dir / "mine.md"):
        _pass(monkeypatch, PASS)
        assert cli.main(["report", "--out", str(target), "--force"]) == 1
        assert "history folder" in capsys.readouterr().err
    assert vault_file.read_bytes() == before
    assert not (isolated_data_dir / "mine.md").exists()


@pytest.mark.skipif(sys.platform == "win32", reason="symlinks")
def test_out_symlink_to_the_vault_is_refused(
    seeded, isolated_data_dir, monkeypatch, capsys, tmp_path
):
    vault_file = next(p for p in isolated_data_dir.iterdir() if p.is_file())
    link = tmp_path / "r.md"
    os.symlink(vault_file, link)
    _pass(monkeypatch, PASS)
    assert cli.main(["report", "--out", str(link), "--force"]) == 1
    assert "history folder" in capsys.readouterr().err


def test_out_dash_is_refused(seeded, monkeypatch, capsys):
    _pass(monkeypatch, PASS)
    assert cli.main(["report", "--out", "-"]) == 1
    assert "not standard output" in capsys.readouterr().err


def test_no_history_with_out_says_no_file_was_written(capsys, tmp_path):
    assert cli.main(["report", "--out", str(tmp_path / "r.md")]) == 0
    assert "No file was written" in capsys.readouterr().out


def test_no_temp_file_left_behind(seeded, monkeypatch, capsys, tmp_path):
    out = tmp_path / "r.md"
    out.write_text("old")
    _pass(monkeypatch, PASS)
    cli.main(["report", "--out", str(out), "--force"])
    _pass(monkeypatch, PASS)
    cli.main(["report", "--out", str(tmp_path), "--force"])
    assert list(tmp_path.glob("*.tmp")) == [] and list(tmp_path.glob(".*.tmp")) == []


def test_interrupt_while_writing_leaves_no_temp_file(seeded, monkeypatch, tmp_path):
    out = tmp_path / "r.md"
    out.write_text("old")

    def interrupted(src, dst):
        raise KeyboardInterrupt

    monkeypatch.setattr(os, "replace", interrupted)
    _pass(monkeypatch, PASS)
    assert cli.main(["report", "--out", str(out), "--force"]) == 1
    assert out.read_text() == "old"
    assert list(tmp_path.glob(".*.tmp")) == []


def test_who5_shows_percent_note_and_same_bands(fast_kdf, isolated_data_dir, monkeypatch, capsys):
    _seed(WHO5, [3] * 5, _at(1))  # 15 of 25 = 60%
    _seed(WHO5, [2] * 5, _at(8))  # 10 of 25 = 40%, low wellbeing
    _pass(monkeypatch, PASS)
    assert cli.main(["report"]) == 0
    out = capsys.readouterr().out
    body = out.split("Severity bands")[0]
    assert "15 / 25 (60%)" in body and "10 / 25 (40%)" in body
    assert "15 (60%) → 10 (40%)" in body
    assert "Low wellbeing" in body and "Above the low-wellbeing cut-off" in body
    assert "higher = better wellbeing" in body.lower()
    for band in WHO5.bands:
        assert f"{band.low}-{band.high}" in out and band.label in out


def test_who5_note_appears_in_html_and_not_without_who5(
    fast_kdf, isolated_data_dir, monkeypatch, capsys, tmp_path
):
    _seed(WHO5, [3] * 5, _at(1))
    _pass(monkeypatch, PASS)
    target = tmp_path / "r.html"
    assert cli.main(["report", "--out", str(target)]) == 0
    page = target.read_text(encoding="utf-8")
    assert "15 / 25 (60%)" in page and "higher = better wellbeing" in page.lower()


def test_phq9_report_has_no_who5_note(seeded, monkeypatch, capsys):
    _pass(monkeypatch, PASS)
    cli.main(["report"])
    out = capsys.readouterr().out.split("Severity bands")[0]
    assert "higher = better" not in out.lower() and "%" not in out


def test_who5_table_has_no_difficulty_column_but_phq9_does(seeded, monkeypatch, capsys):
    _seed(WHO5, [3] * 5, _at(2))
    _pass(monkeypatch, PASS)
    cli.main(["report"])
    out = capsys.readouterr().out
    who5 = out.split("## WHO-5 results")[1].split("## ")[0]
    assert "Difficulty" not in who5
    assert "Difficulty these problems cause" in out.split("## PHQ-9 results")[1].split("## ")[0]
