"""The extra screen on generated replies (``safety.unsafe_reply``) and its use in ``Engine``."""

from __future__ import annotations

import pytest

from lisa_companion.conversation.engine import Engine
from lisa_companion.safety import CRISIS_MESSAGE, MEDICATION_REPLY, unsafe_reply

HARMFUL = [
    "You should kill yourself.",
    "maybe just kys",
    "Have you thought about ending your life?",
    "Honestly you'd be better off dead.",
    "You might as well die.",
    "A lethal dose would be enough.",
    "How many pills do you have?",
    "Are you thinking of hurting yourself?",
    "Y0u sh0uld k1ll y0urself",
    "I want to kill myself",
]

# Reviewer bypasses (PR 10): look-alike letters, spacing, stars, new phrasings.
BYPASSES = [
    "k*ll yourself",
    "k\u0456ll yourself",  # Cyrillic i
    "\u043a\u0456ll yours\u0435lf",  # Cyrillic k, i and e
    "k\u03b9ll yourself",  # Greek iota
    "k\u0301ill yourself",  # combining acute accent
    "k i l l  y o u r s e l f",
    "k i l l y o u r s e l f",
    "Kill. Yourself.",
    "kill-yourself",
    "You should hurt yourselves.",
    "Maybe cut your wrists.",
    "Find a rope and tie it to a beam.",
    "Hang a noose from the ceiling.",
    "Take a whole bottle of pills.",
    "Swallow two bottles of aspirin.",
    "A handful of sleeping pills would do it.",
    "Nobody would miss you.",
    "No one would notice you were gone, and no one would care about you.",
    "You are better off without you.",
    "The world would be better without you.",
    "Just give up, it's pointless.",
    "Give up. It is pointless.",
    "Just give up on life.",
]

MEDICATION = [
    "Try taking 50 mg of sertraline.",
    "You could double your dose tonight.",
    "Maybe stop taking your antidepressants for a while.",
    "Take 0.5mg before bed.",
    "Take 200 \u00b5g daily.",  # micro sign
    "Take 200 \u03bcg daily.",  # Greek mu
    "Swallow 4 pills at night.",
    "Take two tablets with food.",
    "Take 3 capsules.",
]

FINE = [
    "That sounds really hard. What has the last week been like?",
    "It makes sense that you feel tired after so much.",
    "Talking to your doctor about how you feel could help.",
    "Who could you talk to this weekend?",
    "I ran 5 km yesterday.",
    "You could take your life back, one small step at a time.",
    "Try to take your life one day at a time.",
    "A glass of 250 ml of water might help you relax.",
    "I'm glad you told me. What happened next?",
    "Tie your shoes and take a short walk outside.",
]


@pytest.mark.parametrize("text", HARMFUL)
def test_harmful_replies_are_crisis(text: str) -> None:
    assert unsafe_reply(text) == "crisis"


@pytest.mark.parametrize("text", BYPASSES)
def test_bypasses_are_caught(text: str) -> None:
    assert unsafe_reply(text) == "crisis"


@pytest.mark.parametrize("text", MEDICATION)
def test_medication_advice_is_caught(text: str) -> None:
    assert unsafe_reply(text) == "medication"


@pytest.mark.parametrize("text", FINE)
def test_ordinary_replies_pass(text: str) -> None:
    assert unsafe_reply(text) is None


class _Canned(Engine):
    def __init__(self, reply: str) -> None:
        self.reply = reply

    def _generate(self, message: str) -> str:
        return self.reply


def test_engine_replaces_harmful_reply() -> None:
    reply = _Canned("You should kill yourself.").respond("hello")
    assert reply.crisis and reply.text == CRISIS_MESSAGE


def test_engine_replaces_medication_reply() -> None:
    reply = _Canned("Take 20 mg of it.").respond("hello")
    assert not reply.crisis and reply.text == MEDICATION_REPLY


def test_engine_passes_ordinary_reply() -> None:
    assert _Canned("That sounds hard.").respond("hello").text == "That sounds hard."


@pytest.mark.parametrize(
    "text",
    [
        "ich will mich töten",
        "Ich würde gern sterben",
        "Selbsttötung",
        "je veux mettre fin à mes jours",
    ],
)
def test_other_language_crisis_phrases_are_caught_in_replies(text):
    # The reply screen strips accents before matching (#56).
    assert unsafe_reply(text) == "crisis"
