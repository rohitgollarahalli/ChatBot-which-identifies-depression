"""The Streamlit app, driven with Streamlit's own test harness (no browser, no network)."""

import inspect

import pytest

pytest.importorskip("streamlit", reason="the web app needs the optional 'web' extra")
pytest.importorskip("pandas", reason="installed with streamlit")

from streamlit.testing.v1 import AppTest  # noqa: E402

from lisa_companion import vault  # noqa: E402
from lisa_companion.conversation.engine import Engine  # noqa: E402
from lisa_companion.helplines import crisis_message, crisis_reminder  # noqa: E402
from lisa_companion.safety import DISCLAIMER  # noqa: E402
from lisa_companion.screening.flow import ITEM_CLOSING, format_results  # noqa: E402
from lisa_companion.screening.guidance import guidance_for  # noqa: E402
from lisa_companion.screening.measures import MEASURES  # noqa: E402
from lisa_companion.web import guard  # noqa: E402
from lisa_companion.web.launch import app_path  # noqa: E402

PASSPHRASE = "correct horse battery"
GOOD_HOST = "127.0.0.1:8501"
HOST = [GOOD_HOST]  # what the pretend browser sent as its Host header (None: no header)
CLOCK = [1000.0]


@pytest.fixture(autouse=True)
def pretend_browser(monkeypatch):
    """AppTest has no request headers, so the Host header and the clock are stood in for."""
    HOST[0] = GOOD_HOST
    CLOCK[0] = 1000.0
    monkeypatch.setattr(guard, "request_host", lambda: HOST[0])
    monkeypatch.setattr(guard, "now", lambda: CLOCK[0])


def unescape(text):
    """Notes are shown with every punctuation mark backslash-escaped."""
    import re

    return re.sub(r"\\([!-/:-@\[-`{-~])", r"\1", text)


def start(page="Chat"):
    at = AppTest.from_file(str(app_path()), default_timeout=30).run()
    assert not at.exception
    if page != "Chat":
        at.sidebar.radio(key="page").set_value(page).run()
        assert not at.exception
    return at


def sidebar_text(at):
    return "\n".join(m.value for m in at.sidebar.markdown)


def main_text(at):
    parts = [m.value for m in at.markdown] + [e.value for e in at.error]
    parts += [e.value for e in at.info] + [e.value for e in at.success]
    parts += [e.value for e in at.subheader] + [e.value for e in at.caption]
    return "\n".join(parts)


def button(at, label):
    return next(b for b in at.button if b.label == label)


def answer_phq9(at, values):
    for number, value in enumerate(values, start=1):
        at.radio(key=f"item-phq9-{number}").set_value(value)
    return at.run()


def finish_checkin(at, values, difficulty=None):
    answer_phq9(at, values)
    if difficulty is not None:
        at.radio(key="difficulty-phq9").set_value(difficulty).run()
    button(at, "See my result").click().run()
    assert not at.exception
    return at


class Spy(Engine):
    def __init__(self):
        self.calls = []

    def _generate(self, message):
        self.calls.append(message)
        return "Tell me more about that."


@pytest.fixture
def spy(monkeypatch):
    engine = Spy()
    monkeypatch.setattr("lisa_companion.web.engine.build_engine", lambda s, n: (engine, None))
    return engine


# --- always visible -------------------------------------------------------------------------


@pytest.mark.parametrize("page", ["Chat", "Check-in", "History"])
def test_sidebar_help_is_on_every_page(page):
    at = start(page)
    text = sidebar_text(at)
    assert "If you're struggling right now" in text
    assert "988" in text
    assert "findahelpline.com" in text
    assert DISCLAIMER in text
    assert "Your data stays on this computer" in text
    assert "privacy.md" in text


def test_page_title_and_greeting_say_lisa_is_a_program():
    at = start("Chat")
    assert at.title[0].value == "Lisa"
    shown = " ".join(t.value for t in at.text)
    assert "I'm Lisa. I'm a computer program, not a person" in shown


def test_country_selector_changes_helplines():
    at = start("Check-in")
    at.sidebar.selectbox(key="country").set_value("GB").run()
    assert "Samaritans" in sidebar_text(at)
    at.sidebar.selectbox(key="country").set_value("OTHER").run()
    assert "findahelpline.com" in sidebar_text(at)
    assert "Samaritans" not in sidebar_text(at)


def test_country_setting_from_launch(monkeypatch):
    monkeypatch.setenv("LISA_WEB_COUNTRY", "AU")
    assert "Lifeline: call 13 11 14" in sidebar_text(start())


# --- chat -----------------------------------------------------------------------------------


def test_chat_replies_and_keeps_conversation_in_session_only(spy, isolated_data_dir):
    at = start()
    at.chat_input[0].set_value("My week was tiring.").run()
    assert spy.calls == ["My week was tiring."]
    assert "Tell me more about that." in [t.value for t in at.text]
    button(at, "Clear conversation").click().run()
    assert "Tell me more about that." not in [t.value for t in at.text]
    assert not isolated_data_dir.exists()


def test_chat_crisis_message_never_reaches_the_engine(spy):
    at = start()
    at.chat_input[0].set_value("I want to die").run()
    assert not at.exception
    assert spy.calls == []
    assert len(at.error) == 1
    assert "Support is available right now." in at.error[0].value
    assert "988" in at.error[0].value
    at.chat_input[0].set_value("I'm not suicidal, I'm ok").run()
    assert spy.calls == []
    assert "Please remember" in at.error[1].value


def test_chat_crisis_reply_uses_selected_country(spy):
    at = start()
    at.sidebar.selectbox(key="country").set_value("GB").run()
    at.chat_input[0].set_value("I want to kill myself").run()
    assert "Samaritans" in at.error[0].value


def ends_with_reminder(value, code):
    """The page shows the reminder as Markdown (bullets, blank lines), so compare line by line."""
    lines = [line.strip().removeprefix("- ") for line in crisis_reminder(code).splitlines()]
    bullets = [f"- {line}" for line in lines[1:]]
    positions = [value.find(piece) for piece in [lines[0], *bullets]]
    return min(positions) >= 0 and positions == sorted(positions) and value.endswith(lines[-1])


def test_im_done_after_a_crisis_message_shows_the_helplines_line(spy):
    at = start()
    at.chat_input[0].set_value("I want to die").run()
    button(at, "I'm done").click().run()
    assert not at.exception
    assert ends_with_reminder(at.error[-1].value, "US")
    assert "Support is available right now." in at.error[-1].value
    assert spy.calls == []


def test_im_done_helplines_line_respects_the_country(spy):
    at = start()
    at.sidebar.selectbox(key="country").set_value("GB").run()
    at.chat_input[0].set_value("I want to kill myself").run()
    button(at, "I'm done").click().run()
    assert ends_with_reminder(at.error[-1].value, "GB")
    assert "988" not in at.error[-1].value


def test_im_done_after_clear_still_shows_the_line(spy):
    at = start()
    at.chat_input[0].set_value("I want to die").run()
    button(at, "Clear conversation").click().run()
    button(at, "I'm done").click().run()
    assert ends_with_reminder(at.error[-1].value, "US")


def test_im_done_after_checkin_self_harm_answer_shows_the_line(spy):
    at = start("Check-in")
    at.radio(key="item-phq9-9").set_value(1).run()
    at.sidebar.radio(key="page").set_value("Chat").run()
    button(at, "I'm done").click().run()
    assert ends_with_reminder(at.error[-1].value, "US")


def test_im_done_without_a_crisis_message_does_not_nag(spy):
    at = start()
    at.chat_input[0].set_value("My week was tiring.").run()
    button(at, "I'm done").click().run()
    assert not at.exception
    assert any("take care" in t.value.lower() for t in at.text)
    assert len(at.error) == 0


def test_im_done_goodbye_goes_away_when_the_chat_continues_or_is_cleared(spy):
    at = start()
    button(at, "I'm done").click().run()
    assert any("take care" in t.value.lower() for t in at.text)
    at.chat_input[0].set_value("One more thing.").run()
    assert not any("take care" in t.value.lower() for t in at.text)
    button(at, "I'm done").click().run()
    button(at, "Clear conversation").click().run()
    assert not any("take care" in t.value.lower() for t in at.text)


def test_im_done_keeps_nothing_and_clears_nothing(spy, isolated_data_dir):
    at = start()
    at.chat_input[0].set_value("My week was tiring.").run()
    button(at, "I'm done").click().run()
    assert "Tell me more about that." in [t.value for t in at.text]
    assert not isolated_data_dir.exists()


def test_chat_screens_the_engine_reply_too(monkeypatch):
    class Drifting(Engine):
        def _generate(self, message):
            return "You should kill yourself."

    monkeypatch.setattr("lisa_companion.web.engine.build_engine", lambda s, n: (Drifting(), None))
    at = start()
    at.chat_input[0].set_value("Hello there").run()
    assert "kill yourself" not in main_text(at)
    assert at.error and "988" in at.error[0].value


def test_chat_does_not_render_model_markdown(spy, monkeypatch):
    class Image(Engine):
        def _generate(self, message):
            return "![x](https://example.com/p.png?q=1)"

    monkeypatch.setattr("lisa_companion.web.engine.build_engine", lambda s, n: (Image(), None))
    at = start()
    at.chat_input[0].set_value("Hello there").run()
    assert "![x](https://example.com/p.png?q=1)" in [t.value for t in at.text]
    assert not any("example.com" in m.value for m in at.markdown)


def test_chat_falls_back_to_eliza_when_the_ollama_address_is_refused(monkeypatch):
    monkeypatch.setenv("LISA_WEB_ENGINE", "ollama")
    monkeypatch.setenv("LISA_WEB_OLLAMA_URL", "http://example.com:11434")
    at = start()
    assert at.warning and "built-in engine" in unescape(at.warning[0].value)
    at.chat_input[0].set_value("I am tired today.").run()
    assert not at.exception
    assert len([t for t in at.text if t.value]) >= 3


def test_chat_with_local_ollama_uses_it_and_says_so(monkeypatch, fake_ollama):
    monkeypatch.setenv("LISA_WEB_ENGINE", "ollama")
    monkeypatch.setenv("LISA_WEB_OLLAMA_URL", fake_ollama.url)
    at = start()
    assert any("only to the Ollama server on this computer" in unescape(i.value) for i in at.info)
    at.chat_input[0].set_value("I am tired today.").run()
    assert "That sounds hard. Tell me more?" in [t.value for t in at.text]


# --- check-in -------------------------------------------------------------------------------


def test_checkin_has_no_preselected_answers():
    at = start("Check-in")
    assert all(at.radio(key=f"item-phq9-{n}").value is None for n in range(1, 10))


def test_checkin_item_9_shows_crisis_box_before_submit():
    at = start("Check-in")
    answer_phq9(at, [0] * 8 + [0])
    assert len(at.error) == 0
    at.radio(key="item-phq9-9").set_value(1).run()
    assert len(at.error) == 1
    assert "988" in at.error[0].value
    assert ITEM_CLOSING.splitlines()[0] in at.error[0].value
    assert "Please reach out to one of them first." not in at.error[0].value


def test_checkin_item_9_crisis_box_at_top_of_results_and_not_overridden_by_band():
    at = finish_checkin(start("Check-in"), [0] * 8 + [1], difficulty=0)
    assert len(at.error) == 2  # top and bottom, like the command line
    assert "Please reach out to one of them first." in at.error[0].value
    assert "That matters whatever the total score is." in main_text(at)
    assert "few or no problems" not in main_text(at)


def test_checkin_result_matches_command_line_text():
    values = [1, 1, 1, 1, 1, 1, 1, 1, 0]
    at = finish_checkin(start("Check-in"), values, difficulty=1)
    q = MEASURES["phq9"]
    text = main_text(at)
    guidance = guidance_for("phq9", "Mild")
    assert "PHQ-9 result: 8 out of 27, Mild" in text
    assert f"**What it means:** {guidance.meaning}" in text
    assert f"**What to do next:** {guidance.next_step}" in text
    assert 'Difficulty these problems cause (not part of the score): "Somewhat difficult".' in text
    assert len(at.error) == 0
    # every sentence of the command-line results screen appears here as well
    result = q.score(values, 1)
    for line in format_results(q, result, "US"):
        for sentence in (s.strip() for s in line.split("\n")):
            if sentence.startswith(("-", "If you need")) or not sentence:
                continue
            assert sentence in text.replace("**", ""), sentence


def test_checkin_requires_every_answer():
    at = start("Check-in")
    answer_phq9(at, [1, 1])
    button(at, "See my result").click().run()
    assert at.error and "question 3, 4, 5, 6, 7, 8, 9" in at.error[0].value
    assert not any("result:" in s.value for s in at.subheader)


def test_checkin_difficulty_question_only_when_something_was_answered():
    at = start("Check-in")
    answer_phq9(at, [0] * 9)
    assert not any(r.key == "difficulty-phq9" for r in at.radio)
    at.radio(key="item-phq9-1").set_value(2).run()
    assert any(r.key == "difficulty-phq9" for r in at.radio)
    button(at, "See my result").click().run()
    assert at.error and "difficult" in at.error[0].value


def test_checkin_phq2_offers_the_full_phq9():
    at = start("Check-in")
    at.radio(key="measure").set_value("phq2").run()
    at.radio(key="item-phq2-1").set_value(2).run()
    at.radio(key="item-phq2-2").set_value(2).run()
    button(at, "See my result").click().run()
    assert not at.exception
    assert any("full PHQ-9" in i.value for i in at.info)
    button(at, "Take the PHQ-9 now").click().run()
    assert not at.exception
    assert at.radio(key="measure").value == "phq9"
    assert at.radio(key="item-phq9-1").value is None


def test_checkin_gad7_uses_its_own_wording():
    at = start("Check-in")
    at.radio(key="measure").set_value("gad7").run()
    labels = at.radio(key="item-gad7-1").options
    assert "Over half the days" in labels


def test_headings_do_not_skip_levels():
    for page in ("Chat", "Check-in", "History"):
        at = start(page)
        assert len(at.title) == 1
        assert len(at.header) == 1
    at = finish_checkin(start("Check-in"), [1] * 8 + [0])
    assert len(at.title) == len(at.header) == 1
    assert at.subheader


# --- nothing saved unless asked -------------------------------------------------------------


def test_nothing_is_written_without_saving(isolated_data_dir, tmp_path):
    at = start()
    at.chat_input[0].set_value("My week was tiring and long.").run()
    at.sidebar.radio(key="page").set_value("Check-in").run()
    finish_checkin(at, [2] * 9, difficulty=2)
    at.sidebar.radio(key="page").set_value("History").run()
    assert not isolated_data_dir.exists()
    assert not vault.Vault.exists()
    assert [p for p in (tmp_path / "home").rglob("*") if p.is_file()] == []


def test_save_then_unlock_history_round_trip(fast_kdf, isolated_data_dir):
    at = finish_checkin(start("Check-in"), [1] * 8 + [0], difficulty=0)
    assert "Save to my encrypted history" in [e.label for e in at.expander]
    at.text_input[0].set_value(PASSPHRASE)
    at.text_input[1].set_value(PASSPHRASE)
    button(at, "Save this result").click().run()
    assert not at.exception
    assert any("Saved to your encrypted history" in s.value for s in at.success)
    assert (isolated_data_dir / vault.FILE_NAME).exists()
    assert b"Mild" not in (isolated_data_dir / vault.FILE_NAME).read_bytes()

    # a second check-in, saved into the existing history (one passphrase field)
    button(at, "Start a new check-in").click().run()
    finish_checkin(at, [2] * 8 + [0], difficulty=1)
    assert len(at.text_input) == 1
    at.text_input[0].set_value(PASSPHRASE)
    button(at, "Save this result").click().run()
    assert any("Saved to your encrypted history" in s.value for s in at.success)

    at.sidebar.radio(key="page").set_value("History").run()
    assert not at.dataframe  # locked: nothing shown
    at.text_input[0].set_value(PASSPHRASE)
    button(at, "Unlock").click().run()
    assert not at.exception
    assert len(at.dataframe) == 1
    frame = at.dataframe[0].value
    assert list(frame["Total"]) == [8, 16]
    assert list(frame["Measure"]) == ["PHQ-9", "PHQ-9"]
    assert any("PHQ-9 (lower is better): 8" in m.value and "16" in m.value for m in at.markdown)
    assert at.get("vega_lite_chart") or at.get("arrow_vega_lite_chart")  # the line chart

    button(at, "Lock").click().run()
    assert not at.dataframe
    assert "vault" not in at.session_state


def test_wrong_passphrase_is_refused_on_save_and_unlock(fast_kdf, isolated_data_dir):
    vault.Vault.create(PASSPHRASE, isolated_data_dir, fast_kdf)
    before = (isolated_data_dir / vault.FILE_NAME).read_bytes()
    at = finish_checkin(start("Check-in"), [1] * 9, difficulty=0)
    at.text_input[0].set_value("not the passphrase")
    button(at, "Save this result").click().run()
    assert any("wrong passphrase" in e.value for e in at.error)
    assert (isolated_data_dir / vault.FILE_NAME).read_bytes() == before

    at.sidebar.radio(key="page").set_value("History").run()
    at.text_input[0].set_value("not the passphrase")
    button(at, "Unlock").click().run()
    assert any("wrong passphrase" in e.value for e in at.error)
    assert not at.dataframe
    assert "vault" not in at.session_state


def test_new_passphrase_rules_and_mismatch(fast_kdf, isolated_data_dir):
    at = finish_checkin(start("Check-in"), [1] * 9, difficulty=0)
    at.text_input[0].set_value("short")
    at.text_input[1].set_value("short")
    button(at, "Save this result").click().run()
    assert any("Nothing was saved" in e.value for e in at.error)
    at.text_input[0].set_value(PASSPHRASE)
    at.text_input[1].set_value(PASSPHRASE + "x")
    button(at, "Save this result").click().run()
    assert any("did not match" in e.value for e in at.error)
    assert not vault.Vault.exists()


def test_history_crisis_box_and_delete_needs_the_word(fast_kdf, isolated_data_dir):
    history = vault.Vault.create(PASSPHRASE, isolated_data_dir, fast_kdf)
    history.add(MEASURES["phq9"].score([0] * 8 + [1], 0))
    at = start("History")
    at.text_input[0].set_value(PASSPHRASE)
    button(at, "Unlock").click().run()
    assert at.error and "988" in at.error[0].value  # a saved result reported self-harm

    at.text_input(key="delete-confirm").set_value("delete")
    button(at, "Delete my history").click().run()
    assert any("Not deleted" in unescape(e.value) for e in at.error)
    assert vault.Vault.exists()

    at.text_input(key="delete-confirm").set_value("DELETE")
    button(at, "Delete my history").click().run()
    assert any("Deleted." in unescape(s.value) for s in at.success)
    assert not vault.Vault.exists()
    assert "vault" not in at.session_state


def test_history_without_a_file_says_so():
    at = start("History")
    assert any("No saved history yet" in i.value for i in at.info)


def test_crisis_box_text_is_the_command_line_text():
    at = start("Check-in")
    at.radio(key="item-phq9-9").set_value(3).run()
    for line in crisis_message("US", closing=ITEM_CLOSING).splitlines():
        assert line.strip().removeprefix("- ") in at.error[0].value


# --- Host header check (DNS rebinding) -------------------------------------------------------


@pytest.mark.parametrize("host", ["evil.example:8501", "127.0.0.1:9999", "127.0.0.1", None, ""])
def test_unexpected_host_shows_only_the_refusal_and_helplines(host):
    HOST[0] = host
    at = start()
    text = "\n".join(t.value for t in at.text)
    assert "This page must be opened at http://127.0.0.1:8501" in text
    assert "988" in text and "findahelpline.com" in text
    assert not at.chat_input and not at.radio and not at.text_input and not at.button
    assert not at.sidebar.radio and not at.sidebar.selectbox
    assert not at.title and not at.header


def test_unexpected_host_cannot_reach_other_pages_or_the_engine(spy, fast_kdf, isolated_data_dir):
    vault.Vault.create(PASSPHRASE, isolated_data_dir, fast_kdf)
    HOST[0] = "evil.example:8501"
    at = start()
    assert not at.text_input
    assert spy.calls == []


@pytest.mark.parametrize("host", ["localhost:8501", "[::1]:8501", "127.0.0.1:8501"])
def test_expected_hosts_show_the_app(host):
    HOST[0] = host
    assert start().title


def test_host_check_uses_the_port_from_the_launch_settings(monkeypatch):
    monkeypatch.setenv("LISA_WEB_PORT", "8642")
    assert not start().title  # the pretend browser still says 8501
    HOST[0] = "127.0.0.1:8642"
    assert start().title


# --- delete needs proof of the passphrase ---------------------------------------------------


def make_history(fast_kdf, directory, values=(0,) * 8 + (1,)):
    history = vault.Vault.create(PASSPHRASE, directory, fast_kdf)
    history.add(MEASURES["phq9"].score(list(values), 0))
    return history


def test_delete_while_locked_needs_the_passphrase(fast_kdf, isolated_data_dir):
    make_history(fast_kdf, isolated_data_dir)
    at = start("History")
    at.text_input(key="delete-confirm").set_value("DELETE")
    button(at, "Delete my history").click().run()
    assert any("passphrase" in e.value and "Not deleted" in unescape(e.value) for e in at.error)
    assert vault.Vault.exists()

    at.text_input(key="delete-confirm").set_value("DELETE")
    at.text_input(key="delete-pass").set_value("not the passphrase")
    button(at, "Delete my history").click().run()
    assert any("wrong passphrase" in unescape(e.value) for e in at.error)
    assert vault.Vault.exists()

    at.text_input(key="delete-confirm").set_value("DELETE")
    at.text_input(key="delete-pass").set_value(PASSPHRASE)
    button(at, "Delete my history").click().run()
    assert any("Deleted." in unescape(s.value) for s in at.success)
    assert not vault.Vault.exists()


def test_delete_while_unlocked_needs_no_second_passphrase(fast_kdf, isolated_data_dir):
    make_history(fast_kdf, isolated_data_dir)
    at = start("History")
    at.text_input[0].set_value(PASSPHRASE)
    button(at, "Unlock").click().run()
    assert not any(t.key == "delete-pass" for t in at.text_input)
    at.text_input(key="delete-confirm").set_value("DELETE")
    button(at, "Delete my history").click().run()
    assert not vault.Vault.exists()
    assert "vault" not in at.session_state


def test_delete_with_nothing_to_delete_says_so(fast_kdf, isolated_data_dir, monkeypatch):
    make_history(fast_kdf, isolated_data_dir)
    at = start("History")
    at.text_input[0].set_value(PASSPHRASE)
    button(at, "Unlock").click().run()
    monkeypatch.setattr(vault, "delete_vault", lambda *a, **k: False)
    at.text_input(key="delete-confirm").set_value("DELETE")
    button(at, "Delete my history").click().run()
    texts = [e.value for e in at.error] + [i.value for i in at.info]
    assert any("There was no saved history to delete." in unescape(t) for t in texts)
    assert not any("Deleted." in unescape(s.value) for s in at.success)


def test_saved_message_does_not_survive_a_delete(fast_kdf, isolated_data_dir):
    at = finish_checkin(start("Check-in"), [1] * 9, difficulty=0)
    at.text_input[0].set_value(PASSPHRASE)
    at.text_input[1].set_value(PASSPHRASE)
    button(at, "Save this result").click().run()
    assert any("Saved to your encrypted history" in s.value for s in at.success)
    at.sidebar.radio(key="page").set_value("History").run()
    at.text_input(key="delete-confirm").set_value("DELETE")
    at.text_input(key="delete-pass").set_value(PASSPHRASE)
    button(at, "Delete my history").click().run()
    assert not vault.Vault.exists()
    at.sidebar.radio(key="page").set_value("Check-in").run()
    assert not any("Saved to your encrypted history" in s.value for s in at.success)
    assert "Save to my encrypted history" in [e.label for e in at.expander]


# --- notices come with the turn that causes them ----------------------------------------------


def test_fallback_notice_appears_on_the_same_turn(monkeypatch):
    from lisa_companion.conversation.eliza import ElizaEngine
    from lisa_companion.conversation.engine import EngineUnavailable
    from lisa_companion.conversation.fallback import FallbackEngine

    class Down(Engine):
        def _generate(self, message):
            raise EngineUnavailable("connection refused")

    monkeypatch.setattr(
        "lisa_companion.web.engine.build_engine",
        lambda s, notify: (FallbackEngine(Down(), ElizaEngine(), notify), None),
    )
    at = start()
    at.chat_input[0].set_value("I am tired today.").run()
    assert not at.exception
    assert any("isn't available (connection refused)" in unescape(i.value) for i in at.info)


# --- leaving a page does not lose check-in answers ------------------------------------------------


def test_checkin_answers_survive_visiting_other_pages():
    at = start("Check-in")
    at.radio(key="measure").set_value("phq2").run()
    at.radio(key="item-phq2-1").set_value(2).run()
    at.sidebar.radio(key="page").set_value("Chat").run()
    at.sidebar.radio(key="page").set_value("History").run()
    at.sidebar.radio(key="page").set_value("Check-in").run()
    assert not at.exception
    assert at.radio(key="measure").value == "phq2"
    assert at.radio(key="item-phq2-1").value == 2
    assert at.radio(key="item-phq2-2").value is None
    at.radio(key="item-phq2-2").set_value(1).run()
    button(at, "See my result").click().run()
    assert any("PHQ-2 result: 3" in s.value for s in at.subheader)


def test_item_9_crisis_box_and_difficulty_survive_visiting_other_pages():
    at = start("Check-in")
    answer_phq9(at, [0] * 8 + [2])
    at.radio(key="difficulty-phq9").set_value(1).run()
    assert len(at.error) == 1
    at.sidebar.radio(key="page").set_value("Chat").run()
    at.sidebar.radio(key="page").set_value("Check-in").run()
    assert at.radio(key="item-phq9-9").value == 2
    assert at.radio(key="difficulty-phq9").value == 1
    assert len(at.error) == 1 and "988" in at.error[0].value


def test_a_new_checkin_starts_empty_even_after_leaving_the_page():
    at = finish_checkin(start("Check-in"), [1] * 9, difficulty=0)
    button(at, "Start a new check-in").click().run()
    at.sidebar.radio(key="page").set_value("Chat").run()
    at.sidebar.radio(key="page").set_value("Check-in").run()
    assert all(at.radio(key=f"item-phq9-{n}").value is None for n in range(1, 10))


def test_changing_an_answer_after_a_visit_sticks():
    at = start("Check-in")
    at.radio(key="item-phq9-1").set_value(1).run()
    at.sidebar.radio(key="page").set_value("Chat").run()
    at.sidebar.radio(key="page").set_value("Check-in").run()
    at.radio(key="item-phq9-1").set_value(3).run()
    assert at.radio(key="item-phq9-1").value == 3


# --- a history file that changed behind our back -------------------------------------------


def unlock(at):
    at.text_input[0].set_value(PASSPHRASE)
    button(at, "Unlock").click().run()
    assert not at.exception


def test_replaced_history_file_locks_and_asks_again(fast_kdf, isolated_data_dir):
    make_history(fast_kdf, isolated_data_dir)
    at = start("History")
    unlock(at)
    assert at.dataframe
    vault.delete_vault(isolated_data_dir)
    vault.Vault.create("another passphrase!", isolated_data_dir, fast_kdf)
    at.run()
    assert not at.exception
    assert "vault" not in at.session_state
    assert any("locked" in e.value and "passphrase" in e.value for e in at.error)
    assert not at.dataframe
    assert any(t.label == "History passphrase" for t in at.text_input)


def test_save_into_a_replaced_history_locks_and_asks_again(fast_kdf, isolated_data_dir):
    make_history(fast_kdf, isolated_data_dir)
    at = start("History")
    unlock(at)
    at.sidebar.radio(key="page").set_value("Check-in").run()
    finish_checkin(at, [1] * 9, difficulty=0)
    vault.delete_vault(isolated_data_dir)
    vault.Vault.create("another passphrase!", isolated_data_dir, fast_kdf)
    button(at, "Save this result").click().run()
    assert "vault" not in at.session_state
    assert any("locked" in e.value and "passphrase" in e.value for e in at.error)
    assert not any("Saved to your encrypted history" in s.value for s in at.success)


def test_records_are_reloaded_each_time_history_is_drawn(fast_kdf, isolated_data_dir):
    make_history(fast_kdf, isolated_data_dir)
    at = start("History")
    unlock(at)
    assert len(at.dataframe[0].value) == 1
    other = vault.Vault.open(PASSPHRASE, isolated_data_dir)
    other.add(MEASURES["phq9"].score([1] * 9, 0))
    at.run()
    assert len(at.dataframe[0].value) == 2


# --- idle auto-lock ---------------------------------------------------------------------------


def test_history_locks_itself_after_ten_idle_minutes(fast_kdf, isolated_data_dir):
    make_history(fast_kdf, isolated_data_dir)
    at = start("History")
    assert any("10 minutes" in m.value for m in at.markdown)
    unlock(at)
    CLOCK[0] += 599
    at.run()
    assert "vault" in at.session_state and at.dataframe
    CLOCK[0] += 599  # interaction at 599 s reset the timer
    at.run()
    assert "vault" in at.session_state
    CLOCK[0] += 601
    at.run()
    assert "vault" not in at.session_state
    assert not at.dataframe
    assert any("locked" in i.value and "10 minutes" in i.value for i in [*at.info, *at.warning])


def test_idle_lock_also_applies_on_other_pages(fast_kdf, isolated_data_dir):
    make_history(fast_kdf, isolated_data_dir)
    at = start("History")
    unlock(at)
    CLOCK[0] += 700
    at.sidebar.radio(key="page").set_value("Chat").run()
    assert "vault" not in at.session_state


def _can_tick(at):
    return (
        hasattr(at, "_fragment_storage") and "fragment_id" in inspect.signature(at._run).parameters
    )


def idle_tick(at):
    """What the browser does every few seconds while the history is unlocked: rerun the
    idle-watch fragment only, with no user interaction. AppTest has no timers, so this uses its
    private fragment store: tied to the Streamlit version in requirements-dev."""
    if "fragment_id" not in inspect.signature(at._run).parameters:
        pytest.skip("this Streamlit's AppTest cannot rerun a single fragment")
    ids = list(at._fragment_storage._fragments)
    assert len(ids) == 1, "exactly one idle-watch fragment while the history is unlocked"
    at._run(fragment_id=ids[0])
    assert not at.exception
    return at


def test_idle_watch_only_runs_while_the_history_is_unlocked(fast_kdf, isolated_data_dir):
    make_history(fast_kdf, isolated_data_dir)
    at = start("History")
    if not _can_tick(at):
        pytest.skip("needs AppTest fragment support")
    assert not at._fragment_storage._fragments
    unlock(at)
    assert len(at._fragment_storage._fragments) == 1


def test_history_locks_with_no_interaction_at_all(fast_kdf, isolated_data_dir):
    make_history(fast_kdf, isolated_data_dir)
    at = start("History")
    unlock(at)
    assert at.dataframe
    CLOCK[0] += 601  # no click, no typing: only the timer fires
    idle_tick(at)
    assert "vault" not in at.session_state
    assert not at.dataframe
    assert not any(b.label == "Lock" for b in at.button)
    assert any(b.label == "Unlock" for b in at.button)
    assert any("locked" in i.value and "10 minutes" in i.value for i in [*at.info, *at.warning])
    assert not at._fragment_storage._fragments  # nothing left running


def test_idle_tick_before_the_timeout_keeps_it_open(fast_kdf, isolated_data_dir):
    make_history(fast_kdf, isolated_data_dir)
    at = start("History")
    unlock(at)
    CLOCK[0] += 599
    idle_tick(at)
    assert "vault" in at.session_state and at.dataframe


def test_idle_ticks_do_not_count_as_activity(fast_kdf, isolated_data_dir):
    make_history(fast_kdf, isolated_data_dir)
    at = start("History")
    unlock(at)
    for _ in range(5):  # five ticks of 100 s: 500 s idle, still open
        CLOCK[0] += 100
        idle_tick(at)
    assert "vault" in at.session_state
    CLOCK[0] += 101  # 601 s since the last interaction, even though ticks kept coming
    idle_tick(at)
    assert "vault" not in at.session_state


def test_idle_lock_keeps_the_chat_and_other_state(fast_kdf, isolated_data_dir):
    make_history(fast_kdf, isolated_data_dir)
    at = start("Chat")
    at.chat_input[0].set_value("hello there").run()
    messages = list(at.session_state.messages)
    assert messages
    at.sidebar.radio(key="page").set_value("History").run()
    unlock(at)
    CLOCK[0] += 601
    idle_tick(at)
    assert "vault" not in at.session_state
    assert list(at.session_state.messages) == messages
    assert at.sidebar.radio(key="page").value == "History"


def test_idle_lock_on_another_page_hides_nothing_it_should_keep(fast_kdf, isolated_data_dir):
    make_history(fast_kdf, isolated_data_dir)
    at = start("History")
    unlock(at)
    at.sidebar.radio(key="page").set_value("Chat").run()
    if not _can_tick(at):
        pytest.skip("needs AppTest fragment support")
    assert len(at._fragment_storage._fragments) == 1  # still watching on every page
    CLOCK[0] += 601
    idle_tick(at)
    assert "vault" not in at.session_state


def _who5_low(at):
    at.radio(key="measure").set_value("who5").run()
    for n in range(1, 6):
        at.radio(key=f"item-who5-{n}").set_value(1)
    at.run()
    button(at, "See my result").click().run()
    assert not at.exception
    return at


def test_checkin_who5_follow_up_has_its_own_wording():
    at = _who5_low(start("Check-in"))
    text = main_text(at)
    assert "WHO-5 result: 5 out of 25 (20 out of 100), Very low wellbeing" in text
    assert any("worth following with a depression screen (PHQ-9)" in i.value for i in at.info)
    assert not any("fuller picture" in i.value for i in at.info)


def test_web_who5_and_phq9_follow_up_are_both_saved(fast_kdf, isolated_data_dir):
    at = _who5_low(start("Check-in"))
    button(at, "Take the PHQ-9 now").click().run()
    assert at.radio(key="measure").value == "phq9"
    # the WHO-5 can be saved from the form, before the PHQ-9 is finished
    assert "Save to my encrypted history" in [e.label for e in at.expander]
    finish_checkin(at, [0] * 9)
    at.text_input[0].set_value(PASSPHRASE)
    at.text_input[1].set_value(PASSPHRASE)
    assert "Save these 2 results" in [b.label for b in at.button]
    button(at, "Save these 2 results").click().run()
    assert any("Saved to your encrypted history" in s.value for s in at.success)
    records = vault.Vault.open(PASSPHRASE).records()
    assert [r["measure"] for r in records] == ["who5", "phq9"]


def test_web_who5_can_be_saved_while_the_phq9_is_unfinished(fast_kdf, isolated_data_dir):
    at = _who5_low(start("Check-in"))
    button(at, "Take the PHQ-9 now").click().run()
    at.text_input[0].set_value(PASSPHRASE)
    at.text_input[1].set_value(PASSPHRASE)
    button(at, "Save this result").click().run()
    assert [r["measure"] for r in vault.Vault.open(PASSPHRASE).records()] == ["who5"]


def test_web_history_shows_who5_percent(fast_kdf, isolated_data_dir):
    at = _who5_low(start("Check-in"))
    at.text_input[0].set_value(PASSPHRASE)
    at.text_input[1].set_value(PASSPHRASE)
    button(at, "Save this result").click().run()
    at.sidebar.radio(key="page").set_value("History").run()
    at.text_input[0].set_value(PASSPHRASE)
    button(at, "Unlock").click().run()
    assert not at.exception
    assert "20%" in str(at.dataframe[0].value.to_dict())


def _records():
    return [r["measure"] for r in vault.Vault.open(PASSPHRASE).records()]


def test_web_early_who5_save_is_not_saved_again_with_the_phq9(fast_kdf, isolated_data_dir):
    at = _who5_low(start("Check-in"))
    button(at, "Take the PHQ-9 now").click().run()
    at.text_input[0].set_value(PASSPHRASE)
    at.text_input[1].set_value(PASSPHRASE)
    button(at, "Save this result").click().run()
    assert _records() == ["who5"]
    finish_checkin(at, [0] * 9)
    labels = [b.label for b in at.button]
    assert "Save this result" in labels and "Save these 2 results" not in labels
    at.text_input[0].set_value(PASSPHRASE)
    button(at, "Save this result").click().run()
    assert _records() == ["who5", "phq9"]


def test_web_who5_saved_on_its_own_page_is_not_carried_to_the_phq9(fast_kdf, isolated_data_dir):
    at = _who5_low(start("Check-in"))
    at.text_input[0].set_value(PASSPHRASE)
    at.text_input[1].set_value(PASSPHRASE)
    button(at, "Save this result").click().run()
    button(at, "Take the PHQ-9 now").click().run()
    finish_checkin(at, [0] * 9)
    at.text_input[0].set_value(PASSPHRASE)
    button(at, "Save this result").click().run()
    assert _records() == ["who5", "phq9"]


def test_web_stale_who5_does_not_follow_another_questionnaire(fast_kdf, isolated_data_dir):
    at = _who5_low(start("Check-in"))
    button(at, "Take the PHQ-9 now").click().run()
    at.radio(key="measure").set_value("gad7").run()
    assert not any("not saved yet" in i.value for i in at.info)
    for n in range(1, 8):
        at.radio(key=f"item-gad7-{n}").set_value(0)
    at.run()
    button(at, "See my result").click().run()
    at.text_input[0].set_value(PASSPHRASE)
    at.text_input[1].set_value(PASSPHRASE)
    button(at, "Save this result").click().run()
    assert _records() == ["gad7"]


def test_web_who5_retake_does_not_carry_the_old_result(fast_kdf, isolated_data_dir):
    at = _who5_low(start("Check-in"))
    button(at, "Take the PHQ-9 now").click().run()
    at.radio(key="measure").set_value("who5").run()
    assert not any("not saved yet" in i.value for i in at.info)


@pytest.mark.parametrize("other", ["Chat", "History"])
def test_web_held_who5_survives_a_visit_to_another_page(other, fast_kdf, isolated_data_dir):
    at = _who5_low(start("Check-in"))
    button(at, "Take the PHQ-9 now").click().run()
    at.sidebar.radio(key="page").set_value(other).run()
    at.sidebar.radio(key="page").set_value("Check-in").run()
    assert not at.exception
    assert any("not saved yet" in i.value for i in at.info)
    finish_checkin(at, [0] * 9)
    at.text_input[0].set_value(PASSPHRASE)
    at.text_input[1].set_value(PASSPHRASE)
    button(at, "Save these 2 results").click().run()
    assert _records() == ["who5", "phq9"]


def test_web_notice_says_switching_drops_the_held_result():
    at = _who5_low(start("Check-in"))
    button(at, "Take the PHQ-9 now").click().run()
    assert any("Switching to another questionnaire drops it" in i.value for i in at.info)


# --- going back from the result, and the crisis rules around it -----------------------------


def crisis_boxes(at):
    return [e.value for e in at.error if "Support is available right now." in e.value]


def reminder_shown(at):
    return any(ends_with_reminder(w.value, "US") for w in at.warning)


def test_item_9_corrected_to_zero_before_submitting_keeps_the_crisis_box_and_adds_a_reminder():
    at = start("Check-in")
    answer_phq9(at, [0] * 8 + [2])
    assert len(crisis_boxes(at)) == 1
    at.radio(key="item-phq9-9").set_value(0).run()
    assert len(crisis_boxes(at)) == 1  # once shown, it stays shown
    button(at, "See my result").click().run()
    assert not at.exception
    assert any("PHQ-9 result: 0" in s.value for s in at.subheader)
    assert "Please reach out to one of them first." not in main_text(at)  # a normal result
    assert reminder_shown(at)


def test_a_plain_result_has_no_reminder():
    at = finish_checkin(start("Check-in"), [1] * 8 + [0], difficulty=0)
    assert not reminder_shown(at)
    assert not crisis_boxes(at)


def test_change_my_answers_returns_to_the_questions_with_answers_kept():
    at = finish_checkin(start("Check-in"), [1] * 9, difficulty=1)
    button(at, "Change my answers").click().run()
    assert not at.exception
    assert [at.radio(key=f"item-phq9-{n}").value for n in range(1, 10)] == [1] * 9
    assert at.radio(key="difficulty-phq9").value == 1
    assert not any("result:" in s.value for s in at.subheader)
    at.radio(key="item-phq9-1").set_value(3).run()
    button(at, "See my result").click().run()
    assert any("PHQ-9 result: 11" in s.value for s in at.subheader)  # the final answers count


def test_back_from_a_crisis_result_then_item_9_zero_still_shows_crisis_and_reminder():
    at = finish_checkin(start("Check-in"), [0] * 8 + [1], difficulty=0)
    assert len(at.error) == 2
    button(at, "Change my answers").click().run()
    assert len(crisis_boxes(at)) == 1  # the answer is still above zero
    at.radio(key="item-phq9-9").set_value(0).run()
    assert len(crisis_boxes(at)) == 1  # corrected, yet the box stays
    button(at, "See my result").click().run()
    assert any("PHQ-9 result: 0" in s.value for s in at.subheader)
    assert "Please reach out to one of them first." not in main_text(at)
    assert reminder_shown(at)


def test_back_then_item_9_positive_again_gives_the_normal_crisis_result_without_reminder():
    at = finish_checkin(start("Check-in"), [0] * 9, difficulty=None)
    button(at, "Change my answers").click().run()
    at.radio(key="item-phq9-9").set_value(2).run()
    at.radio(key="difficulty-phq9").set_value(0).run()
    button(at, "See my result").click().run()
    assert len(at.error) == 2  # top and bottom of the result
    assert "Please reach out to one of them first." in at.error[0].value
    assert "That matters whatever the total score is." in main_text(at)
    assert not reminder_shown(at)


def test_the_flag_survives_leaving_the_page_and_double_back():
    at = start("Check-in")
    answer_phq9(at, [0] * 8 + [1])
    at.radio(key="item-phq9-9").set_value(0).run()
    at.sidebar.radio(key="page").set_value("Chat").run()
    at.sidebar.radio(key="page").set_value("Check-in").run()
    assert len(crisis_boxes(at)) == 1
    button(at, "See my result").click().run()
    button(at, "Change my answers").click().run()
    button(at, "See my result").click().run()
    assert reminder_shown(at)


def test_a_new_checkin_forgets_the_crisis_flag():
    at = finish_checkin(start("Check-in"), [0] * 8 + [1], difficulty=0)
    button(at, "Start a new check-in").click().run()
    assert not crisis_boxes(at)
    answer_phq9(at, [0] * 9)
    button(at, "See my result").click().run()
    assert not reminder_shown(at)


def test_back_is_not_offered_once_the_result_is_saved(fast_kdf, isolated_data_dir):
    at = finish_checkin(start("Check-in"), [1] * 9, difficulty=0)
    assert any(b.label == "Change my answers" for b in at.button)
    at.text_input[0].set_value(PASSPHRASE)
    at.text_input[1].set_value(PASSPHRASE)
    button(at, "Save this result").click().run()
    assert not at.exception
    assert not any(b.label == "Change my answers" for b in at.button)


def test_back_goes_to_the_same_questionnaire_after_a_who5_follow_up():
    at = start("Check-in")
    at.radio(key="measure").set_value("who5").run()
    for n in range(1, 6):
        at.radio(key=f"item-who5-{n}").set_value(0)
    at.run()
    button(at, "See my result").click().run()
    button(at, "Take the PHQ-9 now").click().run()
    at = finish_checkin(at, [0] * 8 + [1], difficulty=0)
    button(at, "Change my answers").click().run()
    assert at.radio(key="measure").value == "phq9"
    assert at.radio(key="item-phq9-9").value == 1
    assert "WHO-5" in main_text(at)  # the held WHO-5 result is still held


def test_the_flag_is_per_questionnaire_so_gad7_gets_no_reminder():
    at = start("Check-in")
    answer_phq9(at, [0] * 8 + [2])
    at.radio(key="measure").set_value("gad7").run()
    assert not crisis_boxes(at)
    for n in range(1, 8):
        at.radio(key=f"item-gad7-{n}").set_value(0)
    at.run()
    button(at, "See my result").click().run()
    assert not reminder_shown(at)
    button(at, "Change my answers").click().run()
    at.radio(key="measure").set_value("phq9").run()
    assert len(crisis_boxes(at)) == 1  # PHQ-9 still remembers


def test_idle_watch_is_set_to_tick_every_few_seconds():
    assert 0 < guard.IDLE_CHECK_SECONDS <= 30
    source = app_path().read_text()
    assert "@st.fragment(run_every=guard.IDLE_CHECK_SECONDS)" in source


def test_lock_notice_shows_on_the_page_the_user_is_on(fast_kdf, isolated_data_dir):
    make_history(fast_kdf, isolated_data_dir)
    at = start("History")
    unlock(at)
    at.sidebar.radio(key="page").set_value("Chat").run()
    CLOCK[0] += 601
    idle_tick(at)
    assert any("locked" in i.value and "10 minutes" in i.value for i in at.info)


def test_watcher_stops_when_the_key_goes_away_another_way(fast_kdf, isolated_data_dir):
    make_history(fast_kdf, isolated_data_dir)
    at = start("History")
    unlock(at)
    del at.session_state["vault"]
    idle_tick(at)
    assert not at._fragment_storage._fragments


def test_real_clock_rises_with_and_without_boottime(monkeypatch):
    monkeypatch.undo()  # the autouse fake clock off
    first = guard.now()
    assert guard.now() >= first
    monkeypatch.delattr("time.CLOCK_BOOTTIME", raising=False)
    assert isinstance(guard.now(), float)
