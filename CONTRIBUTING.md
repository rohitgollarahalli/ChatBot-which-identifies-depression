# Contributing

Thanks for helping out. Lisa is a small local check-in companion, not a medical
tool, so changes that touch crisis handling get extra care (see below).

## Development setup

You need Python 3.10 or newer and git.

```bash
git clone https://github.com/rohitgollarahalli/lisa.git
cd lisa
python3 -m venv .venv
. .venv/bin/activate
pip install -r requirements-dev.txt   # installs Lisa in editable mode (with the web extra) plus dev tools
lisa --help                           # check that it works
```

Try it with `lisa chat`. To run ruff on every commit, install the hooks (optional):

```bash
pre-commit install
```

## Checks

Run these before opening a PR. CI runs the same four commands, plus CodeQL, dependency review, `pip-audit`, `actionlint` and secret scanning (these run in CI only).

```bash
ruff check .             # lint
ruff format --check .    # formatting (use `ruff format .` to fix)
mypy                     # type check
pytest -q                # tests
```

To run one test file or test, for example `pytest tests/test_safety.py -q` or
`pytest -q -k phq9`.

## Where things are

Code lives in `src/lisa_companion/`:

- `conversation/`: engines and the chat loop
- `screening/`: the questionnaires, scoring and the check-in flow
- `safety.py`, `helplines.py`: the crisis screen and the country helplines
- `vault.py`, `history.py`, `safety_plan.py`, `report.py`: the encrypted history, safety plan and report
- `breathe.py`: breathing and grounding exercises
- `remind.py`: the opt-in check-in reminder (`lisa remind`)
- `research/`: corpora, preprocessing, classifier, saved models
- `web/`: the local Streamlit app
- `storage.py` and `cli.py`: transcript saving and the `lisa` command

Documentation is in [`docs/`](docs/). A new engine implements `Engine._generate`; never
define `respond`, which runs the crisis screen first.

## Commits and pull requests

- Use [Conventional Commits](https://www.conventionalcommits.org/) (`feat:`, `fix:`,
  `docs:`, `chore:`, `build:`, `test:`, `refactor:`).
- Open pull requests against `master`, from a topic branch.
- Open an issue first if there isn't one (a short one is fine), and say `Fixes #N` in the PR.
- Fill in the PR template and keep PRs focused.
- Update `CHANGELOG.md` under `[Unreleased]` for user-visible changes, and the docs if a command or option changes.

## Safety-related changes

Anything that touches crisis detection (`src/lisa_companion/safety.py`) or how the bot responds to
crisis language must add or update tests in `tests/test_safety.py`, including
phrasings that should and should not trigger the screen.

## Publishing to PyPI

Not done yet. Two things stand in the way, and both are the owner's call:

1. **The corpora.** The wheel bundles research-mode training text with no licence (Reddit
   posts, a HappyDB slice; see `src/lisa_companion/research/data/README.md`). That is why
   `pyproject.toml` carries the `Private :: Do Not Upload` classifier: PyPI rejects such uploads and
   `release.yml` refuses to build with it. Before publishing, either leave those files out of
   the wheel (and make research mode fetch or accept user data) or get permission to
   redistribute them, then remove the classifier.
2. **A PyPI trusted publisher.** On pypi.org, add a pending publisher for project
   `lisa-companion`: owner `rohitgollarahalli`, repository `lisa`, workflow `release.yml`,
   environment `pypi`. In GitHub, create an environment named `pypi` (add a required reviewer and restrict deployment to the `master` branch; the workflow also refuses other branches). The pending publisher only reserves the project name once the first publish succeeds.
   No API token is needed. Then run the "Release to PyPI" workflow by hand.

## Reporting problems

Use the [issue forms](https://github.com/rohitgollarahalli/lisa/issues/new/choose). If the
crisis screen misses something or a helpline is wrong, use the "Safety gap" form. For
security problems, see [SECURITY.md](SECURITY.md) and do not open a public issue. Please
leave personal details and real conversations out of issues.

## Conduct

By participating you agree to the [Code of Conduct](CODE_OF_CONDUCT.md).
