# Lisa

[![CI](https://github.com/rohitgollarahalli/lisa/actions/workflows/ci.yml/badge.svg)](https://github.com/rohitgollarahalli/lisa/actions/workflows/ci.yml)
[![Python](https://img.shields.io/badge/python-3.10%2B-blue.svg)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

**Lisa is a private check-in that helps you assess your mental health, on your own
computer.** You can talk to it, or answer a short questionnaire doctors use (PHQ-9 or
PHQ-2 for depression, GAD-7 for anxiety, WHO-5 for wellbeing). You get a score and plain-language next steps.

- **It is a screening aid, not a diagnosis.** Only a doctor or mental-health professional
  can tell you what is going on.
- **It is for you** if you want to put your feelings into words, or bring a concrete
  score to an appointment.
- **It stays on your computer.** No account, no telemetry, and nothing is saved unless you
  ask. Lisa is named after ELIZA, the 1966 chat program its built-in engine is based on.

![A terminal session: lisa chat shows that Lisa is a program, not a person; then lisa checkin --measure gad7 asks seven questions and shows a score of 7 out of 21 (Mild), "a screening score, not a diagnosis", next steps and helplines.](https://raw.githubusercontent.com/rohitgollarahalli/lisa/master/docs/demo/lisa-demo.gif)

<sub>A real session, recorded by [`docs/demo/record_demo.py`](docs/demo/record_demo.py). The
answers are made up for the demo; it uses a GAD-7 check-in and shows no PHQ-9 or crisis-screen content.</sub>

> **If you are struggling right now:** in the US, call or text **988** (Suicide &
> Crisis Lifeline, free, 24/7). In Canada, the UK, Ireland, Australia, India, New Zealand, Germany, France and the Netherlands,
> `lisa helplines --country CC` lists the helplines Lisa has checked for your country.
> Anywhere else, find a free helpline at https://findahelpline.com. If you are in
> immediate danger, call your local emergency number. Lisa is not a crisis service.

## What Lisa is, and is not

Lisa **is**:

- a program. It is not a person, and it says so every time you start a chat.
- a way to put your feelings into words, and to get a score from a questionnaire that
  doctors really use, so you have something concrete to take to a professional;
- local and open source: no account, no telemetry, nothing saved unless you ask.

Lisa **is not**:

- a clinician, a therapist or a medical device. It cannot diagnose depression, anxiety or
  anything else. A questionnaire score is a screening result, not a diagnosis;
- a crisis service. Its safety screen is a keyword check: it catches clearly worded crisis
  language, mostly in English, and misses indirect statements;
- a dataset. The research mode's training text is third-party writing without a licence
  (see [Licence and data](#licence-and-data)).

## Quick start

You need Python 3.10 or newer. Lisa is not on PyPI yet (see
[Publishing to PyPI](CONTRIBUTING.md#publishing-to-pypi)), so install it straight from GitHub.
With [pipx](https://pipx.pypa.io/) (it puts `lisa` on your PATH in its own environment, and
needs git installed):

```bash
pipx install git+https://github.com/rohitgollarahalli/lisa
```

That installs the latest `master`. For the tagged release, add `@v0.2.0` to the URL.

Lisa needs scikit-learn and NLTK, so expect about 200 MB on disk. To upgrade later, run
`pipx upgrade lisa-companion`; to remove it, `pipx uninstall lisa-companion`. Without pipx,
install from a clone:

```bash
git clone https://github.com/rohitgollarahalli/lisa.git
cd lisa
python3 -m venv .venv && . .venv/bin/activate
pip install .
```

Then try it:

```bash
lisa checkin     # your first check-in: nine PHQ-9 questions, then your score. Saves nothing.
lisa chat        # or just talk; type good-bye to finish. Saves nothing.
lisa --help      # everything else
```

Type `q` at any question to leave a check-in. Without `--save`, nothing is written to disk.

Set your country once so every command shows local helplines, for example
`export LISA_COUNTRY=GB` in your shell profile. `--country CC` still wins for a single run.
See [Country default](docs/checkin.md#country-default-lisa_country).

This is how a chat starts (real output of `lisa chat`, shortened):

```text
Hi, I'm Lisa.
Lisa is a self-help program, not a person and not a medical device. It cannot diagnose
depression or any other condition. [...] 

Please answer in full sentences rather than one or two words.
Nothing you type is saved.
When you'd like to finish, just type 'good-bye'.

Hello. How are you feeling today?
```

<!-- TODO: add screenshots of `lisa web` once they can be captured from a real run
     (no mock-ups). -->

## Features

| Command | What it does | More |
| --- | --- | --- |
| `lisa chat` | A reflective chat with a crisis-language screen on every message and every reply. Optional: a language model that runs on your computer through Ollama. | [chat](docs/chat.md), [local model](docs/local-model.md) |
| `lisa helplines` | Show the helplines Lisa has checked for your country (`--country CC`) without asking anything. | [check-in](docs/checkin.md) |
| `lisa checkin` | PHQ-9 (depression), GAD-7 (anxiety), PHQ-2 or WHO-5 (wellbeing) questions, a score band, what to do next, and helplines for `--country`. | [check-in](docs/checkin.md) |
| `lisa checkin --save`, `lisa history` | Keep results in an encrypted file on your computer and see a trend. | [history](docs/history.md) |
| `lisa report` | A one-page summary of your saved results (Markdown or printable HTML) to show a doctor. | [history](docs/history.md#report-for-a-professional) |
| `lisa safety-plan create\|edit\|show\|delete` | Write a personal safety plan in your own words (in the style of the Stanley-Brown intervention), stored encrypted. Lisa offers it after the helplines if the crisis screen fires. A file holding a plan cannot be opened by older Lisa versions. | [safety plan](docs/safety-plan.md) |
| `lisa breathe [calm\|box\|4-7-8\|grounding]` | A guided breathing or 5-4-3-2-1 grounding exercise with a plain-text countdown (`--no-animation` for one line per step). May help you feel calmer; not a treatment. Nothing is saved. | [breathe](docs/breathe.md) |
| `lisa remind` | An optional, off-by-default check-in reminder: `lisa remind` shows what it would do, `--install` sets up a local desktop notification (systemd on Linux, launchd on macOS, `schtasks` instructions on Windows), `--off` removes it, and `--country CC` picks the helplines line shown after the setup. No network, no account. | [reminders](docs/remind.md) |
| `lisa web` | The same chat, check-in and history in a browser, served on `127.0.0.1` only (`pip install '.[web]'`). | [web app](docs/web-app.md) |
| `lisa research` | An educational classical-NLP pipeline, and an honest look at why a text classifier cannot detect depression. | [research mode](docs/research.md) (needs a git checkout or `--data`) |

## Privacy

- Nothing leaves your computer. There is no telemetry and no cloud API. The one network
  use in the default setup is research mode's one-time download of NLTK's stop-word list.
- A test fails the build if chat, check-ins, the safety plan, history, reports or the web
  app code try to open a connection; see "How this is checked" in
  [docs/privacy.md](docs/privacy.md).
- Nothing is written to disk unless you ask: `lisa chat --save FILE` or
  `lisa checkin --save`.
- Chat text is never stored in the history. Saved check-in results are encrypted
  (AES-256-GCM, key from your passphrase). There is no passphrase recovery.
- The optional language model is only reached on this computer unless you add
  `--allow-remote-llm`, and then only over https.

Exactly what is stored, the threat model and how to delete everything:
[docs/privacy.md](docs/privacy.md).

## Safety

- **Every message is screened first**, in the chat loop and again inside the conversation
  engine, which engine classes cannot override. A match replaces the reply with crisis
  resources. Replies from a language model are screened too.
- **Question 9 of the PHQ-9 overrides everything.** Any answer other than "Not at all"
  shows crisis resources and replaces the usual advice with "talk to someone today",
  whatever the total score.
- **It errs towards false positives.** Showing help to someone who did not need it costs
  little; missing someone who did costs a lot. It also reads through spacing tricks and
  look-alike letters ("k i l l", "kіll"), but a determined misspelling can still get past it.
- **Helplines are checked per country** (US, CA, GB, IE, AU, IN, NZ, DE, FR, NL), each with a date and
  sources in `src/lisa_companion/helpline_data.py`. They can change; the India number could
  only be confirmed through government press material. For other countries Lisa points to
  the free directory at https://findahelpline.com and to the local emergency number.
- **English first.** The screen is written for English. It also checks a small set of
  plain first-person phrases in German, French, Dutch and Spanish ("ich will sterben",
  "je veux mourir", "ik wil dood", "quiero morir"), the languages of the countries with
  helplines, and the words for suicide. This is a short list of common wordings, not every
  way of saying it, so expect misses (informal spelling, indirect phrasing). In any other
  language a message gets **no crisis check**, in the chat as well. If you write in another language, do not
  rely on Lisa to notice a crisis.
- **Known gaps.** Indirect statements ("I've made a plan for tonight") need a
  semantic model. They are tracked as strict expected failures in `tests/test_safety.py`.

Found a phrase the screen misses, or wrong helpline information? Please open a
[safety gap issue](https://github.com/rohitgollarahalli/lisa/issues/new?template=safety_gap.yml)
(no personal details). For security problems see [SECURITY.md](SECURITY.md). Using Lisa in
a clinical setting: read [docs/clinical-deployment.md](docs/clinical-deployment.md) first;
Lisa is not HIPAA compliant or certified.

## Documentation

- [Chat](docs/chat.md): saving a conversation and the options
- [Check-in](docs/checkin.md): the questionnaires, scoring, sources and credits
- [History](docs/history.md): the encrypted history
- [Safety plan](docs/safety-plan.md): your own plan, and when Lisa shows it
- [Breathing and grounding](docs/breathe.md): `lisa breathe`, its timings and sources
- [Reminders](docs/remind.md): `lisa remind`, what it installs and how to remove it
- [Web app](docs/web-app.md): `lisa web` and how it is locked to your computer
- [Local language model](docs/local-model.md): Ollama setup and limits
- [Research mode](docs/research.md): the classifier, what it really learns, your own data (also has the module map: which module owns safety, scoring and the vault)
- [Privacy](docs/privacy.md) and [clinical deployment](docs/clinical-deployment.md)
- [Contributing](CONTRIBUTING.md), [Changelog](CHANGELOG.md), [Security](SECURITY.md), [Code of Conduct](CODE_OF_CONDUCT.md)

## Contributing

Bug reports, ideas and pull requests are welcome. [CONTRIBUTING.md](CONTRIBUTING.md) covers
setup, tests, linting and the pull request flow. By taking part you agree to the
[Code of Conduct](CODE_OF_CONDUCT.md). Changes are listed in [CHANGELOG.md](CHANGELOG.md).

## Security

To report a vulnerability privately, follow [SECURITY.md](SECURITY.md). Please do not open a
public issue for security problems.

## Licence and data

The code is released under the [MIT License](LICENSE). **The corpora in
`src/lisa_companion/research/data/` are not**: one is verbatim Reddit posts used without
their authors' consent, and the other is a slice of HappyDB, which states no license. For
this reason they (and the GoEmotions comments next to them) are left out of the sdist and the
wheel: they exist only in a git checkout, and `lisa research` without `--data` needs one.
See the [data card](src/lisa_companion/research/data/README.md). The WHO-5 has its own
licence terms; see [docs/checkin.md](docs/checkin.md).

## Project history

Started in 2018 as a university NLP project whose classifier was meant to "identify
depression". It does not, and [research mode](docs/research.md) explains why. The original
report is in git history:
[`report.pdf`](https://github.com/rohitgollarahalli/lisa/blob/f00e128b2bf75694236be5dc146c80f27d3bbd46/report.pdf).
Its accuracy claims predate the data card and should be read with the caveats there.

If Lisa is useful to you, a star helps other people find it.
