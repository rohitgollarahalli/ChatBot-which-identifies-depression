"""Use one engine, and fall back to another when it is unavailable."""

from __future__ import annotations

import time
from collections.abc import Callable

from lisa_companion.conversation.engine import Engine, EngineUnavailable

FALLBACK_NOTICE = (
    "The local model isn't available ({reason}), so I'm using the simple built-in engine."
)
RECOVERED_NOTICE = "The local model is answering again."
RETRY_AFTER = 30.0


class FallbackEngine(Engine):
    """Ask ``primary``; if it raises ``EngineUnavailable``, answer with ``fallback``.

    The user is told on every switch (to the fallback, with the short reason, and
    back to the primary). After a failure the primary is not tried again for
    ``retry_after`` seconds, so each message does not wait for a timeout; after
    that a server that started later is picked up. The reason is never user text.
    """

    def __init__(
        self,
        primary: Engine,
        fallback: Engine,
        notify: Callable[[str], None] = print,
        *,
        retry_after: float = RETRY_AFTER,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._primary = primary
        self._fallback = fallback
        self._notify = notify
        self._retry_after = retry_after
        self._clock = clock
        self._failed_at: float | None = None
        self._using_fallback = False

    def _generate(self, message: str) -> str:
        # Call the inner _generate, not respond: this engine's own respond()
        # already screened the message and will screen the reply.
        if self._failed_at is not None and self._clock() - self._failed_at < self._retry_after:
            return self._fallback._generate(message)
        try:
            text = self._primary._generate(message)
        except EngineUnavailable as exc:
            self._failed_at = self._clock()
            if not self._using_fallback:
                self._using_fallback = True
                self._notify(FALLBACK_NOTICE.format(reason=str(exc) or "unknown reason"))
            return self._fallback._generate(message)
        self._failed_at = None
        if self._using_fallback:
            self._using_fallback = False
            self._notify(RECOVERED_NOTICE)
        return text
