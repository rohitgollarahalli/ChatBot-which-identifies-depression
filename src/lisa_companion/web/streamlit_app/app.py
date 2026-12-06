"""The Lisa web app (Streamlit). Start it with ``lisa web``.

Everything here runs on this computer. The conversation and check-in answers live only in
``st.session_state`` (memory of this browser session); nothing is written to disk unless the
user opens "Save to my encrypted history" and gives a passphrase.

Wording of health text comes from the same modules the command line uses, so the two never
disagree: ``screening.flow.describe_results``, ``screening.guidance``, ``helplines``.
"""

from __future__ import annotations

import re
from typing import Any

import streamlit as st

from lisa_companion import vault
from lisa_companion.conversation.engine import Reply
from lisa_companion.conversation.session import MAX_MESSAGE_CHARS, needs_crisis_reply
from lisa_companion.helplines import (
    COUNTRIES,
    crisis_message,
    crisis_reminder,
    helpline_lines,
    normalize_country,
)
from lisa_companion.history import trend_lines
from lisa_companion.safety import DISCLAIMER
from lisa_companion.screening.flow import (
    ITEM_CLOSING,
    describe_results,
    is_self_harm_answer,
    needs_changed_answer_reminder,
)
from lisa_companion.screening.guidance import NOT_A_DIAGNOSIS
from lisa_companion.screening.measures import MEASURES
from lisa_companion.screening.model import Questionnaire, Result
from lisa_companion.web import guard
from lisa_companion.web.engine import EngineSetupError, build_engine
from lisa_companion.web.settings import Settings

PRIVACY_URL = "https://github.com/rohitgollarahalli/lisa/blob/master/docs/privacy.md"
PAGES = ("Chat", "Check-in", "History")
OTHER = "OTHER"  # any country without verified helplines: the generic findahelpline.com text
DELETE_WORD = "DELETE"
GREETING = (
    "Hi, I'm Lisa. I'm a computer program, not a person, and I can't give medical advice.\n"
    "Please answer in full sentences rather than one or two words.\n\n"
    "Hello. How are you feeling today?"
)
CHECKIN_HINT = "If you would like a short, validated questionnaire, open the Check-in page."
GOODBYE = (
    "Take care of yourself. This chat is not saved anywhere; it is gone when you clear it "
    "or close the page."
)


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


def plain(text: str) -> str:
    """``text`` with every ASCII punctuation mark backslash-escaped, so Markdown shows it as
    it is (notes can hold a model name or an address from the command line)."""
    return re.sub(r"([!-/:-@\[-`{-~])", r"\\\1", text)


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
    st.session_state.done = False


def _say_goodbye() -> None:
    st.session_state.done = True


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
    state.done = False  # the chat goes on, so the goodbye no longer applies
    state.messages.append({"role": "user", "text": text, "crisis": False})
    if needs_crisis_reply(text):
        reply = Reply(crisis_message(country), crisis=True)
    else:
        with st.spinner("Thinking..."):
            reply = state.engine.respond(text)
    shown = reply.text
    if reply.crisis:
        # The full message once, then the reminder.
        shown = crisis_reminder(country) if state.crisis_seen else crisis_message(country)
        state.crisis_seen = True
        state.crisis_ever = True  # not undone by Clear: the person has seen it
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
    # The new message is handled before the notices are drawn, so a notice caused by this
    # turn (the local model stopped answering) shows now, above the reply it explains.
    prompt = st.chat_input("Type a message", max_chars=MAX_MESSAGE_CHARS)
    if prompt and prompt.strip():
        _answer(prompt.strip(), country)
    if state.get("engine_error"):
        st.warning(plain(f"{state.engine_error}. Using the simple built-in engine instead."))
    if state.get("engine_note"):
        st.info(plain(state.engine_note))
    for notice in state.notices:
        st.info(plain(notice))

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
    left, right = st.columns(2)
    left.button("Clear conversation", on_click=_reset_chat)
    right.button("I'm done", on_click=_say_goodbye, key="im-done")
    if state.get("done"):
        # Same as `lisa chat`: a goodbye, and after any crisis message (in the chat, or the
        # self-harm question of a check-in; Clear does not undo it) the short helplines line
        # stays the last thing shown. Nothing is cleared or saved here.
        st.text(GOODBYE)
        if state.get("crisis_ever"):
            crisis_box(crisis_reminder(country))


# --- check-in -----------------------------------------------------------------------------


def _forget_answers(prefix: str = "") -> None:
    """Drop the kept answers (and their widget values) whose key starts with ``prefix``."""
    state = st.session_state
    kept = state.get("answers", {})
    for key in [k for k in (*kept, *state) if k.startswith(("item-", "difficulty-"))]:
        if key.startswith(("item-" + prefix, "difficulty-" + prefix)) or not prefix:
            kept.pop(key, None)
            state.pop(key, None)


def _start_checkin(measure_id: str, keep_current: bool = False) -> None:
    """Start a questionnaire. ``keep_current`` holds on to the result on screen, for saving
    later with the follow-up's (the WHO-5 before the PHQ-9)."""
    state = st.session_state
    stored = state.get("checkin_result")
    # Not carried if it was already saved from its own results page.
    carry = keep_current and not state.get("saved")
    state.earlier_results = [stored[1]] if carry and stored is not None else []
    state.earlier_for = measure_id
    state.pop("saved", None)
    state.pop("early_saved", None)
    state.checkin_result = None
    state.pop("self_harm_seen", None)  # a new questionnaire starts with nothing shown yet
    st.session_state.measure = measure_id
    st.session_state.measure_choice = measure_id
    _forget_answers(measure_id)


def _new_checkin() -> None:
    state = st.session_state
    _forget_answers()
    _start_checkin(state.get("measure_choice", "phq9"))
    state.pop("saved", None)
    state.earlier_results = []
    state.pop("early_saved", None)


def _go_back() -> None:
    """From the result back to the questions. The answers stay (``_choice`` restores them) and
    so does ``self_harm_seen``: a crisis message once shown cannot be taken back."""
    state = st.session_state
    state.checkin_result = None


def _choice(
    label: str, options: tuple[str, ...], key: str, *, horizontal: bool = True
) -> int | None:
    """A radio whose answer is also kept outside the widget. Streamlit forgets a widget's
    value when its page is not drawn; the kept copy puts it back when you return."""
    state = st.session_state
    kept = state.setdefault("answers", {})
    if key not in state and kept.get(key) is not None:
        state[key] = kept[key]
    value = st.radio(
        label,
        range(len(options)),
        index=None,  # no answer is pre-selected
        format_func=lambda value: options[value],
        key=key,
        horizontal=horizontal,
    )
    kept[key] = value
    return value  # type: ignore[no-any-return]


def checkin_page(country: str) -> None:
    st.header("Check-in")
    state = st.session_state
    stored: tuple[str, Result] | None = state.get("checkin_result")
    if stored is not None:
        show_results(MEASURES[stored[0]], stored[1], country)
        return
    # Streamlit drops the "measure" widget key while another page is shown; the choice is kept.
    if state.get("measure", state.get("measure_choice")) != state.get("earlier_for"):
        state.earlier_results = []  # another questionnaire: the held result does not follow it
    earlier: list[Result] = state.get("earlier_results", [])
    if state.get("early_saved") and not earlier:
        st.success(state.early_saved)
    if earlier:
        st.info(
            f"Your {MEASURES[earlier[0].measure_id].name} result is not saved yet. You can save "
            "it now, or together with the result of the questionnaire below. Switching to another "
            "questionnaire drops it."
        )
        save_section(earlier, early=True)

    st.write(
        f"{NOT_A_DIAGNOSIS} Nothing you answer is saved unless you choose to save the result "
        "at the end."
    )
    if "measure" not in state and "measure_choice" in state:
        state.measure = state.measure_choice
    measure = st.radio(
        "Questionnaire",
        list(MEASURES),
        format_func=lambda m: f"{MEASURES[m].name} ({len(MEASURES[m].items)} questions)",
        key="measure",
    )
    state.measure_choice = measure
    q = MEASURES[str(measure)]
    st.subheader(q.name)
    st.write(q.stem)
    answers: list[int | None] = []
    for number, item in enumerate(q.items, start=1):
        answer = _choice(f"{number}. {item}", q.options, f"item-{q.id}-{number}")
        answers.append(answer)
        if is_self_harm_answer(q, number - 1, answer):
            state.self_harm_seen = {*state.get("self_harm_seen", ()), q.id}
            state.crisis_ever = True
        if q.self_harm_item == number - 1 and q.id in state.get("self_harm_seen", ()):
            # Right away, before the rest of the questions and before submitting. It stays
            # even if the answer is changed to zero: shown once, it is not taken back.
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
        if q.follow_up_when_low:
            st.info(
                f"A low {q.name} score is worth following with a depression screen ({full.name})."
            )
        else:
            st.info(f"This score suggests taking the full {full.name} for a fuller picture.")
        st.button(
            f"Take the {full.name} now",
            on_click=_start_checkin,
            args=(result.offer_full, q.follow_up_keeps_result),
        )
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
    if needs_changed_answer_reminder(result, q.id in st.session_state.get("self_harm_seen", ())):
        # A self-harm answer was given and then changed to zero: the result is normal, but the
        # helplines are repeated, as the command line does.
        st.warning(to_markdown(crisis_reminder(country)))
    save_section([*st.session_state.get("earlier_results", []), result])
    if not st.session_state.get("saved"):
        st.button("Change my answers", on_click=_go_back)
    st.button("Start a new check-in", on_click=_new_checkin)


def _passphrase_problem(passphrase: str, again: str | None) -> str | None:
    try:
        vault.check_new_passphrase(passphrase)
    except vault.VaultError as exc:
        return f"Not accepted: {exc}."
    if again is not None and again != passphrase:
        return "The two passphrases did not match."
    return None


RELOCK = "The history was locked for safety. Enter your passphrase again."


def _relock(exc: vault.VaultError) -> str:
    """The unlocked history in this session no longer matches the file: forget it."""
    st.session_state.pop("vault", None)
    return f"{exc}. {RELOCK}"


def _save(results: list[Result], passphrase: str, again: str | None) -> tuple[bool, str]:
    """Add ``result`` to the history, creating it if needed. ``(saved, message)``."""
    was_unlocked = st.session_state.get("vault") is not None
    try:
        opened = st.session_state.get("vault")
        if opened is None and vault.Vault.exists():
            opened = vault.Vault.open(passphrase)
        elif opened is None:
            problem = _passphrase_problem(passphrase, again)
            if problem:
                return False, problem + " Nothing was saved."
            opened = vault.Vault.create(passphrase)
        for item in results:
            opened.add(item)
    except vault.WrongPassphraseError as exc:
        return False, f"{exc}. Nothing was saved. Your existing history was not changed."
    except vault.VaultError as exc:
        if was_unlocked:
            return False, f"{_relock(exc)} Nothing was saved."
        return False, f"{exc}. Nothing was saved."
    return True, "Saved to your encrypted history on this computer."


def save_section(results: list[Result], early: bool = False) -> None:
    what = "this result" if len(results) == 1 else f"these {len(results)} results"
    if not early and st.session_state.get("saved"):
        st.success(st.session_state.saved)
        return
    with st.expander("Save to my encrypted history"):
        problem = st.session_state.pop("save_problem", None)
        if problem:
            st.error(plain(problem))
        try:
            exists = vault.Vault.exists()
        except vault.VaultError as exc:
            st.error(f"{exc}. Saving is not available.")
            return
        unlocked = st.session_state.get("vault") is not None
        if unlocked:
            st.write("Your history is unlocked in this session, so no passphrase is needed.")
        elif exists:
            st.write("Enter the passphrase of your existing history to add " + what + ".")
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
            submitted = st.form_submit_button(f"Save {what}")
        if submitted:
            saved, message = _save(results, passphrase or "", again)
            if saved:
                if early:  # the later save then covers only the questionnaire taken next
                    st.session_state.early_saved = message
                    st.session_state.earlier_results = []
                else:
                    st.session_state.saved = message
                st.rerun()
            if st.session_state.get("vault") is None and unlocked:
                st.session_state.save_problem = message  # redraw with the passphrase fields
                st.rerun()
            st.error(plain(message))


# --- history ------------------------------------------------------------------------------


def _lock() -> None:
    st.session_state.pop("vault", None)


def _delete_history() -> None:
    """Delete the file, but only for someone who has the passphrase: the unlocked history of
    this session (checked against the file once more) or a passphrase typed here."""
    state = st.session_state
    typed = str(state.get("delete-confirm", "")).strip()
    if typed != DELETE_WORD:
        state.delete_message = ("error", f"Not deleted. Type {DELETE_WORD} exactly to confirm.")
        return
    try:
        opened = state.get("vault")
        if opened is not None:
            opened.refresh()
        elif not state.get("delete-pass"):
            state.delete_message = (
                "error",
                "Not deleted. Enter your history passphrase too: deleting needs it.",
            )
            return
        else:
            vault.Vault.open(str(state["delete-pass"]))
        deleted = vault.delete_vault()
    except vault.WrongPassphraseError as exc:
        state.delete_message = ("error", f"{exc}. Not deleted. Your history was not changed.")
        return
    except vault.VaultError as exc:
        state.delete_message = ("error", f"{exc}. Not deleted.")
        if state.get("vault") is not None:
            state.delete_message = ("error", f"{_relock(exc)} Not deleted.")
        return
    for key in ("vault", "saved", "save_problem"):
        state.pop(key, None)
    state["delete-confirm"] = ""
    state["delete-pass"] = ""
    if deleted:
        state.delete_message = ("success", "Deleted. " + vault.DELETE_NOTE)
    else:
        state.delete_message = ("info", "There was no saved history to delete.")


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
                "Percent": f"{m.percent(r['total'])}%" if m and m.percent_multiplier else "",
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
            direction = "higher is better" if measure.higher_is_better else "lower is better"
            st.write(
                f"{measure.name} total (0 to {measure.max_total}, {direction}), oldest to newest"
            )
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
        show = {"success": st.success, "info": st.info}.get(message[0], st.error)
        show(plain(message[1]))
    try:
        exists = vault.Vault.exists()
    except vault.VaultError as exc:
        st.error(f"{exc}.")
        return
    if not exists:
        state.pop("vault", None)
        st.info(
            "No saved history yet. After a check-in you can choose to save the result "
            "here, encrypted with a passphrase of your choice."
        )
        return

    st.write(
        f"For your safety the history locks itself after {guard.IDLE_LOCK_SECONDS // 60} "
        "minutes without activity. Locking only forgets the passphrase-derived key held in "
        "this browser session; your saved file is not changed."
    )
    opened = state.get("vault")
    records: list[dict[str, Any]] = []
    if opened is not None:
        try:  # other programs may have added records, or replaced the file
            records = opened.refresh()
        except vault.VaultError as exc:
            st.error(plain(_relock(exc)))
            opened = None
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
        _show_records(records, country)

    st.subheader("Delete my history")
    st.write(
        "This permanently deletes your saved history from this computer. "
        "It needs your passphrase: unlock the history first, or type it here."
    )
    if opened is None:
        st.text_input("History passphrase (needed to delete)", type="password", key="delete-pass")
    st.text_input(f"Type {DELETE_WORD} to confirm", key="delete-confirm")
    st.button("Delete my history", on_click=_delete_history)


def _refuse(settings: Settings) -> None:
    """Shown instead of the app when the page was not reached through this computer's own
    address. Plain text only, and the helplines, so nobody is left without them."""
    st.text(f"This page must be opened at http://127.0.0.1:{settings.port}")
    st.text("\n".join(helpline_lines(_initial_country(settings))))


def _lock_if_idle() -> bool:
    """Forget the unlocked history once ``guard.IDLE_LOCK_SECONDS`` have passed since the
    last interaction. True when it just locked. Does not touch the activity clock."""
    state = st.session_state
    last = state.get("last_active")
    if state.get("vault") is None or last is None or not guard.is_idle(last, guard.now()):
        return False
    state.pop("vault")
    state.lock_notice = (
        f"Your history was locked after {guard.IDLE_LOCK_SECONDS // 60} minutes "
        "without activity. Enter your passphrase to open it again."
    )
    return True


def _auto_lock() -> None:
    """Every full script run is an interaction (the user clicked or typed something), so it
    first applies a pending lock, then restarts the clock."""
    _lock_if_idle()
    st.session_state.last_active = guard.now()


@st.fragment(run_every=guard.IDLE_CHECK_SECONDS)
def _idle_watch() -> None:
    """Runs in the browser's timer with no user interaction, only while the history is
    unlocked. Fragment reruns are not interactions, so they never restart the clock. When
    the time is up the whole app reruns so the decrypted records leave the page; the chat
    and check-in answers are kept in the session, so nothing else is lost."""
    if _lock_if_idle() or st.session_state.get("vault") is None:
        st.rerun()  # also when the key went away some other way: this watcher is then not needed


def main() -> None:
    st.set_page_config(page_title="Lisa", initial_sidebar_state="expanded")
    settings = Settings.from_env()
    if not guard.host_allowed(guard.request_host(), settings.port):
        _refuse(settings)
        return
    _auto_lock()
    if st.session_state.get("vault") is not None:
        _idle_watch()
    page, country = sidebar(settings)
    st.title("Lisa")
    notice = st.session_state.pop("lock_notice", None)
    if notice:
        st.info(notice)  # on every page: the lock can fire while the user is on another one
    if page == "Chat":
        chat_page(settings, country)
    elif page == "Check-in":
        checkin_page(country)
    else:
        history_page(country)


main()
