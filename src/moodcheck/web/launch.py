"""``moodcheck web``: start the Streamlit app on this computer only."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

from moodcheck.web.settings import Settings

HOST = "127.0.0.1"  # fixed on purpose: there is no option to listen on other addresses
INSTALL_HINT = "the web app needs Streamlit. Install it with: pip install 'moodcheck[web]'"


def app_path() -> Path:
    return Path(__file__).with_name("app.py")


def streamlit_command(port: int) -> list[str]:
    """The ``streamlit run`` command line. An args list, never a shell string."""
    return [
        sys.executable,
        "-m",
        "streamlit",
        "run",
        str(app_path()),
        "--server.address",
        HOST,
        "--server.port",
        str(port),
        "--server.headless",
        "true",
        "--browser.gatherUsageStats",
        "false",
        "--server.enableXsrfProtection",
        "true",
        "--server.maxUploadSize",
        "1",
        "--global.developmentMode",
        "false",
        # Hide Streamlit's "Deploy" button: it offers to publish the app to a cloud
        # service, which must never be one click away in a local mental-health tool.
        "--client.toolbarMode",
        "minimal",
    ]


def streamlit_available() -> bool:
    try:
        import streamlit  # noqa: F401
    except ImportError:
        return False
    return True


def run(port: int, settings: Settings) -> int:
    if not streamlit_available():
        print(f"moodcheck: {INSTALL_HINT}", file=sys.stderr)
        return 2
    print(f"moodcheck web: open http://{HOST}:{port} in your browser (Ctrl-C to stop).")
    print("It listens on this computer only. Nothing is saved unless you choose to save.")
    env = {**os.environ, **settings.to_env()}
    try:
        return subprocess.run(streamlit_command(port), env=env, check=False).returncode
    except KeyboardInterrupt:
        return 0
