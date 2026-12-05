"""Build the chat engine for the web app (no Streamlit here, so it is easy to test)."""

from __future__ import annotations

from collections.abc import Callable

from lisa_companion.conversation.eliza import ElizaEngine
from lisa_companion.conversation.engine import Engine
from lisa_companion.web.settings import Settings


class EngineSetupError(Exception):
    """The chosen engine cannot be set up; the message says why and holds no user text."""


def build_engine(settings: Settings, notify: Callable[[str], None]) -> tuple[Engine, str | None]:
    """The engine for ``settings`` and an optional notice about the model being used.

    ELIZA is always the fallback for a language model that is not answering. ``notify`` is
    called when the engine switches between them.
    """
    eliza = ElizaEngine()
    if settings.engine != "ollama":
        return eliza, None
    from lisa_companion.conversation.fallback import FallbackEngine
    from lisa_companion.conversation.ollama import EndpointError, OllamaEngine, display_url

    try:
        ollama = OllamaEngine(
            settings.llm_model, settings.ollama_url, allow_remote=settings.allow_remote_llm
        )
    except (EndpointError, ValueError) as exc:
        raise EngineSetupError(str(exc)) from exc
    if ollama.is_local:
        note = (
            f"Using the local model {ollama.model!r}. Your messages go only to the Ollama "
            "server on this computer. The model can still say wrong or unhelpful things."
        )
    else:
        shown = display_url(settings.ollama_url)
        note = f"WARNING: your messages will be sent to {shown}, which is not this computer."
    return FallbackEngine(ollama, eliza, notify), note
