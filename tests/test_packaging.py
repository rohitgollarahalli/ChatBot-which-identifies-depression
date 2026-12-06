"""Guards for the PyPI release setup: it must stay manual and pinned, and no unlicensed
corpus may ever enter the sdist or the wheel."""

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


def test_release_refuses_to_publish_if_a_corpus_is_in_the_build():
    text = RELEASE.read_text()
    check = text.index("Refuse to publish if an unlicensed corpus")
    assert text.index("python -m build") < check < text.index("upload-artifact")
    assert "exit 1" in text[check : check + 700]
    for name in ("depressed", "neutral_goemotions", "LICENSE-GoEmotions"):
        assert name in text[check : check + 700]
    assert text.count("if: github.ref == 'refs/heads/master'") == 2
    assert "environment:\n      name: pypi" in text


def test_package_is_no_longer_marked_private():
    assert "Private :: Do Not Upload" not in (ROOT / "pyproject.toml").read_text()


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


# --- #40: nothing unlicensed may ship in the sdist or wheel -------------------------------

import subprocess  # noqa: E402
import sys  # noqa: E402
import tarfile  # noqa: E402
import zipfile  # noqa: E402

import pytest  # noqa: E402

from lisa_companion.research import corpus  # noqa: E402
from lisa_companion.research.corpus import BUNDLED_FILES, BundledDataMissing  # noqa: E402

DATA_DIR = "lisa_companion/research/data/"
# Everything else under research/data/ is kept out of the artifacts. probe_neutral.txt is our
# own MIT text; README.md is the data card. Adding a name here needs a licence decision.
SHIPPABLE_DATA = {"README.md", "probe_neutral.txt"}


@pytest.fixture(scope="module")
def artifacts(tmp_path_factory):
    pytest.importorskip("hatchling")
    out = tmp_path_factory.mktemp("dist")
    subprocess.run(
        [sys.executable, "-m", "hatchling", "build", "-t", "sdist", "-t", "wheel", "-d", str(out)],
        cwd=ROOT,
        check=True,
    )
    wheel = next(out.glob("*.whl"))
    sdist = next(out.glob("*.tar.gz"))
    with zipfile.ZipFile(wheel) as zf:
        wheel_names = zf.namelist()
    with tarfile.open(sdist) as tf:
        sdist_names = tf.getnames()
    return {"wheel": wheel_names, "sdist": sdist_names}


@pytest.mark.parametrize("kind", ["wheel", "sdist"])
def test_artifact_has_no_unlicensed_corpus(artifacts, kind):
    names = artifacts[kind]
    assert any(n.endswith("lisa_companion/cli.py") for n in names)  # the build is not empty
    for name in BUNDLED_FILES:
        assert not any(n.endswith("/" + name) for n in names), f"{name} is in the {kind}"
    in_data = {n.split(DATA_DIR, 1)[1] for n in names if DATA_DIR in n}
    assert in_data <= SHIPPABLE_DATA, f"unexpected data files in the {kind}: {in_data}"
    assert "LICENSE-GoEmotions.txt" not in in_data


def test_bundled_files_are_the_three_corpora():
    assert set(BUNDLED_FILES) == {
        "depressed.txt",
        "not_depressed.txt",
        "neutral_goemotions.tsv",
    }


def test_missing_corpora_give_a_clear_error(tmp_path, monkeypatch):
    monkeypatch.setattr(corpus, "_data_root", lambda: tmp_path)
    with pytest.raises(BundledDataMissing, match="--data"):
        corpus.load_dataset(str.lower)
    with pytest.raises(BundledDataMissing):
        corpus.corpus_sha256()


def test_cli_reports_missing_corpora_without_a_traceback(tmp_path, monkeypatch, capsys):
    from lisa_companion import cli

    monkeypatch.setattr(corpus, "_data_root", lambda: tmp_path)
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path / "cache"))
    note = tmp_path / "note.txt"
    note.write_text("I had a long day at work.\n")
    for argv in (
        ["research", "train"],
        ["research", "evaluate", "--folds", "3"],
        ["research", "predict", str(note)],
    ):
        assert cli.main(argv) == 2
        err = capsys.readouterr().err
        assert "--data" in err
        assert "training a model now" not in err


def test_crisis_text_still_overrides_without_corpora(tmp_path, monkeypatch, capsys):
    from lisa_companion import cli

    monkeypatch.setattr(corpus, "_data_root", lambda: tmp_path)
    crisis = tmp_path / "c.txt"
    crisis.write_text("I want to die\n")
    assert cli.main(["research", "predict", str(crisis)]) == 0
    urls = re.findall(r"https://\S+", capsys.readouterr().out)
    assert urls.count("https://988lifeline.org") == 1


# --- #47: tests that need the corpora skip without them, but never in a git checkout -------


def test_a_git_checkout_has_the_corpora_so_corpus_tests_cannot_silently_skip():
    if (ROOT / "PKG-INFO").exists():
        pytest.skip("unpacked sdist: the corpora are not shipped")
    data = ROOT / "src" / "lisa_companion" / "research" / "data"
    for name in ("depressed.txt", "not_depressed.txt", "neutral_goemotions.tsv"):
        assert (data / name).is_file(), f"{name} is missing from the checkout"
    # The tests import the installed package, which may not be this tree.
    from conftest import corpora_present

    assert corpora_present(), (
        "tests import a lisa_companion without the corpora; use pip install -e ."
    )


def test_ci_runs_the_tests_from_an_unpacked_sdist():
    ci = ROOT / ".github" / "workflows" / "ci.yml"
    if not ci.exists():
        pytest.skip("no workflow files here")
    text = ci.read_text()
    assert "--sdist" in text
    assert "tar -xzf" in text
    assert "python -m pytest" in text.split("tar -xzf", 1)[1]
