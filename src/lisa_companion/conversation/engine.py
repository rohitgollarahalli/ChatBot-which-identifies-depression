"""The engine interface.

Every engine gets the crisis screen for free: ``Engine.respond`` runs
``is_crisis`` on the message first and never reaches the engine when it fires.
It also screens the generated reply, so a model that drifts into self-harm
language is replaced by the crisis message too. ``respond`` is
final: a subclass that defines it, or inherits another one from a mixin, is
rejected. The chat loop also screens each message itself before calling the
engine. Engines implement ``_generate`` only.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any, final

from lisa_companion.safety import CRISIS_MESSAGE, MEDICATION_REPLY, is_crisis, unsafe_reply


@dataclass(frozen=True)
class Reply:
    """A reply to one user message; ``crisis`` is True for the crisis message."""

    text: str
    crisis: bool = False


class EngineUnavailable(Exception):
    """An engine cannot answer right now (for example, a local model server is down).

    The message is a short reason and never contains conversation text.
    """


class Engine(ABC):
    def __init_subclass__(cls, **kwargs: Any) -> None:
        super().__init_subclass__(**kwargs)
        if cls.respond is not Engine.respond:
            raise TypeError(
                f"{cls.__name__} must not define or inherit another respond(): "
                "implement _generate() instead, so the crisis screen always runs."
            )

    @final
    def respond(self, message: str) -> Reply:
        # Never reflect suicide or self-harm language back as a question.
        if is_crisis(message):
            return Reply(CRISIS_MESSAGE, crisis=True)
        text = self._generate(message)
        # Screen what we are about to show as well: a language model can produce
        # text about self-harm that no input screen could predict.
        kind = unsafe_reply(text)
        if kind == "crisis":
            return Reply(CRISIS_MESSAGE, crisis=True)
        if kind == "medication":
            return Reply(MEDICATION_REPLY)
        return Reply(text)

    @abstractmethod
    def _generate(self, message: str) -> str:
        """Return the reply to a message that already passed the crisis screen."""
