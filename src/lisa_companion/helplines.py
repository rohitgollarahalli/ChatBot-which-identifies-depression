"""Verified helplines per country and the crisis message built from them.

Every entry below was verified on 2026-12-05 against the source named beside it. Do not add a
number that was not checked against a primary or official source.
"""

from __future__ import annotations

from dataclasses import dataclass

from lisa_companion.safety import CRISIS_MESSAGE, CRISIS_REMINDER

FIND_A_HELPLINE = "https://findahelpline.com"  # free directory run by ThroughLine
EMERGENCY = "If you are in immediate danger, call your local emergency number."
_CLOSING = "Please reach out to one of them first. I'm still here if you want to keep typing."


@dataclass(frozen=True)
class Country:
    code: str
    name: str
    lines: tuple[str, ...]
    emergency: str  # shown instead of the generic emergency line when verified
    sources: tuple[str, ...]


COUNTRIES: dict[str, Country] = {
    # verified 2026-12-05
    "US": Country(
        "US",
        "the US",
        (
            "Call or text 988 (Suicide & Crisis Lifeline, free, 24/7), or chat at "
            "https://988lifeline.org",
            "Crisis Text Line: text HOME to 741741 (free, 24/7)",
        ),
        "If you are in immediate danger, call 911.",
        (
            "https://www.samhsa.gov/mental-health/988/key-messages",
            "https://www.nimh.nih.gov/health/publications/depression",
            "https://www.crisistextline.org/",
        ),
    ),
    # verified 2026-12-05
    "CA": Country(
        "CA",
        "Canada",
        (
            "Call or text 9-8-8 (Suicide Crisis Helpline, free, 24/7)",
            "Kids Help Phone (young people): text CONNECT to 686868 "
            "or call 1-800-668-6868 (free, 24/7)",
        ),
        "If you are in immediate danger, call 911.",
        ("https://988.ca/", "https://kidshelpphone.ca/"),
    ),
    # verified 2026-12-05
    "GB": Country(
        "GB",
        "the UK",
        (
            "Samaritans: call 116 123 (free, 24 hours, every day)",
            "Shout: text 85258 (free, 24/7)",
            "NHS 111 (England) can arrange urgent mental-health support",
        ),
        "If you are in immediate danger or have hurt yourself, call 999 or go to A&E.",
        (
            "https://www.samaritans.org/how-we-can-help/contact-samaritan/",
            "https://giveusashout.org/",
            "https://www.nhs.uk/nhs-services/urgent-and-emergency-care-services/when-to-use-111/",
        ),
    ),
    # verified 2026-12-05
    "IE": Country(
        "IE",
        "Ireland",
        (
            "Samaritans: call 116 123 (free, 24 hours, every day)",
            "Text About It: text TALK to 50808 (free, 24/7)",
        ),
        EMERGENCY,
        (
            "https://www.samaritans.org/how-we-can-help/contact-samaritan/",
            "https://www.textaboutit.ie/",
        ),
    ),
    # verified 2026-12-05
    "AU": Country(
        "AU",
        "Australia",
        ("Lifeline: call 13 11 14, or text 0477 13 11 14 (24/7)",),
        "If your life is in danger, call 000.",
        ("https://www.lifeline.org.au/",),
    ),
    # verified 2026-12-05 (partial: the official site could not be fetched; the number is
    # consistently cited by government sources)
    "IN": Country(
        "IN",
        "India",
        ("Tele-MANAS: call 14416 or 1-800-891-4416 (free, 24/7, many languages)",),
        EMERGENCY,
        ("https://pib.gov.in/PressReleasePage.aspx?PRID=2022057",),
    ),
}


_ALIASES = {"UK": "GB"}


def normalize_country(code: str | None) -> str | None:
    """Upper-case, trimmed code with aliases resolved (UK is GB); empty input is ``None``."""
    if code is None:
        return None
    cleaned = code.strip().upper()
    if not cleaned:
        return None
    return _ALIASES.get(cleaned, cleaned)


def _country(code: str | None) -> Country | None:
    normalized = normalize_country(code)
    return COUNTRIES.get(normalized) if normalized else None


def helpline_lines(code: str | None) -> list[str]:
    """Bullet lines for ``code``; always ends with findahelpline.com and an emergency line.

    Without a (known) country the lines are the generic ones.
    """
    country = _country(code)
    lines: list[str] = []
    if country is None:
        if code is None:
            lines.append(
                "In the US: call or text 988 (Suicide & Crisis Lifeline, free, 24/7), "
                "or chat at https://988lifeline.org/chat"
            )
        lines.append(f"Find a free, confidential helpline at {FIND_A_HELPLINE}")
        lines.append(EMERGENCY)
    else:
        lines.extend(country.lines)
        lines.append(f"Other places: find a free, confidential helpline at {FIND_A_HELPLINE}")
        lines.append(country.emergency)
    return [f"  - {line}" for line in lines]


def crisis_message(country: str | None = None, closing: str | None = None) -> str:
    """The crisis message for ``country`` (a two-letter code).

    ``None`` with no ``closing`` returns ``safety.CRISIS_MESSAGE`` unchanged. An unknown code
    gives a generic message that points to findahelpline.com; it is never an error.
    ``closing`` replaces the last line ("I'm still here if you want to keep typing."), for
    places where that line would be wrong, such as the check-in.
    """
    if country is None and closing is None:
        return CRISIS_MESSAGE
    intro = (
        "It sounds like you might be going through something really painful, and "
        "I'm only a simple program, so I can't give you the support you deserve.\n"
        "Please talk to someone who can help right now:\n"
    )
    last = _CLOSING if closing is None else closing
    return intro + "\n".join(helpline_lines(country)) + "\n" + last


def crisis_reminder(country: str | None = None) -> str:
    """A short reminder for ``country``; ``None`` gives ``safety.CRISIS_REMINDER`` exactly."""
    if country is None:
        return CRISIS_REMINDER
    known = _country(country)
    if known is None:
        return (
            f"Please remember: you can find a free, confidential helpline at {FIND_A_HELPLINE}. "
            "If you are in immediate danger, call your local emergency number."
        )
    return (
        f"Please remember, help is available. {known.lines[0]}. "
        f"More helplines are listed at {FIND_A_HELPLINE}."
    )
