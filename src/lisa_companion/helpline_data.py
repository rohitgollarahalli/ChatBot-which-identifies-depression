"""The checked helpline data, one entry per country.

This module imports nothing from Lisa so that ``safety`` (for the disclaimer) and
``helplines`` can both use it. The country lists in ``--help`` and in the disclaimer are
generated from ``COUNTRIES``, so a new country is one edit in code. The prose lists in
README.md and docs/ are checked by tests/test_helplines.py.

Every number below must be checked against the service's own site (or a government health
site) on the date given, and the page must be listed in ``sources``. Do not add a number that
was not verified. Hours are stated only when that page states them.
"""

from __future__ import annotations

from dataclasses import dataclass

EMERGENCY = "If you are in immediate danger, call your local emergency number."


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
    # verified 2026-12-06 on the pages in `sources`
    "NZ": Country(
        "NZ",
        "New Zealand",
        (
            "Call or text 1737 (free, 24/7) to talk with a trained counsellor",
            "Lifeline Aotearoa: call 0800 543 354 or text 4357",
            "Suicide Crisis Helpline: call 0508 828 865",
        ),
        "If someone is in immediate danger, call 111.",
        ("https://1737.org.nz/", "https://www.lifeline.org.nz/"),
    ),
    # verified 2026-12-06 on the pages in `sources`
    "DE": Country(
        "DE",
        "Germany",
        (
            "Telefonseelsorge: call 0800 111 0 111 or 0800 111 0 222, or 116 123 "
            "(free, day and night)",
        ),
        EMERGENCY,
        ("https://www.telefonseelsorge.de/",),
    ),
    # verified 2026-12-06 on the pages in `sources`
    "FR": Country(
        "FR",
        "France",
        ("Call 3114 (national suicide prevention number, free, 24/7)",),
        EMERGENCY,
        ("https://3114.fr/",),
    ),
    # verified 2026-12-06 on the pages in `sources`
    "NL": Country(
        "NL",
        "the Netherlands",
        ("113 Suicide Prevention: call 113 (free), or chat anonymously at https://www.113.nl",),
        EMERGENCY,
        ("https://www.113.nl/",),
    ),
}
