"""The Streamlit app, driven with Streamlit's own test harness (no browser, no network)."""

import pytest

pytest.importorskip("streamlit", reason="the web app needs the optional 'web' extra")
pytest.importorskip("pandas", reason="installed with streamlit")

from streamlit.testing.v1 import AppTest  # noqa: E402

from moodcheck import vault  # noqa: E402
from moodcheck.conversation.engine import Engine  # noqa: E402
from moodcheck.helplines import crisis_message  # noqa: E402
from moodcheck.safety import DISCLAIMER  # noqa: E402
from moodcheck.screening.flow import ITEM_CLOSING, format_results  # noqa: E402
from moodcheck.screening.guidance import guidance_for  # noqa: E402
from moodcheck.screening.measures import MEASURES  # noqa: E402
from moodcheck.web.launch import app_path  # noqa: E402

PASSPHRASE = "correct horse battery"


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
    monkeypatch.setattr("moodcheck.web.engine.build_engine", lambda s, n: (engine, None))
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


def test_country_selector_changes_helplines():
    at = start("Check-in")
    at.sidebar.selectbox(key="country").set_value("GB").run()
    assert "Samaritans" in sidebar_text(at)
    at.sidebar.selectbox(key="country").set_value("OTHER").run()
    assert "findahelpline.com" in sidebar_text(at)
    assert "Samaritans" not in sidebar_text(at)


def test_country_setting_from_launch(monkeypatch):
    monkeypatch.setenv("MOODCHECK_WEB_COUNTRY", "AU")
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


def test_chat_screens_the_engine_reply_too(monkeypatch):
    class Drifting(Engine):
        def _generate(self, message):
            return "You should kill yourself."

    monkeypatch.setattr("moodcheck.web.engine.build_engine", lambda s, n: (Drifting(), None))
    at = start()
    at.chat_input[0].set_value("Hello there").run()
    assert "kill yourself" not in main_text(at)
    assert at.error and "988" in at.error[0].value


def test_chat_does_not_render_model_markdown(spy, monkeypatch):
    class Image(Engine):
        def _generate(self, message):
            return "![x](https://example.com/p.png?q=1)"

    monkeypatch.setattr("moodcheck.web.engine.build_engine", lambda s, n: (Image(), None))
    at = start()
    at.chat_input[0].set_value("Hello there").run()
    assert "![x](https://example.com/p.png?q=1)" in [t.value for t in at.text]
    assert not any("example.com" in m.value for m in at.markdown)


def test_chat_falls_back_to_eliza_when_the_ollama_address_is_refused(monkeypatch):
    monkeypatch.setenv("MOODCHECK_WEB_ENGINE", "ollama")
    monkeypatch.setenv("MOODCHECK_WEB_OLLAMA_URL", "http://example.com:11434")
    at = start()
    assert at.warning and "built-in engine" in at.warning[0].value
    at.chat_input[0].set_value("I am tired today.").run()
    assert not at.exception
    assert len([t for t in at.text if t.value]) >= 3


def test_chat_with_local_ollama_uses_it_and_says_so(monkeypatch, fake_ollama):
    monkeypatch.setenv("MOODCHECK_WEB_ENGINE", "ollama")
    monkeypatch.setenv("MOODCHECK_WEB_OLLAMA_URL", fake_ollama.url)
    at = start()
    assert any("only to the Ollama server on this computer" in i.value for i in at.info)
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
    assert any("PHQ-9: 8" in m.value and "16" in m.value for m in at.markdown)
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
    assert any("Not deleted" in e.value for e in at.error)
    assert vault.Vault.exists()

    at.text_input(key="delete-confirm").set_value("DELETE")
    button(at, "Delete my history").click().run()
    assert any("Deleted." in s.value for s in at.success)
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
