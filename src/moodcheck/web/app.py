"""The moodcheck web app (Streamlit). Start it with ``moodcheck web``.

Everything here runs on this computer. The conversation and check-in answers live only in
``st.session_state`` (memory of this browser session); nothing is written to disk unless the
user opens "Save to my encrypted history" and gives a passphrase.

Wording of health text comes from the same modules the command line uses, so the two never
disagree: ``screening.flow.describe_results``, ``screening.guidance``, ``helplines``.
"""

from __future__ import annotations

from typing import Any

import streamlit as st

from moodcheck import vault
from moodcheck.conversation.engine import Reply
from moodcheck.conversation.session import needs_crisis_reply
from moodcheck.helplines import (
    COUNTRIES,
    crisis_message,
    crisis_reminder,
    helpline_lines,
    normalize_country,
)
from moodcheck.history import trend_lines
from moodcheck.safety import DISCLAIMER
from moodcheck.screening.flow import ITEM_CLOSING, describe_results
from moodcheck.screening.guidance import NOT_A_DIAGNOSIS
from moodcheck.screening.measures import MEASURES
from moodcheck.screening.model import Questionnaire, Result
from moodcheck.web.engine import EngineSetupError, build_engine
from moodcheck.web.settings import Settings

PRIVACY_URL = (
    "https://github.com/rohitgollarahalli/ChatBot-which-identifies-depression/"
    "blob/master/docs/privacy.md"
)
PAGES = ("Chat", "Check-in", "History")
OTHER = "OTHER"  # any country without verified helplines: the generic findahelpline.com text
MAX_MESSAGE_CHARS = 2000
DELETE_WORD = "DELETE"
GREETING = (
    "Hi! Please answer in full sentences rather than one or two words.\n"
    "We're happy to help. :)\n\n"
    "Hello. How are you feeling today?"
)
CHECKIN_HINT = "If you would like a short, validated questionnaire, open the Check-in page."


def to_markdown(text: str) -> str:
    """Plain text with ``  - `` bullet lines as Markdown. Blank lines keep each paragraph and
    each bullet list apart, so the line after a list is not swallowed into its last item."""
    out: list[str] = []
    previous_bullet = False
    for line in text.split("\n"):
        if not line.strip():
            continue
        bullet = line.startswith("  - ")
        if out and not (bullet and previous_bullet):
            out.append("")
        out.append(line.strip() if bullet else line)
        previous_bullet = bullet
    return "\n".join(out)


def crisis_box(text: str) -> None:
    """Crisis information with an error style and a plain-text lead, so it never depends on
    colour alone."""
    st.error("**Support is available right now.**\n\n" + to_markdown(text))


def country_label(code: str) -> str:
    if code == OTHER:
        return "Other (not listed)"
    name = COUNTRIES[code].name.removeprefix("the ")
    return code if name == code else f"{name} ({code})"


def _initial_country(settings: Settings) -> str:
    code = normalize_country(settings.country)
    if code is None:
        return "US"
    return code if code in COUNTRIES else OTHER


def sidebar(settings: Settings) -> tuple[str, str]:
    """The always-visible side panel. Returns ``(page, country code)``."""
    options = ["US", *sorted(c for c in COUNTRIES if c != "US"), OTHER]
    box = st.sidebar.container(border=True)  # filled below, but shown first
    country = st.sidebar.selectbox(
        "Your country (for helplines)",
        options,
        index=options.index(_initial_country(settings)),
        format_func=country_label,
        key="country",
    )
    page = st.sidebar.radio("Page", PAGES, key="page")
    st.sidebar.markdown(DISCLAIMER)
    st.sidebar.markdown(
        "**Your data stays on this computer.** This page is served only to this computer, "
        "there is no tracking or analytics, and nothing is saved unless you choose to save "
        f"it, encrypted, with a passphrase. [What is stored where]({PRIVACY_URL})"
    )
    with box:
        st.markdown("**If you're struggling right now**")
        st.markdown(to_markdown("\n".join(helpline_lines(country))))
    return str(page), str(country)


# --- chat ---------------------------------------------------------------------------------


def _reset_chat() -> None:
    for key in ("engine", "engine_note", "engine_error"):
        st.session_state.pop(key, None)
    st.session_state.messages = []
    st.session_state.notices = []
    st.session_state.crisis_seen = False


def _ensure_chat(settings: Settings) -> None:
    state = st.session_state
    if "messages" not in state:
        _reset_chat()
    if "engine" in state:
        return
    try:
        engine, note = build_engine(settings, state.notices.append)
    except EngineSetupError as exc:
        state.engine_error = str(exc)
        engine, note = build_engine(Settings(), state.notices.append)
    state.engine = engine
    state.engine_note = note


def _answer(text: str, country: str) -> None:
    """Add the user's message and the reply. Same screen as ``conversation.session.run``: the
    message is checked first, and the engine is not called at all for crisis language."""
    state = st.session_state
    state.messages.append({"role": "user", "text": text, "crisis": False})
    if needs_crisis_reply(text):
        reply = Reply(crisis_message(country), crisis=True)
    else:
        with st.spinner("Thinking..."):
            reply = state.engine.respond(text)
    shown = reply.text
    if reply.crisis:
        # The full message once, then a short reminder.
        shown = crisis_reminder(country) if state.crisis_seen else crisis_message(country)
        state.crisis_seen = True
    state.messages.append({"role": "assistant", "text": shown, "crisis": reply.crisis})


def chat_page(settings: Settings, country: str) -> None:
    st.header("Chat")
    _ensure_chat(settings)
    state = st.session_state
    st.write(
        "A simple reflective chat. It is not a therapist and cannot give advice. "
        "Nothing you type here is saved: the conversation is kept in this browser session "
        "only, and is gone when you clear it or close the page."
    )
    if state.get("engine_error"):
        st.warning(f"{state.engine_error}. Using the simple built-in engine instead.")
    if state.get("engine_note"):
        st.info(state.engine_note)
    for notice in state.notices:
        st.info(notice)

    prompt = st.chat_input("Type a message", max_chars=MAX_MESSAGE_CHARS)
    if prompt and prompt.strip():
        _answer(prompt.strip(), country)

    with st.chat_message("assistant"):
        st.text(GREETING)
        st.text(CHECKIN_HINT)
    for message in state.messages:
        with st.chat_message(message["role"]):
            if message["crisis"]:
                crisis_box(message["text"])
            else:
                # Plain text on purpose: never render Markdown or HTML from a model.
                st.text(message["text"])
    st.button("Clear conversation", on_click=_reset_chat)


# --- check-in -----------------------------------------------------------------------------


def _start_checkin(measure_id: str) -> None:
    st.session_state.checkin_result = None
    st.session_state.measure = measure_id


def _new_checkin() -> None:
    _start_checkin(st.session_state.get("measure", "phq9"))
    st.session_state.pop("saved", None)


def _choice(
    label: str, options: tuple[str, ...], key: str, *, horizontal: bool = True
) -> int | None:
    return st.radio(
        label,
        range(len(options)),
        index=None,  # no answer is pre-selected
        format_func=lambda value: options[value],
        key=key,
        horizontal=horizontal,
    )


def checkin_page(country: str) -> None:
    st.header("Check-in")
    state = st.session_state
    stored: tuple[str, Result] | None = state.get("checkin_result")
    if stored is not None:
        show_results(MEASURES[stored[0]], stored[1], country)
        return

    st.write(
        f"{NOT_A_DIAGNOSIS} Nothing you answer is saved unless you choose to save the result "
        "at the end."
    )
    measure = st.radio(
        "Questionnaire",
        list(MEASURES),
        format_func=lambda m: f"{MEASURES[m].name} ({len(MEASURES[m].items)} questions)",
        key="measure",
    )
    q = MEASURES[str(measure)]
    st.subheader(q.name)
    st.write(q.stem)
    answers: list[int | None] = []
    for number, item in enumerate(q.items, start=1):
        answer = _choice(f"{number}. {item}", q.options, f"item-{q.id}-{number}")
        answers.append(answer)
        if q.self_harm_item == number - 1 and answer:
            # Right away, before the rest of the questions and before submitting.
            crisis_box(crisis_message(country, closing=ITEM_CLOSING))
    difficulty = None
    if q.difficulty_question and any(a for a in answers):
        difficulty = _choice(q.difficulty_question, q.difficulty_options, f"difficulty-{q.id}")

    if st.button("See my result", type="primary"):
        missing = [str(n) for n, a in enumerate(answers, start=1) if a is None]
        if missing:
            st.error(f"Please answer question {', '.join(missing)} first.")
        elif q.difficulty_question and any(answers) and difficulty is None:
            st.error("Please answer the last question about how difficult these problems are.")
        else:
            scored = [a for a in answers if a is not None]
            state.checkin_result = (q.id, q.score(scored, difficulty))
            state.pop("saved", None)
            st.rerun()


def show_results(q: Questionnaire, result: Result, country: str) -> None:
    view = describe_results(q, result, country)
    if view.crisis:
        crisis_box(view.crisis)
    st.subheader(view.title)
    st.write(view.not_a_diagnosis)
    if view.difficulty_line:
        st.write(view.difficulty_line)
    st.markdown(f"**What it means:** {view.meaning}")
    st.markdown(f"**What to do next:** {view.next_step}")
    if result.offer_full:
        full = MEASURES[result.offer_full]
        st.info(f"This score suggests taking the full {full.name} for a fuller picture.")
        st.button(f"Take the {full.name} now", on_click=_start_checkin, args=(result.offer_full,))
    st.subheader("Looking after yourself")
    st.write(view.self_care_heading)
    st.markdown("\n".join(f"- {t.text} ([{t.source}]({t.url}))" for t in view.self_care))
    st.subheader("If you need to talk to someone")
    st.markdown("\n".join(f"- {line}" for line in view.helplines))
    st.write(view.disclaimer_line)
    st.caption(view.source_line)
    st.caption(view.credit)
    if view.crisis:
        crisis_box(view.crisis)
    save_section(result)
    st.button("Start a new check-in", on_click=_new_checkin)


def _passphrase_problem(passphrase: str, again: str | None) -> str | None:
    try:
        vault.check_new_passphrase(passphrase)
    except vault.VaultError as exc:
        return f"Not accepted: {exc}."
    if again is not None and again != passphrase:
        return "The two passphrases did not match."
    return None


def _save(result: Result, passphrase: str, again: str | None) -> tuple[bool, str]:
    """Add ``result`` to the history, creating it if needed. ``(saved, message)``."""
    try:
        opened = st.session_state.get("vault")
        if opened is None and vault.Vault.exists():
            opened = vault.Vault.open(passphrase)
        elif opened is None:
            problem = _passphrase_problem(passphrase, again)
            if problem:
                return False, problem + " Nothing was saved."
            opened = vault.Vault.create(passphrase)
        opened.add(result)
    except vault.WrongPassphraseError as exc:
        return False, f"{exc}. Nothing was saved. Your existing history was not changed."
    except vault.VaultError as exc:
        return False, f"{exc}. Nothing was saved."
    return True, "Saved to your encrypted history on this computer."


def save_section(result: Result) -> None:
    if st.session_state.get("saved"):
        st.success(st.session_state.saved)
        return
    with st.expander("Save to my encrypted history"):
        try:
            exists = vault.Vault.exists()
        except vault.VaultError as exc:
            st.error(f"{exc}. Saving is not available.")
            return
        unlocked = st.session_state.get("vault") is not None
        if unlocked:
            st.write("Your history is unlocked in this session, so no passphrase is needed.")
        elif exists:
            st.write("Enter the passphrase of your existing history to add this result.")
        else:
            st.write(
                "This creates an encrypted history file on this computer, protected by a "
                "passphrase you choose. " + vault.NO_RECOVERY_WARNING
            )
        with st.form("save-form", clear_on_submit=True):
            passphrase = again = None
            if not unlocked:
                passphrase = st.text_input("Passphrase", type="password")
                if not exists:
                    again = st.text_input("Type the passphrase again", type="password")
            submitted = st.form_submit_button("Save this result")
        if submitted:
            saved, message = _save(result, passphrase or "", again)
            if saved:
                st.session_state.saved = message
                st.rerun()
            st.error(message)


# --- history ------------------------------------------------------------------------------


def _lock() -> None:
    st.session_state.pop("vault", None)


def _delete_history() -> None:
    state = st.session_state
    typed = str(state.get("delete-confirm", "")).strip()
    if typed != DELETE_WORD:
        state.delete_message = ("error", f"Not deleted. Type {DELETE_WORD} exactly to confirm.")
        return
    try:
        vault.delete_vault()
    except vault.VaultError as exc:
        state.delete_message = ("error", f"{exc}. Not deleted.")
        return
    state.pop("vault", None)
    state["delete-confirm"] = ""
    state.delete_message = ("success", "Deleted. " + vault.DELETE_NOTE)


def _show_records(records: list[dict[str, Any]], country: str) -> None:
    import pandas as pd

    if any(r["self_harm"] for r in records):
        crisis_box(crisis_message(country))
    if not records:
        st.write("No saved results yet.")
        return
    rows = []
    for r in records:
        m = MEASURES.get(r["measure"])
        rows.append(
            {
                "When (UTC)": pd.to_datetime(r["timestamp"]).tz_localize(None),
                "Measure": m.name if m else r["measure"],
                "Total": r["total"],
                "Out of": m.max_total if m else None,
                "Band": r["band"],
                "Thoughts of self-harm reported": "Yes" if r["self_harm"] else "No",
            }
        )
    frame = pd.DataFrame(rows)
    st.subheader("Saved results")
    st.dataframe(frame, hide_index=True)
    st.subheader("Totals over time")
    for measure in MEASURES.values():
        part = frame[frame["Measure"] == measure.name]
        if len(part) >= 2:
            st.write(f"{measure.name} total (0 to {measure.max_total}), oldest to newest")
            st.line_chart(part, x="When (UTC)", y="Total")
    trend = trend_lines(records)
    if trend:
        st.write("Trend (oldest to newest):")
        st.markdown("\n".join(f"- {line}" for line in trend))
    else:
        st.write("A trend appears once you have saved two results for the same measure.")
    st.write(f"{NOT_A_DIAGNOSIS} Talk to a health professional about any worries.")


def history_page(country: str) -> None:
    st.header("History")
    state = st.session_state
    message = state.pop("delete_message", None)
    if message is not None:
        (st.success if message[0] == "success" else st.error)(message[1])
    try:
        exists = vault.Vault.exists()
    except vault.VaultError as exc:
        st.error(f"{exc}.")
        return
    if not exists:
        st.info(
            "No saved history yet. After a check-in you can choose to save the result "
            "here, encrypted with a passphrase of your choice."
        )
        return

    opened = state.get("vault")
    if opened is None:
        st.write("Your history is encrypted. Enter your passphrase to open it.")
        with st.form("unlock-form", clear_on_submit=True):
            passphrase = st.text_input("History passphrase", type="password")
            submitted = st.form_submit_button("Unlock")
        if submitted:
            try:
                state.vault = vault.Vault.open(passphrase)
            except vault.WrongPassphraseError as exc:
                st.error(f"{exc}. Try again.")
            except vault.VaultError as exc:
                st.error(f"{exc}.")
            else:
                st.rerun()
    else:
        st.button("Lock", on_click=_lock)
        _show_records(opened.records(), country)

    st.subheader("Delete my history")
    st.write("This permanently deletes your saved history from this computer.")
    st.text_input(f"Type {DELETE_WORD} to confirm", key="delete-confirm")
    st.button("Delete my history", on_click=_delete_history)


def main() -> None:
    st.set_page_config(page_title="moodcheck", initial_sidebar_state="expanded")
    settings = Settings.from_env()
    page, country = sidebar(settings)
    st.title("moodcheck")
    if page == "Chat":
        chat_page(settings, country)
    elif page == "Check-in":
        checkin_page(country)
    else:
        history_page(country)


main()
