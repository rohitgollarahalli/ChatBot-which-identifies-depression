"""Checks the web app makes on every run. No Streamlit at import time, so they are easy to test.

* The Host header check: a web page on another site can make the browser send requests to
  127.0.0.1 ("DNS rebinding"). Those requests carry the other site's name in the Host
  header, so the app answers only when the name is one of this computer's own.
* The idle timer for the unlocked history.
"""

from __future__ import annotations

import time

IDLE_LOCK_SECONDS = 600  # 10 minutes without interaction forgets the unlocked history
IDLE_CHECK_SECONDS = 15  # how often the open page checks the clock
_LOCAL_NAMES = ("127.0.0.1", "localhost", "[::1]")


def host_allowed(host: str | None, port: int) -> bool:
    """True only for ``127.0.0.1:PORT``, ``localhost:PORT`` or ``[::1]:PORT``."""
    if not host:
        return False
    return host.lower() in {f"{name}:{port}" for name in _LOCAL_NAMES}


def request_host() -> str | None:
    """The Host header of the browser's request (``st.context.headers``), or None."""
    import streamlit as st

    try:
        return st.context.headers.get("Host")
    except Exception:  # no session, e.g. a bare script run: treated as "not local"
        return None


def now() -> float:
    """Seconds on a clock that keeps counting while the computer sleeps where the system
    offers one (Linux), so a long sleep counts as idle time; elsewhere the monotonic clock."""
    boot = getattr(time, "CLOCK_BOOTTIME", None)
    return time.clock_gettime(boot) if boot is not None else time.monotonic()


def is_idle(last_active: float, current: float) -> bool:
    return current - last_active > IDLE_LOCK_SECONDS
