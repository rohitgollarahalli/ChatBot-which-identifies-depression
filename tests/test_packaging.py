"""Guards for the PyPI release setup: it must stay manual, pinned and unable to run while
the package is marked private."""

import re
from importlib.metadata import metadata
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RELEASE = ROOT / ".github" / "workflows" / "release.yml"


def test_release_workflow_is_manual_only():
    text = RELEASE.read_text()
    assert re.search(r"^on:\n  workflow_dispatch:\n\npermissions:", text, re.M)
    for trigger in ("push:", "release:", "pull_request", "schedule:"):
        assert trigger not in text.split("jobs:")[0].replace("# ", "")


def test_release_actions_are_pinned_to_a_sha():
    uses = re.findall(r"uses:\s*(\S+)", RELEASE.read_text())
    assert uses
    for ref in uses:
        assert re.fullmatch(r"[\w./-]+@[0-9a-f]{40}", ref), ref


def test_only_the_publish_job_gets_the_oidc_token():
    text = RELEASE.read_text()
    assert text.count("id-token: write") == 1
    assert text.index("id-token: write") > text.index("  publish:")


def test_release_refuses_to_build_while_the_package_is_private():
    assert "Private :: Do Not Upload" in RELEASE.read_text()


def test_installed_metadata_is_complete():
    meta = metadata("lisa-companion")
    assert meta["Name"] == "lisa-companion"
    assert meta["License-Expression"] == "MIT"
    urls = {u.split(",")[0].strip() for u in meta.get_all("Project-URL") or []}
    assert {"Homepage", "Issues", "Changelog"} <= urls
    assert meta["Requires-Python"] == ">=3.10"
    assert meta.get_all("Classifier")
