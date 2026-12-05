import pytest

from lisa_companion.helplines import (
    COUNTRIES,
    crisis_message,
    crisis_reminder,
    helpline_lines,
    normalize_country,
)
from lisa_companion.safety import CRISIS_MESSAGE, CRISIS_REMINDER


def test_none_is_exactly_the_existing_message():
    assert crisis_message(None) == CRISIS_MESSAGE
    assert crisis_message() == CRISIS_MESSAGE


@pytest.mark.parametrize(
    ("code", "needle"),
    [
        ("US", "988"),
        ("CA", "9-8-8"),
        ("GB", "116 123"),
        ("IE", "116 123"),
        ("AU", "13 11 14"),
        ("IN", "14416"),
    ],
)
def test_country_message_has_its_helpline_and_the_universal_lines(code, needle):
    message = crisis_message(code)
    assert needle in message
    assert "https://findahelpline.com" in message
    assert (
        "local emergency number" in message
        or "911" in message
        or "999" in message
        or "000" in message
    )


def test_every_country_includes_findahelpline_and_a_source():
    for code, country in COUNTRIES.items():
        lines = "\n".join(helpline_lines(code))
        assert "https://findahelpline.com" in lines
        assert country.sources


def test_country_code_is_case_and_space_insensitive():
    assert crisis_message(" gb ") == crisis_message("GB")


@pytest.mark.parametrize("code", ["ZZ", "", "Atlantis", "  "])
def test_unknown_country_is_generic_not_an_error(code):
    message = crisis_message(code)
    assert "https://findahelpline.com" in message
    assert "local emergency number" in message
    assert "988" not in message


def test_helpline_lines_without_country_mention_988_and_findahelpline():
    text = "\n".join(helpline_lines(None))
    assert (
        "988" in text and "https://findahelpline.com" in text and "local emergency number" in text
    )


def test_crisis_message_default_closing_and_custom_closing():
    assert crisis_message(None) == CRISIS_MESSAGE
    assert "I'm still here if you want to keep typing." in crisis_message("AU")
    custom = crisis_message("AU", closing="Stop any time by typing q.")
    assert custom.endswith("Stop any time by typing q.")
    assert "keep typing" not in custom
    generic = crisis_message(None, closing="Stop any time by typing q.")
    assert generic.endswith("Stop any time by typing q.")
    assert "988" in generic and "keep typing" not in generic


def test_crisis_reminder():
    assert crisis_reminder(None) == CRISIS_REMINDER
    assert "13 11 14" in crisis_reminder("au")
    assert "988" not in crisis_reminder("AU")
    unknown = crisis_reminder("ZZ")
    assert "https://findahelpline.com" in unknown and "local emergency number" in unknown
    assert "988" not in unknown


def test_uk_is_an_alias_for_gb():
    assert crisis_message("UK") == crisis_message("GB")
    assert "116 123" in "\n".join(helpline_lines("uk"))


@pytest.mark.parametrize(
    ("raw", "expected"),
    [(None, None), ("", None), ("   ", None), ("uk", "GB"), (" au ", "AU"), ("zz", "ZZ")],
)
def test_normalize_country(raw, expected):
    assert normalize_country(raw) == expected
