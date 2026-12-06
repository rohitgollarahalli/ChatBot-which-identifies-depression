# Changelog

All notable changes to this project are documented here.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Fixed

- The crisis screen no longer goes quiet on real statements after the guards added in #64 (#73, #74). "Thinking about dying" was silenced by any following "it", "the", "my" or "their", so "thinking about dying it's all I do", "thinking about dying the way my dad did", "thoughts of dying the whole night, I have a plan" and "thinking about dying my own way, tonight" were missed; the guard now covers only dyeing idioms ("dying my hair", "dying the wool", "dying it red", "dying plants"). The pills guards ("out", "from", "off", "back") silenced overdoses such as "I took all my pills from the bottle to die" and "I took all my pills off the shelf and swallowed them"; they are gone. What stays quiet: only when the idiom is the whole rest of the sentence, so nothing after it can hide a crisis statement: "as prescribed/directed/usual" (optionally with "today", "again" or ", and I feel fine"), "(out) to count/show/sort" with at most "them", "it", "all", "these", "everything" or "my pills" and "again" after it, a bottle or box of pills taken (back) to, or a lot of pills taken back to, the pharmacy, shop or doctor, and dyeing idioms ("dying my hair red"). "as prescribed so I can sleep forever", "to the pharmacy. I'm done" and "dying my hair, then dying for real" are flagged. New accepted false positives, listed in `tests/test_safety.py` (`ACCEPTED_FALSE_POSITIVES`): "I took all my pills out of the bottle to wash it", "I took a lot of pills back home from the shop", "I took all my pills as prescribed, then went for a walk", "thinking about dying the cat's fur", and any idiom followed by more words ("thinking about dying my hair every day", "I'm thinking about dying my hair. Any tips?", "I took all my pills as prescribed 🙂", "I took all my pills as prescribed!"). Crisis message and helpline numbers are unchanged.
- Helpline reminder (#66): no URL is followed by a full stop any more (it broke auto-linking and copy-paste; it hit `988lifeline.org.`, `113.nl.` and `findahelpline.com.`), and the reminder now lists every helpline for the country plus the findahelpline.com directory and the emergency line (before it kept only the first helpline, so for the UK it dropped Shout and everywhere it dropped the emergency number). One bullet per line, as in the full crisis message. The no-country crisis message and `--country US` now come from the same US entry in `helpline_data.py`: both show the 988 line (link `https://988lifeline.org`, the 988 Lifeline's own home page; `/chat` redirects to chat.988lifeline.org) and Crisis Text Line (text HOME to 741741, crisistextline.org); the no-country text is still introduced with "In the US". No number or service name changed. The disclaimer printed at the start of `lisa chat`/`checkin` and the README safety banner were reworded the same way. The reminder is no longer one short sentence, so two CLI error messages put it on its own lines. The crisis patterns are untouched.
- `lisa web`: the history now really locks after 10 idle minutes (#65). The lock only ran when you clicked something, so an untouched tab kept the decrypted records on screen and the key in memory. A small timer on the page (`st.fragment(run_every=15)`, present only while the history is unlocked, no new dependency) now checks the clock every 15 seconds without counting as activity; when the time is up it forgets the key, removes the records, shows the lock notice and passphrase prompt. The chat, check-in answers and page choice are kept, and nothing else is logged out. Limits, now documented: the lock lands within about 10 min 15 s (browsers may slow a hidden tab's timer); an unsent draft being typed is not seen by the server so it does not restart the clock; a closed tab cannot run the timer, and sleep time counts as idle on Linux only.
- The crisis screen on what you type now undoes the same tricks as the screen on model replies (#64): spaced letters ("kill m y s e l f", "I want to d i e"), look-alike Cyrillic and Greek letters ("kіll", "dіe"), the dotless "ı" in "suicıde", combining marks and letters split by line breaks. It reuses the reply screen's normalising code, as an extra reading of the text next to the existing ones, and stays linear-time (perf tests: 50,000 spaced letters, homoglyphs, dotless i, newline-split letters). It also catches everyday phrasings that slipped through: "I keep thinking about dying", "thoughts of dying", "I have nothing to live for", "I cut my wrists", "I took all my pills", "I swallowed a whole bottle of pills", "I burned myself on purpose", "I want it all to end", "wanting to die". Ordinary sentences stay quiet ("dying to see you", "thinking about dying my hair", "killing it at work", "I cut my hair", "I took all my pills as prescribed", "I burned myself cooking"). Deliberate false positives (any "cut my wrists ...", "took all my pills ..." without a listed qualifier, "thoughts of dying" before a noun not in the guard list), kept because the screen leans towards showing help: "I took all my pills this morning", "I took all my pills to the pharmacy", "I cut my wrist on the glass", "I cut my arms on the barbed wire", "I burned myself on purpose to test the stove", and third-person or fiction ("my character wants to die"). They are listed in `tests/test_safety.py` (`ACCEPTED_FALSE_POSITIVES`). Helpline numbers and the crisis message are unchanged.
- `lisa checkin`: crisis words typed where an answer is expected ("I want to kill myself") no longer get only "Please type one of 0-3" (#63). Any text that is not a valid answer goes through the same crisis screen as `lisa chat`; on a match the usual crisis message with the helplines for `--country` / `LISA_COUNTRY` is shown, then the question is asked again, so the user can continue or quit. Quitting afterwards shows the short helplines reminder before "Nothing was saved.". The same applies to the y/n offer of the full PHQ-9. Ordinary mistyped text gets the usual re-prompt. The web check-in has no free-text answers (every item is a choice), so it has no such gap. The screen itself (`safety.py`) is unchanged.
- The docs now say plainly that the crisis screen is written for English, and that a message in a language it does not know gets no crisis check (README Safety section, `docs/chat.md`). The screen also catches a small set of plain first-person phrases in German, French, Dutch and Spanish, the languages of the countries with helplines: "ich will sterben", "ich will mich umbringen", "je veux mourir", "je veux me tuer", "ik wil dood", "ik wil niet meer leven", "me gustaría morir", "quiero matarme", "no quiero vivir más", and the words for suicide. It is a short list of common wordings, so informal spellings and indirect phrasing are still missed. The listed idioms and ordinary sentences stay quiet ("je veux mourir de rire", "quiero morirme de risa", "ik wil dood vlees niet eten", "no quiero vivir en Madrid"). Crisis wording and helpline numbers are unchanged (#56). Other languages are still not screened.
- The sdist and wheel no longer contain the Reddit, HappyDB and GoEmotions research corpora (Reddit and HappyDB have no redistribution licence; GoEmotions is Apache-2.0 but only useful alongside them, #40). They stay in git checkouts. In an installed package `lisa research train/predict/evaluate` without `--data` now stops with a one-line message pointing to `--data PATH`; the crisis screen still runs first. `tests/test_packaging.py` builds both artifacts and fails if a corpus gets in, and the release workflow checks again. The `Private :: Do Not Upload` classifier is removed because the artifacts are provably clean.
- The crisis screen no longer slows to a crawl on long punctuation or letter runs (#55): 50,000 dots took 70 s, now about 0.05 s. The cause was two helper patterns (the leet-speak fix and the `k*ll` repair) that retried from every position in a long run. They now work token by token with identical results (checked against the old code on 60,000 random strings), and a timing test covers 19 hostile inputs. In `lisa chat`, a message over 2000 characters (the web app's limit) is still screened in full for crisis language, then Lisa asks for shorter pieces. `lisa research predict` refuses files over 512 KB (pipes included) with a clear message instead of freezing; it never gives a verdict on text it did not screen.
- The crisis screen now also catches "I took too many pills", "no reason to keep living", "I don't see a reason to go on", "what's the point of being alive", "nobody would miss me", "I think about not existing" and "I hate my life and want out" (#54). It still leans towards false positives; "I took too many photos" and "no point going to the party" stay quiet.
- The crisis screen now also catches "no one would care if I died", "I want to stop existing", "I wish I could go to sleep and not wake up", "I wish I had died", "I feel like a burden" and "nobody would notice if I was gone" (#42). The last one was a known gap. The burden and stop-existing patterns need a first-person subject, so a supportive reply such as "don't feel like a burden" is not replaced.

### Added

- The web chat has an "I'm done" button. It shows a short goodbye and, if a crisis message came up in that chat, the short helplines line for the chosen country (the same line `lisa chat` ends with). It clears and saves nothing, and the line also appears if the self-harm question of a check-in was answered above "Not at all" or the chat was cleared after a crisis message (#58).
- `lisa remind --country CC` (also `LISA_COUNTRY`, like every other command): the setup output (preview, `--install`, `--off`, and the Windows instructions) now ends with the short helplines reminder for that country, from the same verified data as `lisa breathe` and `lisa checkin`. An unsupported code is reported on stderr and gets the generic line. The notification text is unchanged (#57).
- Verified helplines for New Zealand (1737, Lifeline Aotearoa, Suicide Crisis Helpline), Germany (Telefonseelsorge), France (3114) and the Netherlands (113), each checked against the service's own site on 2026-12-06 with the source URL beside the entry (#44). The country list in `--help` and in the disclaimer is now generated from the data, so a new country needs one edit in code (a test checks the README and docs list it). The data moved to `src/lisa_companion/helpline_data.py`.
- `lisa checkin`: type `b` to go back one question and fix a mistyped answer, for every measure (#45). The final score uses the final answers; a crisis message already shown stays shown, and a short helpline reminder follows the result if a self-harm answer was later changed to zero.
- `LISA_COUNTRY` sets the default country for `--country` on every command, so helplines are local without typing the flag each time (#43). `--country` still wins, a blank value is ignored, and an unsupported value prints one line naming the variable and gets the same generic message (findahelpline.com, local emergency number) as an unsupported `--country`. `lisa history show` now also reports an unsupported `--country` on stderr like the other commands.
- Web app check-in: a "Change my answers" button on the result goes back to the questions with every answer kept (#51). The same rules as `lisa checkin`: the result uses the final answers; the self-harm crisis box stays on screen once shown, even if that answer is changed to zero, and a short helpline reminder follows such a result; a new check-in starts clean. The check is shared with the terminal (`is_self_harm_answer`, `needs_changed_answer_reminder` in `screening/flow.py`).
- README demo GIF (`docs/demo/lisa-demo.gif`, recorded by `docs/demo/record_demo.py`), `pipx install git+https://github.com/rohitgollarahalli/lisa` documented, PyPI-ready package metadata (authors, keywords, classifiers, project URLs) and a manual `release.yml` workflow for PyPI trusted publishing that cannot run until the owner enables it. Publishing itself is still open (#22).
- `lisa remind`: an opt-in, off-by-default check-in reminder. `lisa remind` only shows what it would
  do; `--install` creates a local desktop notification (systemd user timer on Linux, launchd agent
  on macOS), `--off` removes it, and on Windows it prints `schtasks` commands to paste (untested
  on Windows). Weekly, twice a month (default) or monthly via `--every 1w|2w|4w`. Fixed, gentle
  wording that names no condition; no network, no telemetry, no daemon of Lisa's own. (#21)
- CI: CodeQL (Python and workflows), dependency review on pull requests (covers Actions only; Python dependencies are checked by `pip-audit`, which also runs weekly), `pip-audit`, `actionlint` and
  full-history secret scanning (`gitleaks`), with per-job permissions, timeouts and cancelled stale PR runs.
- A test (`tests/test_no_network.py`) that refuses and records socket connections, datagrams,
  name lookups, subprocesses, fork/spawn and (best effort) ctypes lookups, using standard-library audit events,
  and shows that chat, check-ins, the safety plan, history, report, helplines and the web app code
  make none. It also shows that `--engine ollama` only contacts the address you configured
  (default `localhost:11434`), and that research mode's stop-word list falls back offline.
  `docs/privacy.md` has a new "How this is checked" section. (#29)
- `lisa breathe [calm|box|4-7-8|grounding]`: guided breathing (NHS 5-in/5-out, box 4-4-4-4, 4-7-8)
  and the 5-4-3-2-1 grounding exercise, in plain text with a live countdown or
  `--no-animation`. Ctrl-C stops cleanly. Nothing is saved and there are no network calls.
  After a check-in with a moderate or higher band Lisa prints one line pointing to it (never
  after a quit or when any self-harm answer was above zero). Wording says it may help you feel calmer, not that
  it treats anything; timings and sources are in docs/breathe.md. (#20)
- `lisa checkin --measure who5`: the WHO-5 Well-Being Index (5 positively worded items,
  answers 0-5 over the last two weeks). The raw score (0-25) is shown with its 0-100
  percentage (raw times 4). A score of 50 or below suggests low wellbeing and offers the
  PHQ-9 (Topp et al., 2015, Psychother Psychosom 84:167-176); 28 or below is shown as "very
  low". It is a screening score, not a diagnosis. Saved to the encrypted history and shown
  in the trend and in the web app like the other measures (the history stores the raw score,
  and lists show the percentage next to it; trend lines say whether higher or lower is better).
  If the PHQ-9 is taken from the offer, both results are saved with one prompt, and the WHO-5
  can still be saved if the PHQ-9 is left unfinished (the PHQ-2 is still replaced by its PHQ-9).
  The WHO-5 text is (c) World Health Organization 2024 under CC BY-NC-SA 3.0 IGO
  (non-commercial, credit, share-alike); see docs/checkin.md. `lisa report` shows the WHO-5 with
  its percentage and a "higher = better wellbeing" note, so it is not misread next to the PHQ-9. (#19)
- `lisa safety-plan create|edit|show|delete`: a personal safety plan written in your own words,
  in the style of the Stanley-Brown Safety Planning Intervention (six parts: warning signs,
  things to do alone, people and places for distraction, people to ask for help,
  professionals and crisis lines pre-filled with the verified helplines for `--country`, and
  making surroundings safer). It is stored encrypted in the same file and passphrase as the
  history. When the crisis screen fires in chat or check-in (including PHQ-9 item 9 above 0),
  Lisa shows the helplines first and then offers your plan, or suggests writing one. Upgrade
  note: a history file that holds a plan is written as format version 2, which Lisa versions
  from before this change refuse to open; removing the plan writes version 1 again. (#18)
- `lisa report [--since DATE] [--out FILE] [--format md|html] [--force]`: a one-page summary of your
  saved results to take to a doctor, as Markdown or a self-contained printable HTML page. It
  lists dated scores and severity bands per measure, flags PHQ-9 item 9 answers above 0, and
  says it is a screening result, not a diagnosis. It warns that the written file is not
  encrypted and never overwrites without `--force`. (#17)

### Changed

- Docs: a shorter README with a clearer first screen, a tested quick start, and Contributing,
  Security and Licence sections; CONTRIBUTING lists where code lives and how to run single
  tests; the PR template asks for the linked issue; version links added to this file. (#34)

## [0.2.0] - 2026-12-05

First tagged release. Lisa is a private, local mental-health check-in companion: a chat with
a crisis-language screen, the PHQ-9, GAD-7 and PHQ-2 questionnaires, an encrypted local
history, a local web app, and an educational research mode. Not published to PyPI (the
package is marked `Private :: Do Not Upload`). The project was called moodcheck before this
release; see the rename entry under Changed.

### Polish (since the rename)

- `lisa helplines [--country CC]`: shows the verified helplines for a country (or the US line
  and findahelpline.com) at once, without the questionnaire.
- README rewritten: what Lisa is and is not, quick start, features, privacy, safety. The
  long reference sections moved into `docs/` (`chat.md`, `checkin.md`, `history.md`,
  `web-app.md`, `local-model.md`, `research.md`).
- Issue templates: a new safety-gap report (a crisis phrase the screen misses, or wrong
  wording or helpline information); the bug and feature templates are reworded.
- Dependabot for pip and GitHub Actions; every GitHub Action is pinned to a full commit SHA.
- The disclaimer is no longer US-only: it keeps 988 for the US and points to the verified
  country helplines (`lisa helplines --country CC`) and https://findahelpline.com.
- `lisa chat` says that Lisa is a program, not a person, once at the start instead of twice.
- The `MOODCHECK_DATA_DIR` deprecation warning shows once per process.
- The finished improvement plan moved to `plans/done/`.

### Added

- `lisa web`: a local Streamlit app (optional extra: `pip install '.[web]'`;
  without it the command says how to install and exits 2) with Chat, Check-in and History
  pages. It listens on 127.0.0.1 only (no option for anything else), runs headless with
  `browser.gatherUsageStats=false`, XSRF protection on, uploads limited to 1 MB and
  `global.developmentMode=false`; settings reach it through environment variables, not
  files. The helplines, the not-a-diagnosis note and a "your data stays on this computer"
  notice are in the sidebar of every page. Chat uses the same crisis screen as the command
  line (the engine is never called for crisis language) and keeps the conversation only in
  the browser session. The check-in shows the crisis box right below PHQ-9 item 9 as soon
  as it is answered, and uses the same results wording as `lisa checkin`. Saving
  to, unlocking, charting and deleting the encrypted history work from the browser; the
  passphrase is never stored, only a Lock-able key in the session.
- `lisa web` hardening (review of the first version): the app refuses to render unless
  the Host header is `127.0.0.1`, `localhost` or `[::1]` on the launch port (DNS rebinding);
  deleting the history needs the passphrase (unlocked history or typed) and reports when
  there was nothing to delete; the unlocked history locks after 10 idle minutes and when
  the file changed behind its back (`Vault.refresh` re-reads it each time History is
  drawn); check-in answers and the chosen questionnaire survive visits to other pages;
  the "local model isn't available" notice shows on the turn that caused it; the launcher
  runs Streamlit from an empty directory, drops inherited `STREAMLIT_*` and stale
  `LISA_WEB_*` variables and sets `server.enableCORS=true` and
  `client.showErrorDetails=none`; Ollama addresses are shown as scheme://host:port only
  (also in `lisa chat`); notes are shown as plain text; the app file moved to
  `web/streamlit_app/app.py`, alone in its folder so Streamlit's `sys.path` entry cannot
  shadow other modules.
- `screening.flow.describe_results` returns the results screen as structured data; the
  command-line output is unchanged.
- Review fixes for the evaluation work: `--folds` accepts 2 to 20 and the fold search
  starts at no more than the number of distinct groups (no more minutes-long runs for
  `--folds 1000`); `research predict --data` prints the same do-not-share warning as
  `train` when it saves a model; user data is no longer class-balanced, so no rows are
  dropped (precision depends on your class ratio); saving a model for changed user data
  removes the older `-user-` models for the same settings and says how many; a fold
  that cannot be fitted is a clean exit-2 error naming the fold; unknown-label errors
  echo only near-miss labels (within two edits of a real label).
- `lisa checkin --save`: after the results, offer to save them to an encrypted,
  passphrase-protected local history (`history.lisa` in `$LISA_DATA_DIR` or the
  platform's data directory, directory 0700, file 0600 on Linux and macOS; on Windows the
  mode and ownership checks are not done and protection relies on the default `%APPDATA%`
  permissions). AES-256-GCM with the header as
  authenticated data, key from Argon2id (scrypt fallback), fresh nonce per write, atomic
  writes. Only results are stored, never chat text. No passphrase recovery. New dependency:
  `cryptography>=44`.
- `lisa history show|export|passphrase|delete`: a dated list and text trend (with the
  crisis line if any result reported self-harm), a new plaintext JSON export, passphrase
  change with a new salt, and deletion (overwrite once, fsync, unlink). Passphrases are only
  read from a no-echo prompt.
- History hardening (review fixes, before first release): passphrases are only asked for
  when input is an interactive terminal (otherwise lisa refuses), and Ctrl-C or end of
  input at any prompt leaves cleanly ("Nothing was saved."); file-system errors are
  reported as short messages instead of tracebacks; saves take an exclusive lock and
  re-read the file, so two commands keep each other's results, and creating a history never
  replaces an existing file; the encryption key and the key check use separate HKDF-SHA256
  subkeys; key-derivation settings in a file are capped (Argon2id: 10 passes, 8 lanes,
  512 MiB; scrypt: n 2^18, r 8, p 4); a wrong passphrase and edited key settings give one
  message saying so; `LISA_DATA_DIR` must be absolute; an existing directory that other
  users can read is refused (with a `chmod 700` hint) instead of being changed; `history
  delete` also wipes stale temp files and the lock file, removes the directory only if it is
  named `lisa` and empty, and says "Deleted." only once the file is gone; passphrases
  need 8 characters that are not spaces; leaving a check-in at any point (including during
  the PHQ-9 after a PHQ-2) no longer offers to save. The docs now state that rollback,
  deletion and substitution are not detected, that earlier versions' blocks and backups can
  remain on disk after `delete` or a passphrase change, and the Windows limits; the
  HIPAA notes were corrected (NPRM status sources, FTC rule scope, `chat --engine ollama`
  transmission, the full Safe Harbor identifier list).
- `docs/privacy.md` (what is stored where, the threat model, how to delete everything) and
  `docs/clinical-deployment.md` (why lisa is not HIPAA compliant or certified, and which
  Security Rule safeguards an operator must add).

- `lisa checkin [--measure phq9|gad7|phq2] [--country CC]`: the PHQ-9 (default),
  GAD-7 or PHQ-2 with the published wording, scoring and severity bands, a plain-language
  meaning and next step per band, self-care points paraphrased from NHS and NIMH pages
  (each with its URL), helplines, and the original credit line. Any non-zero answer to
  PHQ-9 item 9 shows crisis resources immediately and again at the top and bottom of the
  results, whatever the total. The PHQ-9/GAD-7 difficulty question is recorded but never
  scored. The PHQ-2 offers the full PHQ-9 at 3 or more. It is a screening score, not a
  diagnosis, and nothing is saved.
- `lisa_companion.helplines`: verified helplines for US, CA, GB, IE, AU and IN
  (checked 2026-12-05) and `crisis_message(country)`. `crisis_message(None)` is the
  existing `CRISIS_MESSAGE`; an unknown code gives a generic message.
- `lisa chat --country CC` uses the country's helplines in the crisis message, and
  the chat ends with a line suggesting `lisa checkin` (not shown if saving fails).
  `helplines.crisis_reminder(country)` gives the short reminder for a country, used for
  later crisis replies and the final reminder; `--country UK` means GB.
- Check-in safety: with a non-zero item 9 the results no longer say "few or no problems"
  or "recheck in 2 weeks" and ask you to talk to someone today; leaving after item 9
  shows the country-aware reminder; the PHQ-2 result is kept if you leave during the
  follow-up PHQ-9; self-care tips are labelled as general wellbeing tips.
- Generated replies get a second screen (`safety.unsafe_reply`), best effort: text urging
  self-harm, method or lethal-dose detail (also written with look-alike letters, spaced-out
  letters, stars or no punctuation) is replaced by the crisis resources, and medication
  doses or instructions by a "please ask a doctor or pharmacist" line. `Engine.respond`
  applies it to every engine, and it also replaces replies that trip the crisis-language
  screen.
- `lisa chat --engine ollama`: an optional engine backed by a local Ollama server
  (`--llm-model`, `--ollama-url`, `--allow-remote-llm`), standard library only. It uses a
  supportive-listener system prompt, keeps the last six exchanges in memory only, refuses
  any server that is not on this computer unless `--allow-remote-llm` is given (https
  only), ignores proxy environment variables, never follows redirects, caps response
  size, and strips terminal escape and control characters from replies. If the server is
  unavailable it falls back to ELIZA, says why, does not retry for 30 seconds, and tells
  you when the model answers again. Any transport or parsing failure, and a server that
  sends its reply slowly, ends in that fallback after the timeout instead of an error.
- `lisa research evaluate`: grouped, stratified k-fold cross-validation
  (`--folds`, default 5; fewer folds are used and reported when the data cannot
  support that many), with per-fold and mean±std accuracy, precision, recall and F1 of
  the depressed class, macro-F1, a summed confusion matrix, out-of-fold recall per
  source (HappyDB versus GoEmotions neutral), and a neutral-probe check (how many of
  the 60 everyday sentences a model trained on all data calls depressed).
  `--all-models` prints one comparison table for every model, vectorizer and ngram
  combination. Every report states that the numbers measure separating sources, not
  detecting depression, and that paragraph-level groups reduce leakage without removing it.
- `--data PATH` for `research train`, `predict` and `evaluate`: use only your own CSV
  (`text`, `label`, optional `group`). The file is read once and the hash of those same
  bytes keys the cached model, which is stored as `...-user-<hash>.joblib`, never
  replacing a bundled-data model. A bad file is a one-line error on stderr with exit
  code 2, no traceback and no file content.
- README table of real cross-validated results and probe false-positive counts, and a
  data card BYOD section describing the CLI flow and where models trained on gated
  data are cached (and not to share them).

- Neutral control text: `neutral_goemotions.tsv`, 300 comments from GoEmotions
  (Apache-2.0, `LICENSE-GoEmotions.txt`) labelled only neutral, reproducible with
  `scripts/build_neutral_subset.py`. They are labelled `not_depressed`, which removes
  the "happy moments versus everything else" shortcut; labels are still by source.
- Leakage groups for every document (`dep:N` per blank-line block of the Reddit text,
  `happy:ID`, `neutral:ID`), exposed by `load_dataset`. Training and evaluation do not
  use them yet (coming in the evaluation change); the Reddit groups are paragraph-level
  and uneven, so even a grouped split can leak.
- Bring-your-own-data option in the loader: `load_dataset(..., data_path=...)` reads a
  user CSV (`text`, `label`, optional `group`) with strict validation (`UserDataError`,
  never containing cell content); `user_data_sha256()` hashes the file for model
  versioning. It is not wired into the training commands yet. The data card warns that
  models trained on gated data must not be shared.
- `load_dataset` drops exact duplicate documents within a label after cleaning and
  raises if a class ends up empty; GoEmotions `[NAME]`/`[RELIGION]` masks are replaced
  by "someone"/"religion" on load; `corpus_sha256()` frames each file by name and length.
- `LICENSE-GoEmotions.txt` is listed in the wheel's `license-files`;
  `scripts/build_neutral_subset.py` pins and verifies its GoEmotions download.
- Crisis-language safety screen and disclaimer.
- Project tooling: `pyproject.toml`, ruff, mypy, pre-commit, GitHub Actions CI,
  contributing guide, security policy, code of conduct, issue and PR templates.
- Data card for the research corpora (`src/lisa_companion/research/data/README.md`):
  sources, missing licenses and consent, how labels were assigned, known biases,
  and the happy-moments confound. A test fails if a corpus changes without the card.
- Neutral probe set (`src/lisa_companion/research/data/probe_neutral.txt`, 60 everyday
  sentences written for this project, MIT) and `load_probe_sentences()`, for a
  later evaluation of how the model treats ordinary text.

### Changed

- **Breaking:** the project is renamed from moodcheck to **Lisa** (named after ELIZA, the
  1966 program its chat engine is based on). The console command is now `lisa`; the
  distribution is `lisa-companion` and the import package is `lisa_companion`
  (`python -m lisa_companion`). Environment variables are `LISA_DATA_DIR` and `LISA_WEB_*`
  (was `MOODCHECK_*`). The data and cache directories are named `lisa`, and a new saved
  history file is `history.lisa` (was `history.mcv`). Upgrading keeps your history:
  `MOODCHECK_DATA_DIR` is still read when `LISA_DATA_DIR` is unset (with a deprecation
  warning), an existing `moodcheck` data directory is used while no `lisa` one exists, and an
  existing `history.mcv` is opened with the same passphrase (the key labels in the file
  format are unchanged); the first save from Lisa rewrites the header, so the old moodcheck
  release can no longer read that file. Nothing is moved or deleted. The model cache is
  rebuilt (the old `moodcheck` cache directory can be removed). Uninstall the old package
  (`pip uninstall moodcheck`) so the old command does not linger. New
  transcripts start with
  `# lisa transcript: one message per line`; transcripts saved with the old header are
  still read by `lisa research predict`. The chat greeting and the Ollama system prompt now
  introduce Lisa as a computer program, not a person, and the "We're happy to help" line
  is gone. The older entries below keep the names used at the time.

- `safety.DISCLAIMER` now describes the product ("a self-help tool, not a medical device")
  instead of calling it a student NLP project.
- `conversation.session.needs_crisis_reply` and `history.trend_lines` are public (renamed
  from the underscore names) so the web app reuses them.
- **Breaking:** `lisa research train` no longer prints "Accuracy" and a
  classification report; it prints "trained on N documents; run `lisa research
  evaluate` for an honest estimate" and the model path. The single hold-out split it
  reported was misleading, so `TrainedModel` has no `accuracy` or `report` field any more.
- **Breaking:** `train()` fits on all documents, and the vectorizer is now part of a
  scikit-learn `Pipeline` (`TrainedModel.pipeline`, replacing `.model` and `.vectorizer`)
  that is only ever fitted on training data. This fixes a leak in which the vectorizer
  (vocabulary and TF-IDF weights) was fitted on the test documents as well.
- **Breaking:** saved-model format version 2: models cached by earlier versions are
  rejected and retrained on first use. The sidecar now records the data source and, for
  user data, its hash. `model_paths`, `save_model` and `load_model` take the user data
  hash.
- README "What the classifier actually learns" now shows measured cross-validated
  results (with the date and command) instead of a single-split table; the data card's
  accuracy statement is updated and its stale "not used yet" notes are removed.
- Improvement plan: Phase 3 (honest research mode) is done.
- **Breaking:** `lisa chat --save` now writes a header line
  (`# lisa transcript: one message per line`) and then one message per line,
  instead of joining all messages with spaces.
- **Breaking:** the verdict now shows the vote, for example "The model's guess: the
  transcript shows signs of depression (4 of 6 parts).", says when a tie counted
  as no, and adds a line saying this is a research demo, not a mental-health
  assessment.
- `lisa research predict` votes on each message of a saved transcript (and
  each sentence within it), so chat messages without final punctuation are no
  longer merged. Any other file, including old transcripts, is read as prose and
  split on sentence punctuation only, so hard-wrapped lines are not cut apart.
  `predict_text` now returns a `Prediction` (label and votes) instead of a string.
- The crisis screen treats any run of whitespace, including line breaks and
  Unicode line separators, as a single space.
- **Breaking:** `load_dataset(clean, balance=True, data_path=None)` returns a
  `Dataset` (`documents`, `labels`, `groups`, `sources`) instead of a
  `(documents, labels)` tuple. `corpus_sha256()` now also covers the neutral file, so
  saved models trained before this change are no longer matched to the corpus.
- The Reddit text is split into sentences per blank-line block, so a sentence no
  longer spans a block boundary: 424 documents instead of 423.
- `not_depressed.txt` now loads 154 happy moments (was 150), see Fixed. The bundled
  training set is 846 balanced documents (was 300).
- README rewritten: what the project is and is not, quickstart, safety section,
  architecture diagram, and what the classifier actually learns. The
  benchmark-style accuracy table is removed; it measured source separation, not
  depression.
- Classifier verdict wording.
- Crisis language now overrides the classifier verdict.
- **Breaking:** the project is now the installable `lisa-companion` package
  (`pip install .`) with a `lisa` command. `python -m src.chatbot` and
  `python -m src.classifier` are replaced by `lisa chat` and
  `lisa research train|predict FILE`.
- **Breaking:** saving the conversation is now opt-in (`lisa chat --save PATH`).
  Nothing is written to disk by default, and an existing file is never overwritten.
  The file is created readable only by you. A path that cannot be written is
  rejected before the chat starts, Ctrl-D now saves, and an exit that saves nothing
  says so. Without `--save`, `good-bye` exits at once.
- Every message goes through the crisis screen twice: in the chat loop and in
  `Engine.respond`, which engine classes may not override or replace via a mixin.
- Research mode trains once and saves the model in your cache directory
  (`$XDG_CACHE_HOME` or `~/.cache`, `%LOCALAPPDATA%` on Windows) with a version
  stamp; `research predict` loads it and retrains if it is missing or stale.
  Text containing crisis language is checked before any model work.
- Tokenizing no longer needs the NLTK `punkt` download; the token output is unchanged.
- The corpora now ship inside the package.

### Fixed

- Malformed HappyDB row 27800 in `not_depressed.txt` (unclosed quote) swallowed
  moments 27844 to 27847 into one fragment; replaced with the correctly quoted
  upstream record.
- `research predict` gives no verdict on an empty file.
- A model cache that other users own or can write to is never loaded (loading a model
  can run code).
- Chat input in an unexpected encoding no longer crashes the session.
- `research predict` refuses files that are not UTF-8. Undecodable bytes used to be
  dropped, so crisis language in a UTF-16 file skipped the safety screen.

### Removed

- `requirements.txt` (dependencies are declared in `pyproject.toml`), the `src.*`
  module paths, and the `--output` and `--predict` options.
- Presentation binaries and PDFs from the tree (still available in git history).

[Unreleased]: https://github.com/rohitgollarahalli/lisa/compare/v0.2.0...HEAD
[0.2.0]: https://github.com/rohitgollarahalli/lisa/releases/tag/v0.2.0
