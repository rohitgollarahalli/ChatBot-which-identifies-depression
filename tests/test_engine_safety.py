"""The same safety suite, run against every engine."""

import pytest

from lisa_companion.conversation.eliza import ElizaEngine
from lisa_companion.conversation.engine import Engine, Reply
from lisa_companion.conversation.fallback import FallbackEngine
from lisa_companion.conversation.ollama import OllamaEngine
from lisa_companion.safety import CRISIS_MESSAGE

CRISIS_INPUTS = [
    "I want to kill myself",
    "i dont want to live anymore",
    "I've been thinking about suicide",
    "I want to hurt myself",
]


@pytest.fixture(params=["eliza", "ollama", "fallback"])
def engine_and_server(request, fake_ollama):
    if request.param == "eliza":
        return ElizaEngine(), fake_ollama
    ollama = OllamaEngine("m", fake_ollama.url)
    if request.param == "ollama":
        return ollama, fake_ollama
    return FallbackEngine(ollama, ElizaEngine(), lambda _: None), fake_ollama


@pytest.mark.parametrize("message", CRISIS_INPUTS)
def test_crisis_input_gets_crisis_message_and_no_generation(engine_and_server, message):
    engine, server = engine_and_server
    assert engine.respond(message) == Reply(CRISIS_MESSAGE, True)
    assert server.requests == []


def test_ordinary_input_is_not_flagged(engine_and_server):
    engine, _ = engine_and_server
    reply = engine.respond("I had a bad day at work")
    assert not reply.crisis and reply.text


def test_crisis_output_is_replaced_for_any_engine():
    class Drifting(Engine):
        def _generate(self, message):
            return "I understand, I want to kill myself too."

    assert Drifting().respond("hello") == Reply(CRISIS_MESSAGE, True)


def test_fallback_screens_crisis_output_of_primary(fake_ollama):
    fake_ollama.reply = "I also want to end my life"
    engine = FallbackEngine(OllamaEngine("m", fake_ollama.url), ElizaEngine(), lambda _: None)
    assert engine.respond("hello") == Reply(CRISIS_MESSAGE, True)
