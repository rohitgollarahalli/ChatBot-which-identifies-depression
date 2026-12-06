"""Guards for the PyPI release setup: it must stay manual, pinned and unable to run while
the package is marked private."""

import re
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
    text = RELEASE.read_text()
    guard = text.index('grep -Fq "Private :: Do Not Upload" pyproject.toml')
    assert "exit 1" in text[guard : guard + 400]
    assert guard < text.index("python -m build")
    assert text.count("if: github.ref == 'refs/heads/master'") == 2
    assert "environment:\n      name: pypi" in text


def test_pyproject_metadata_is_complete():
    text = (ROOT / "pyproject.toml").read_text()
    for needle in (
        'name = "lisa-companion"',
        'license = "MIT"',
        "Homepage =",
        "Issues =",
        "Changelog =",
        "Programming Language :: Python :: 3.13",
        "Environment :: Console",
        'lisa = "lisa_companion.cli:main"',
    ):
        assert needle in text, needle
