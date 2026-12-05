"""``moodcheck web``: start the Streamlit app on this computer only."""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
from dataclasses import replace
from pathlib import Path

from moodcheck.web.settings import PREFIX, Settings

HOST = "127.0.0.1"  # fixed on purpose: there is no option to listen on other addresses
INSTALL_HINT = "the web app needs Streamlit. Install it with: pip install 'moodcheck[web]'"


def app_path() -> Path:
    # Alone in its folder: Streamlit puts the script's folder on sys.path, so no other module may
    # sit next to it where it could shadow a library.
    return Path(__file__).parent / "streamlit_app" / "app.py"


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
        # Keep Streamlit's own cross-origin protection on, whatever a config file says.
        "--server.enableCORS",
        "true",
        # Error pages show a generic message, not tracebacks that could quote what you typed.
        "--client.showErrorDetails",
        "none",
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
    settings = replace(settings, port=port)
    env = {
        k: v
        for k, v in os.environ.items()
        # Streamlit reads STREAMLIT_* as configuration; stale MOODCHECK_WEB_* would leak in
        # settings this launch did not choose.
        if not k.startswith(("STREAMLIT_", PREFIX))
    }
    env.update(settings.to_env())
    try:
        # A new empty directory as the working directory, so a ``.streamlit/config.toml`` (or a
        # module such as ``streamlit.py``) in the folder you ran this from is not picked up.
        with tempfile.TemporaryDirectory(prefix="moodcheck-web-") as neutral:
            command = streamlit_command(port)
            return subprocess.run(command, env=env, cwd=neutral, check=False).returncode
    except KeyboardInterrupt:
        return 0
