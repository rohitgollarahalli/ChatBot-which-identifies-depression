import pytest

from moodcheck.helplines import COUNTRIES, crisis_message, helpline_lines
from moodcheck.safety import CRISIS_MESSAGE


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
