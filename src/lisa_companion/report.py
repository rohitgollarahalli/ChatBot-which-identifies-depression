"""``lisa report``: a one-page summary of saved check-in results to take to a professional.

Reads the encrypted history with the same passphrase flow as ``lisa history`` and renders
Markdown or a self-contained HTML page (no scripts, fonts, images or links; every
user-derived string is escaped). Without ``--out`` it only prints to the screen. A file that
is written is plain text, not encrypted, and the command says so. The scores are screening
results, never a diagnosis. No network is used.
"""

from __future__ import annotations

import html
import os
import re
import secrets
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

from lisa_companion import history, vault
from lisa_companion.helplines import helpline_lines
from lisa_companion.history import (
    ReadPass,
    Write,
    _err,
    _interrupted,
    _unlock,
)
from lisa_companion.screening.guidance import NOT_A_DIAGNOSIS
from lisa_companion.screening.measures import MEASURES
from lisa_companion.screening.model import Questionnaire
from lisa_companion.vault import Vault, VaultError

NOT_ENCRYPTED_WARNING = (
    "WARNING: the report file is NOT encrypted. Anyone who can open it can read your "
    "results. Keep it somewhere private, share it only with people you trust, and delete "
    "it when you no longer need it."
)
PURPOSE = (
    "This page lists check-in results saved by Lisa, so you can show them to a doctor, "
    "nurse or counsellor. " + NOT_A_DIAGNOSIS + " Only a health professional can say what "
    "your scores mean for you."
)
FORMATS = ("md", "html")


@dataclass(frozen=True)
class Row:
    day: str
    total: int
    max_total: int | None
    band: str
    difficulty: str | None
    percent: int | None = None  # the 0-100 form of ``total``, for the WHO-5


@dataclass(frozen=True)
class Flag:
    day: str
    answer: str | None = None  # the option the person chose, when it can be looked up
    before: bool = False  # older than --since, so not among the rows shown


@dataclass
class Section:
    measure_id: str
    name: str
    rows: list[Row] = field(default_factory=list)
    difficulty: bool = True  # whether the measure has a difficulty question (a column)
    note: str | None = None  # which way is better, when a reader could assume the wrong one

    @property
    def trend(self) -> str | None:
        if len(self.rows) < 2:
            return None
        return " → ".join(_score_short(r) for r in self.rows)


def _score_short(row: Row) -> str:
    return f"{row.total} ({row.percent}%)" if row.percent is not None else str(row.total)


def _score(row: Row) -> str:
    score = f"{row.total} / {row.max_total}" if row.max_total else str(row.total)
    return f"{score} ({row.percent}%)" if row.percent is not None else score


WHO5_NOTE = (
    "WHO-5: higher = better wellbeing (0 is the lowest, 100 the highest). This is the opposite "
    "of the PHQ-9 and GAD-7, where a higher score means more symptoms."
)


@dataclass
class Report:
    sections: list[Section]
    flags: list[Flag]
    since: date | None
    first_day: str | None
    last_day: str | None
    country: str | None
    generated: date
    empty: bool
    hidden: int = 0  # results older than --since, left out of the tables


def parse_since(raw: str) -> date:
    """``YYYY-MM-DD`` only; raises ``ValueError``."""
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", raw):
        raise ValueError("expected a date as YYYY-MM-DD")
    return date.fromisoformat(raw)


def _day(timestamp: str) -> date | None:
    try:
        return datetime.fromisoformat(timestamp).date()
    except ValueError:
        return None


def _today() -> date:
    return datetime.now(timezone.utc).date()


def _answer_label(q: Any, r: dict[str, Any]) -> str | None:
    item = q.self_harm_item
    if item is None or item >= len(r["answers"]):
        return None
    value = r["answers"][item]
    return q.options[value] if 0 <= value < len(q.options) else None


def _flagged(q: Any, r: dict[str, Any]) -> bool:
    """The stored flag, or the item 9 answer itself, whichever says yes."""
    item = q.self_harm_item
    answered = item is not None and item < len(r["answers"]) and r["answers"][item] > 0
    return bool(r["self_harm"]) or answered


def build(
    records: list[dict[str, Any]],
    since: date | None = None,
    country: str | None = None,
    today: date | None = None,
) -> Report:
    chosen: list[tuple[str, dict[str, Any]]] = []
    flags: list[Flag] = []
    hidden = 0
    for r in records:
        q = MEASURES.get(r["measure"])
        moment = _day(r["timestamp"])
        label = moment.isoformat() if moment else r["timestamp"]
        outside = since is not None and (moment is None or moment < since)
        if q is not None and _flagged(q, r):
            # Flags look at every result: a date filter must not hide them.
            flags.append(Flag(label, _answer_label(q, r), before=outside))
        if outside:
            hidden += 1
        else:
            chosen.append((label, r))
    sections: list[Section] = []
    for measure_id, q in MEASURES.items():
        section = Section(
            measure_id,
            q.name,
            difficulty=bool(q.difficulty_options),
            note=WHO5_NOTE if q.higher_is_better else None,
        )
        for day, r in chosen:
            if r["measure"] != measure_id:
                continue
            level = r["difficulty"]
            diff = (
                q.difficulty_options[level]
                if level is not None and 0 <= level < len(q.difficulty_options)
                else None
            )
            section.rows.append(
                Row(day, r["total"], q.max_total, r["band"], diff, q.percent(r["total"]))
            )
        if section.rows:
            sections.append(section)
    days = sorted(
        d for r in records if (d := _day(r["timestamp"])) and (since is None or d >= since)
    )
    return Report(
        sections=sections,
        flags=flags,
        since=since,
        first_day=days[0].isoformat() if days else None,
        last_day=days[-1].isoformat() if days else None,
        country=country,
        generated=today or _today(),
        empty=not sections,
        hidden=hidden,
    )


def _flag_item() -> str:
    q = MEASURES["phq9"]
    assert q.self_harm_item is not None
    return q.items[q.self_harm_item]


def _flag_lines(report: Report) -> list[str]:
    def one(f: Flag) -> str:
        text = f.day + (" (before this period)" if f.before else "")
        return text + (f" (answer: {f.answer})" if f.answer else "")

    days = ", ".join(one(f) for f in report.flags)
    return [
        f'PHQ-9 item 9 ("{_flag_item()}") was answered above 0 on: {days}.',
        "This does not mean a diagnosis. It does mean this is worth telling a health "
        "professional about, soon.",
    ]


def _hidden_line(report: Report) -> str | None:
    n = report.hidden
    if not n:
        return None
    return f"{n} earlier result{'s' if n != 1 else ''} not shown (before {report.since})."


def _period(report: Report) -> str:
    if report.since is not None:
        return f"saved results since {report.since.isoformat()}"
    return "all saved results"


def _help_lines(report: Report) -> list[str]:
    return [line.removeprefix("  - ") for line in helpline_lines(report.country)]


def _band_rows() -> list[tuple[str, list[tuple[str, str]]]]:
    def span(q: Questionnaire, low: int, high: int) -> str:
        if q.percent_multiplier is None:
            return f"{low}-{high}"
        return f"{low}-{high} ({q.percent(low)}-{q.percent(high)}%)"

    return [
        (q.name, [(span(q, b.low, b.high), b.label) for b in q.bands]) for q in MEASURES.values()
    ]


# --- Markdown ---------------------------------------------------------------------------

_MD_SPECIAL = re.compile(r"([\\`*_{}\[\]<>()#+!|&~])")


def _md(text: str) -> str:
    return _MD_SPECIAL.sub(r"\\\1", text).replace("\n", " ")


def render_markdown(report: Report) -> str:
    out = ["# Lisa check-in summary", ""]
    out.append(f"Made on {report.generated.isoformat()} (UTC). Covers {_period(report)}.")
    out += ["", f"> {PURPOSE}", ""]
    if report.flags:
        out += ["## Please read first", ""]
        out += [f"- {_md(line)}" for line in _flag_lines(report)]
        out.append("")
    if report.empty:
        out += ["No saved results" + (" in this period." if report.since else "."), ""]
    if (line := _hidden_line(report)) is not None:
        out += [_md(line), ""]
    for s in report.sections:
        out += [f"## {_md(s.name)} results", ""]
        if s.note:
            out += [f"**{_md(s.note)}**", ""]
        if s.trend:
            out += [f"Scores, oldest to newest: {s.trend}", ""]
        if s.difficulty:
            out += [
                "| Date | Score | Band | Difficulty these problems cause |",
                "|---|---|---|---|",
            ]
        else:
            out += ["| Date | Score | Band |", "|---|---|---|"]
        for r in s.rows:
            row = f"| {_md(r.day)} | {_score(r)} | {_md(r.band)} |"
            out.append(row + (f" {_md(r.difficulty or '-')} |" if s.difficulty else ""))
        out.append("")
    out += ["## Severity bands used", ""]
    for name, bands in _band_rows():
        out.append(f"- {name}: " + "; ".join(f"{rng} {_md(label)}" for rng, label in bands))
    out += ["", "## If you need help", ""]
    out += [f"- {_md(line)}" for line in _help_lines(report)]
    out += [
        "",
        "## About this page",
        "",
        "The PHQ-9, GAD-7, PHQ-2 and WHO-5 are screening questionnaires about the last two weeks. "
        "A PHQ-9, GAD-7 or PHQ-2 score shows how many symptoms were reported; a WHO-5 score "
        "shows how good wellbeing felt. A score cannot say why, or what to do. "
        "Lisa is a program, not a clinician.",
        "",
    ]
    return "\n".join(out)


# --- HTML -------------------------------------------------------------------------------

_CSS = (
    "body{font:15px/1.5 system-ui,sans-serif;max-width:46rem;margin:2rem auto;padding:0 1rem;"
    "color:#111}h1{font-size:1.6rem}h2{font-size:1.2rem;margin-top:1.6rem}"
    "table{border-collapse:collapse;width:100%}th,td{border:1px solid #888;padding:.3rem .5rem;"
    "text-align:left}.note{border-left:4px solid #555;padding:.2rem .8rem;background:#f2f2f2}"
    ".flag{border:2px solid #000;padding:.2rem .8rem}"
    "@media print{body{margin:0;max-width:none}h2{break-after:avoid}"
    "table,.flag{break-inside:avoid}}"
)


def _h(text: str) -> str:
    return html.escape(text, quote=True)


def render_html(report: Report) -> str:
    out = [
        "<!DOCTYPE html>",
        '<html lang="en">',
        '<head><meta charset="utf-8"><title>Lisa check-in summary</title>',
        '<meta name="viewport" content="width=device-width, initial-scale=1">',
        f"<style>{_CSS}</style></head>",
        "<body>",
        "<h1>Lisa check-in summary</h1>",
        f"<p>Made on {_h(report.generated.isoformat())} (UTC). Covers {_h(_period(report))}.</p>",
        f'<p class="note">{_h(PURPOSE)}</p>',
    ]
    if report.flags:
        out.append('<div class="flag"><h2>Please read first</h2>')
        out += [f"<p>{_h(line)}</p>" for line in _flag_lines(report)]
        out.append("</div>")
    if report.empty:
        out.append("<p>No saved results" + (" in this period." if report.since else ".") + "</p>")
    if (line := _hidden_line(report)) is not None:
        out.append(f"<p>{_h(line)}</p>")
    for s in report.sections:
        out.append(f"<h2>{_h(s.name)} results</h2>")
        if s.note:
            out.append(f"<p><strong>{_h(s.note)}</strong></p>")
        if s.trend:
            out.append(f"<p>Scores, oldest to newest: {_h(s.trend)}</p>")
        head = "<th>Date</th><th>Score</th><th>Band</th>"
        if s.difficulty:
            head += "<th>Difficulty these problems cause</th>"
        out.append(f"<table><thead><tr>{head}</tr></thead><tbody>")
        for r in s.rows:
            cells = f"<td>{_h(r.day)}</td><td>{_h(_score(r))}</td><td>{_h(r.band)}</td>"
            if s.difficulty:
                cells += f"<td>{_h(r.difficulty or '-')}</td>"
            out.append(f"<tr>{cells}</tr>")
        out.append("</tbody></table>")
    out.append("<h2>Severity bands used</h2><ul>")
    for name, bands in _band_rows():
        items = "; ".join(f"{rng} {label}" for rng, label in bands)
        out.append(f"<li>{_h(name)}: {_h(items)}</li>")
    out.append("</ul><h2>If you need help</h2><ul>")
    out += [f"<li>{_h(line)}</li>" for line in _help_lines(report)]
    out.append("</ul><h2>About this page</h2>")
    out.append(
        "<p>The PHQ-9, GAD-7 and PHQ-2 are screening questionnaires about the last two weeks. "
        "A PHQ-9, GAD-7 or PHQ-2 score shows how many symptoms were reported; a WHO-5 score "
        "shows how good wellbeing felt. A score cannot say why, or what to do. "
        "Lisa is a program, not a clinician.</p></body></html>"
    )
    return "\n".join(out) + "\n"


# --- command ----------------------------------------------------------------------------


def _write_file(out: Path, data: bytes, force: bool) -> None:
    """Write ``out`` with mode 0600. Never overwrites unless ``force``; then replaces the
    name atomically (a symlink is replaced, never written through)."""
    if not force:
        try:
            vault._write_new_file(out, data)
        except FileExistsError:
            raise VaultError(
                f"{out} already exists; choose a new file name or use --force"
            ) from None
        except OSError as exc:
            raise VaultError(f"cannot write {out}: {vault._why(exc)}") from None
        return
    tmp = out.with_name(f".{out.name}.{secrets.token_hex(8)}.tmp")
    try:
        vault._write_new_file(tmp, data)
        os.replace(tmp, out)
    except BaseException as exc:
        tmp.unlink(missing_ok=True)  # never leave a plaintext copy behind, even on Ctrl-C
        if isinstance(exc, OSError):
            raise VaultError(f"cannot write {out}: {vault._why(exc)}") from None
        raise


def _inside(path: Path, folder: Path) -> bool:
    """Whether ``path`` (after following links) is the history folder or in it."""
    target = Path(os.path.realpath(path))
    root = Path(os.path.realpath(folder))
    return target == root or root in target.parents


def cmd_report(
    since: date | None,
    out: Path | None,
    fmt: str | None,
    force: bool,
    country: str | None,
    getpass: ReadPass | None = None,
    write: Write = print,
    directory: Path | None = None,
) -> int:
    getpass = getpass or history._default_getpass
    if fmt is None:
        fmt = "html" if out is not None and out.suffix.lower() in (".html", ".htm") else "md"
    if out is not None and str(out) == "-":
        _err("--out needs a file name, not standard output; leave --out off to print on screen")
        return 1
    if out is not None and not force and os.path.lexists(out):
        _err(f"{out} already exists; choose a new file name or use --force")
        return 1
    try:
        if out is not None and _inside(out, directory or vault.default_data_dir()):
            _err(f"{out} is in your history folder; choose a file somewhere else")
            return 1
        if not Vault.exists(directory):
            write("No saved history yet. Use `lisa checkin --save` to start one.")
            if out is not None:
                write("No file was written.")
            return 0
        opened = _unlock(getpass, write, directory)
        if opened is None:
            return 1
        built = build(opened.records(), since, country)
        text = render_html(built) if fmt == "html" else render_markdown(built)
        if out is None:
            write(text)
            write("")
            write("Shown on screen only; nothing was written. Use --out FILE to save a copy.")
            return 0
        _write_file(out, text.encode("utf-8"), force)
    except VaultError as exc:
        _err(str(exc))
        return 1
    except (EOFError, KeyboardInterrupt):
        _interrupted(write)
        return 1
    write(f"Report written to {out}.")
    write(NOT_ENCRYPTED_WARNING)
    return 0
