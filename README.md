# Lisa

Named after ELIZA, the 1966 program its simple chat engine is based on. Lisa is a private, local mental-health check-in companion.

A small, local, open-source chat companion with a crisis-language safety
screen, built from a 2018 student NLP project. Its research mode includes a
text classifier that was meant to "identify depression". **It does not**, and
this README explains why.

[![CI](https://github.com/rohitgollarahalli/lisa/actions/workflows/ci.yml/badge.svg)](https://github.com/rohitgollarahalli/lisa/actions/workflows/ci.yml)
[![Python](https://img.shields.io/badge/python-3.10%2B-blue.svg)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

> **If you are struggling right now:** in the US, call or text **988** (Suicide &
> Crisis Lifeline, free, 24/7). Elsewhere, find a free helpline at
> https://findahelpline.com. If you are in immediate danger, call your local
> emergency number. This program is not a crisis service.

## What it is

- A reflective, ELIZA-style chatbot (`lisa chat`) that runs entirely on
  your computer (optionally with a [local language model](#optional-a-local-language-model)).
  It sends nothing over the network and saves nothing unless you
  ask it to. (Research mode's only network use is the one-time NLTK
  stop-word download described below.)
- A crisis-language screen that checks every message before anything else
  happens and points you to real help.
- A research mode (`lisa research`) that shows a classical NLP pipeline
  (cleaning, stemming, TF-IDF, five scikit-learn models) and, by accident, a
  textbook example of a dataset confound.

## What it is not

- **Not a medical device, a diagnosis, or a screening tool.** It cannot tell
  whether anyone has depression.
- **Not a therapist.** ELIZA (Weizenbaum, 1966) reflects your words back with
  pattern matching. It does not understand them.
- **Not a crisis service.** The safety screen is a keyword check. It catches
  clearly worded crisis language and misses indirect statements.
- **Not a dataset.** The training text is unlicensed third-party writing; see
  [the data card](src/lisa_companion/research/data/README.md).

## Quickstart

Requires Python 3.10 or newer.

```bash
git clone https://github.com/rohitgollarahalli/lisa.git
cd lisa
python3 -m venv .venv && . .venv/bin/activate
pip install .

lisa chat                      # talk; type good-bye to finish. Saves nothing.
lisa chat --save ~/talk.txt    # also save what you typed to a new file
lisa checkin                   # a validated questionnaire (PHQ-9). Saves nothing.
lisa checkin --save            # same, then offer to save the result (encrypted)
lisa history show              # your saved results and trend (asks for your passphrase)
```

With `--save`, the chat keeps going until you have typed at least 31 words, and
then `good-bye` (or Ctrl-D) saves and finishes. Ctrl-C leaves without saving. The
file must not exist yet. It starts with a header line, then has one message per
line, and `research predict` votes on each message (and each sentence within it).
Any other text file is read as ordinary prose and split into sentences.

## Check-in

`lisa checkin` asks the nine questions of the PHQ-9, a published depression
questionnaire, then shows your score, what that band means, what to do next, and a
few self-care points with their sources (NHS and NIMH pages). `--measure gad7` asks the
seven GAD-7 anxiety questions; `--measure phq2` asks the first two PHQ-9 questions and
offers the full PHQ-9 if you score 3 or more. `--country CC` (US, CA, GB, IE, AU or IN)
adds helplines for your country.

```bash
lisa checkin --measure gad7 --country GB
```

- **It is a screening score, not a diagnosis.** Only a doctor or mental-health
  professional can tell you what is going on. The result suggests what to do next, such
  as talking to your doctor from the "moderate" band up.
- **Question 9 asks about thoughts of being better off dead or of hurting yourself.**
  Any answer other than "Not at all" shows crisis resources right away and again with
  your results, whatever the total, and the results then ask you to talk to someone
  today instead of giving the usual band advice. If you leave after such an answer, a
  short helpline reminder is shown before the exit.
- **Nothing is saved unless you ask.** Type `q`, press Ctrl-C or Ctrl-D while answering questions to
  leave; there is no score and no file. After a PHQ-2 at 3 or more, `q` at the "Take the
  PHQ-9 now?" prompt means no; leaving during the PHQ-9 itself keeps the PHQ-2 result
  already shown on screen and says the PHQ-9 was not completed. With `--save`, you are
  asked at the end whether to keep the result in an encrypted history (see [History](#history)).
- The self-care tips come from NHS and NIMH pages on depression; for the GAD-7 they are
  labelled as general wellbeing tips, many of which apply to anxiety too.
- `--country` accepts `UK` as `GB`; an empty value is ignored, and an unsupported code
  prints a note on stderr and falls back to the generic message.
- The questionnaires are public-domain instruments, shown with their original wording
  and credit: developed by Drs. Robert L. Spitzer, Janet B.W. Williams, Kurt Kroenke and
  colleagues, with an educational grant from Pfizer Inc. No permission required to
  reproduce, translate, display or distribute. Sources: Kroenke, Spitzer & Williams 2001
  (PHQ-9, [PMC1495268](https://pmc.ncbi.nlm.nih.gov/articles/PMC1495268/)); Spitzer,
  Kroenke, Williams & Loewe 2006 (GAD-7, Arch Intern Med 166:1092-1097,
  [JAMA](https://jamanetwork.com/journals/jamainternalmedicine/fullarticle/410326));
  Kroenke et al. 2003 (PHQ-2, [PubMed](https://pubmed.ncbi.nlm.nih.gov/14583691/)).
- Helplines were checked on 2026-12-05 and can change. The India number could only be
  confirmed through government press material, not the official site.

Research mode:

```bash
lisa research train --model svm --vectorizer tfidf --ngram unigram
lisa research predict ~/talk.txt   # any UTF-8 text file works
lisa research evaluate --model svm # honest cross-validated estimate
```

`train` fits the model on all the data and saves it in your cache directory;
`predict` reuses it (or trains one the first time). `train` prints no score,
because one split says little: run `evaluate` for that. The first run downloads
NLTK's small `stopwords` list; if that fails, a built-in shorter list is used.

## History

`lisa checkin --save` asks, after your results, whether to keep them. The first time
it creates an encrypted history file on your computer, protected by a passphrase you
choose (at least 8 characters that are not spaces, typed twice at a hidden prompt, and only in an
interactive terminal: Lisa refuses when input is piped, so the passphrase is never shown). **There is no recovery: if you
forget the passphrase, the history cannot be read.** Only results are stored (measure,
time, answers, total, band, the self-harm flag, the difficulty answer), never chat text.

```bash
lisa history show [--measure phq9] [--country GB]   # dated list and a text trend
lisa history export results.json    # NEW plaintext JSON file (not encrypted)
lisa history passphrase             # change the passphrase
lisa history delete                 # asks you to type DELETE (or use --yes)
```

The file is encrypted with AES-256-GCM using a key from Argon2id. Details, the threat model
and how to delete everything: [docs/privacy.md](docs/privacy.md).

## Web app

A browser interface to the same chat, check-in and encrypted history. It runs on your
computer only: the server listens on `127.0.0.1` (there is no option to change that),
Streamlit's usage statistics are turned off, and nothing is saved unless you choose to
save a check-in result.

```bash
pip install '.[web]'     # adds Streamlit; the core install does not need it
lisa web            # then open http://127.0.0.1:8501
lisa web --port 8600 --country GB --engine ollama
```

- **Always visible:** a "If you're struggling right now" box with helplines for the country
  you pick (US by default), the not-a-diagnosis note and a "your data stays on this
  computer" notice, on every page.
- **Chat:** every message goes through the same crisis screen as `lisa chat`; the
  conversation lives only in the open browser session ("Clear conversation" empties it).
- **Check-in:** PHQ-9, GAD-7 or PHQ-2, all questions on one page with nothing pre-selected, kept if you visit another page and come back. If
  you answer the self-harm question (PHQ-9 item 9) above "Not at all", help is shown right
  below it, before you submit, and again at the top and bottom of the results. The results
  use the same wording as `lisa checkin`.
- **Save and History:** "Save to my encrypted history" asks for a passphrase and uses the
  same encrypted file as `lisa checkin --save`. History unlocks with that passphrase for
  the open session only ("Lock" forgets it, and it locks itself after 10 minutes without
  activity), shows a table, a chart per measure and the trend, and deletes the file after you
  type `DELETE` and prove you have the passphrase (unlocked history, or type it).
- **Only reachable as this computer:** besides listening on `127.0.0.1` only, the app checks
  the request's Host header and shows nothing but a short "open it at
  http://127.0.0.1:PORT" note (and the helplines) unless the page was opened as
  `127.0.0.1:PORT`, `localhost:PORT` or `[::1]:PORT`. This blocks DNS-rebinding attacks from
  other websites ([details](docs/privacy.md)). The launcher also runs Streamlit from an empty
  directory and ignores `STREAMLIT_*` environment variables, so stray configuration files do
  not change these settings.

Every input has a visible label, except the chat box, which Streamlit's `st.chat_input` only
lets carry placeholder text ("Type a message"). Nothing relies on colour alone, but the app
has not been audited with assistive technology: please report problems.

## Safety

- **Every message is screened first**, in the chat loop and again inside the
  conversation engine, which engine classes cannot override. A match replaces
  the bot's reply with crisis resources (988, https://findahelpline.com, local
  emergency number). In `research predict`, crisis language in the file shows
  the same resources instead of a model verdict.
- **It errs towards false positives.** Showing help to someone who did not need
  it costs little; missing someone who did costs a lot.
- **Known gaps.** Indirect statements ("nobody would notice if I was gone") need a
  semantic model. They are tracked as strict expected failures in
  `tests/test_safety.py`, so closing a gap is a visible change.
- **Privacy.** `lisa chat` writes nothing to disk without `--save`, and saves
  nothing if you typed fewer than 31 words. A saved file is never overwritten and
  is created readable only by you. Research mode stores trained models (not your
  text) in your cache directory. Saved check-in results are encrypted. There is no
  telemetry. See [docs/privacy.md](docs/privacy.md) for exactly what is stored, and
  [docs/clinical-deployment.md](docs/clinical-deployment.md) before using it in a
  HIPAA-regulated setting: Lisa is not HIPAA compliant or certified.

Found a way to make the screen miss clear crisis language? Report it privately;
see [SECURITY.md](SECURITY.md).

## Optional: a local language model

The built-in ELIZA engine is simple. If you want warmer, less repetitive replies, you can
use a language model that runs on your own computer through [Ollama](https://ollama.com).
Nothing is installed or sent anywhere unless you do this yourself.

```
# 1. Install Ollama from https://ollama.com/download and start it
# 2. Download a model (a few GB; llama3.2 is the default here)
ollama pull llama3.2
# 3. Chat with it
lisa chat --engine ollama
lisa chat --engine ollama --llm-model qwen3:4b   # another model
```

- **Privacy.** Your messages go only to the Ollama server on this computer
  (`http://localhost:11434`). The address must be this computer; `--ollama-url` with
  any other host is refused unless you add `--allow-remote-llm`, and then it must be
  `https://`. Proxy settings in your environment are ignored and redirects are never
  followed. The last six exchanges are kept in memory for context and never written to
  disk (`--save` works as before).
- **If Ollama is not running** (or the model is not installed), the chat says why and
  continues with the built-in engine. It tries the model again after 30 seconds and tells
  you when it answers again.
- **Limits.** A language model can still say wrong, unhelpful or tactless things. It is
  told to be a short, reflective listener and not to diagnose or advise on medication,
  but that is an instruction, not a guarantee. The safety screen is a keyword check: it
  runs on what you type (the model never sees a message that trips it) and on what the
  model replies, but it misses indirect language. The screen on replies is best-effort
  keyword matching: the system prompt and your own judgement remain the main safeguards. It is not a substitute
  for a person.
  Replies are cleaned of terminal control characters before they are shown.

## How it works

`lisa web` is a second front end to the same chat engines, safety screen, check-in
scoring and encrypted history (127.0.0.1 only, in-memory session):
browser ──► `web/streamlit_app/app.py` ──► the modules in the table below.

```
                       every message
 you ──► lisa chat ─────────────► safety screen ──crisis──► help resources
            │                               │
            │                            no match
            │                               ▼
            │                     ELIZA engine (regex reflection) ──┐
            │                     or, with --engine ollama:         │
            │                     local Ollama model ──(unreachable)─┘
            │                                               │
            │                                    safety screen on the reply ──► reply
            │
            └─ --save PATH (opt-in) ──► transcript file
                                              │
 lisa research predict FILE ◄────────────┘
            │
            ▼
   safety screen ──crisis──► help resources (no verdict)
            │ no match
            ▼
   clean → tokenize → stop words → Porter stem → TF-IDF/counts
   → one classifier chosen with --model (SVM, multinomial/Gaussian NB, random forest, MLP)
   → majority vote over the lines and sentences → "the model's guess" (with the vote count)
```

| Module | Job |
| --- | --- |
| `src/lisa_companion/safety.py` | Crisis-language screen and help resources |
| `src/lisa_companion/screening/` | PHQ-9, GAD-7 and PHQ-2: wording, scoring, bands, guidance, the check-in flow |
| `src/lisa_companion/helplines.py` | Verified helplines per country and the country-aware crisis message |
| `src/lisa_companion/conversation/` | Engine interface (screens input and output), ELIZA engine, optional local Ollama engine with ELIZA fallback, chat loop |
| `src/lisa_companion/research/` | Corpus loading, preprocessing, classifier, saved models |
| `src/lisa_companion/research/data/` | The two corpora and their [data card](src/lisa_companion/research/data/README.md) |
| `src/lisa_companion/storage.py` | Opt-in transcript saving |
| `src/lisa_companion/vault.py` | Encrypted, passphrase-protected check-in history |
| `src/lisa_companion/history.py` | `checkin --save` and the `history` commands |
| `src/lisa_companion/web/` | `lisa web`: launcher (127.0.0.1 only, telemetry off), settings, engine setup, the Host and idle-lock checks and the Streamlit app (`streamlit_app/app.py`, alone in its folder and the only file that needs Streamlit) |
| `src/lisa_companion/cli.py` | The `lisa` command |

## What the classifier actually learns

The "depressed" examples are sentences from posts on the Reddit forum
r/depression. The "not depressed" examples are happy moments from HappyDB plus
neutral Reddit comments from GoEmotions. Labels come from the *source* of the
text, not from any assessment of the writer, so a model can score well by telling
the sources apart (topic, length, style) without learning anything about mood.

`lisa research evaluate` measures this honestly: grouped, stratified 5-fold
cross-validation where the vectorizer is refitted on each fold's training part,
and sentences from the same Reddit paragraph (or the same moment or comment)
never sit on both sides of a split. It also trains on all data and counts how
many of 60 everyday sentences that say nothing about mood
(`probe_neutral.txt`) get called depressed ("probe FP"; the ideal is 0). Results
of `lisa research evaluate --all-models` on 2026-11-28 (840 balanced
documents; depressed-class metrics, mean±std over the folds; `rec:` columns are
the share of each source's documents classified as that source's own label):

```
Grouped, stratified cross-validation, 5 folds; bundled data, 840 documents. Depressed-class metrics, mean±std (population std) over folds.
model           vectorizer ngram    accuracy   precision  recall     f1         macro-f1   rec:goemo    rec:happydb  rec:reddit   probe FP
svm             tfidf      unigram  0.69±0.07  0.68±0.12  0.66±0.13  0.65±0.05  0.68±0.06  0.71         0.85         0.58         14/60
svm             tfidf      bigram   0.70±0.08  0.68±0.12  0.66±0.13  0.65±0.06  0.68±0.07  0.72         0.85         0.58         16/60
svm             count      unigram  0.68±0.07  0.64±0.11  0.67±0.13  0.64±0.05  0.67±0.07  0.66         0.81         0.60         23/60
svm             count      bigram   0.68±0.07  0.65±0.12  0.67±0.13  0.64±0.06  0.67±0.06  0.67         0.83         0.59         24/60
multinomial_nb  tfidf      unigram  0.68±0.06  0.65±0.13  0.74±0.17  0.66±0.05  0.68±0.06  0.61         0.87         0.63         17/60
multinomial_nb  tfidf      bigram   0.68±0.07  0.65±0.13  0.73±0.18  0.65±0.06  0.67±0.07  0.61         0.89         0.61         17/60
multinomial_nb  count      unigram  0.69±0.05  0.64±0.12  0.74±0.11  0.67±0.04  0.68±0.05  0.59         0.85         0.67         17/60
multinomial_nb  count      bigram   0.70±0.05  0.66±0.12  0.72±0.10  0.67±0.04  0.69±0.05  0.62         0.90         0.66         17/60
gaussian_nb     tfidf      unigram  0.63±0.03  0.56±0.12  0.73±0.09  0.62±0.07  0.61±0.04  0.44         0.73         0.71         28/60
gaussian_nb     tfidf      bigram   0.66±0.03  0.61±0.11  0.56±0.07  0.58±0.09  0.63±0.04  0.66         0.80         0.60         15/60
gaussian_nb     count      unigram  0.60±0.05  0.53±0.14  0.81±0.08  0.63±0.09  0.58±0.04  0.36         0.57         0.78         33/60
gaussian_nb     count      bigram   0.68±0.04  0.66±0.11  0.46±0.13  0.54±0.12  0.62±0.03  0.74         0.88         0.55         20/60
random_forest   tfidf      unigram  0.65±0.09  0.63±0.14  0.64±0.17  0.61±0.10  0.64±0.09  0.65         0.81         0.55         14/60
random_forest   tfidf      bigram   0.67±0.09  0.64±0.14  0.66±0.16  0.62±0.09  0.65±0.08  0.64         0.83         0.58         9/60
random_forest   count      unigram  0.67±0.07  0.62±0.12  0.69±0.13  0.64±0.07  0.66±0.06  0.61         0.78         0.64         11/60
random_forest   count      bigram   0.68±0.08  0.64±0.10  0.68±0.14  0.64±0.07  0.66±0.07  0.63         0.80         0.62         10/60
mlp             tfidf      unigram  0.47±0.17  0.38±0.23  0.69±0.37  0.46±0.25  0.41±0.21  0.46         0.44         0.46         0/60
mlp             tfidf      bigram   0.53±0.17  0.56±0.19  0.78±0.20  0.59±0.09  0.49±0.21  0.41         0.46         0.67         25/60
mlp             count      unigram  0.51±0.15  0.52±0.19  0.78±0.20  0.57±0.09  0.47±0.18  0.37         0.42         0.68         54/60
mlp             count      bigram   0.60±0.15  0.59±0.17  0.73±0.15  0.62±0.07  0.57±0.17  0.52         0.60         0.65         22/60

Out-of-fold recall by source: rec:goemo = goemotions_neutral, rec:happydb = happydb, rec:reddit = reddit_depression.
Neutral probe: sentences predicted depressed (ideal 0).
Caveat: these numbers measure how well a model separates these sources of text, not whether anyone is depressed.
Groups for the Reddit text are paragraph-level (see the data card), so leakage between train and test is reduced, not eliminated.
```

How to read it:

- Accuracy and F1 of about 0.6 to 0.7 are far from the 0.8 to 0.87 that earlier
  single-split numbers suggested, and the spread between folds is large (a few
  big Reddit paragraphs make some folds much harder than others).
- Even when separating the sources works, the model is not detecting depression.
  Every non-MLP model calls between 9 and 33 of the 60 neutral everyday sentences
  depressed. The MLP rows are unstable: `mlp tfidf unigram` scores 0/60, but its
  predictions are close to chance (per-source recall about 0.45, accuracy 0.47) and
  vary hugely between folds, so that 0/60 says nothing good about it.
- The happy-moment source is the easy one (recall 0.78 to 0.90 for the SVM,
  multinomial NB and random forest rows); the neutral Reddit comments are the
  harder one (0.59 to 0.72 for the same rows), as expected once "not depressed"
  stops meaning "happy".
- A fold in which the model predicts no depressed documents at all counts its
  precision as 0 (scikit-learn's `zero_division=0`), which pulls the mean precision down.
- Groups for the Reddit text are paragraph-level (see the data card), so leakage
  between train and test is **reduced, not eliminated**, and these numbers are
  probably still somewhat optimistic.
- These numbers measure how well a model separates these sources of text, not
  whether anyone is depressed.

You can check a single neutral sentence yourself:

```bash
echo "My manager scheduled a meeting about the quarterly budget on Tuesday." > neutral.txt
lisa research predict neutral.txt
```

Earlier versions of this README showed an accuracy table (about 0.8 to 0.87)
from a single split of 30 test documents per class, with the vectorizer fitted
on the test documents too. Those numbers are gone.

### Your own data

`--data PATH` (on `train`, `predict` and `evaluate`) uses only your CSV (`text`,
`label`, optional `group`) instead of the bundled corpora, for example licensed
research data. Nothing from it is stored except the trained model, which is
cached under a file name containing a short hash of your data, separate from the
bundled-data models. Your data is used as it is: unlike the bundled corpora it is
not class-balanced and no rows are dropped (apart from exact duplicates), so
precision depends on your class ratio (with few depressed rows, a model that
finds some of them still has low precision) and accuracy can look high just from
predicting the bigger class. Training again on a changed file removes the older
cached model for the same settings. **Do not share that model** if your data is restricted: its
vocabulary can contain words from your text. See the
[data card](src/lisa_companion/research/data/README.md#bring-your-own-data).

Full details, sources, licensing and known biases:
[`src/lisa_companion/research/data/README.md`](src/lisa_companion/research/data/README.md).

### Command-line options

`lisa chat`:

| Option   | Description                                                             | Default  |
| -------- | ----------------------------------------------------------------------- | -------- |
| `--save` | Save your messages to this new file when you finish (never overwrites)  | *(none)* |
| `--country` | Country code (`US`, `CA`, `GB`, `IE`, `AU`, `IN`) for local helplines in the crisis message | *(US and findahelpline.com)* |
| `--engine` | `eliza` (built-in) or `ollama` (a model on this computer; see below)  | `eliza`  |
| `--llm-model` | Ollama model name, with `--engine ollama`                           | `llama3.2` |
| `--ollama-url` | Ollama server address; anything not on this computer is refused    | `http://localhost:11434` |
| `--allow-remote-llm` | Allow a server on another computer (https only). Your messages leave this computer | off |
`lisa checkin`:

| Option      | Choices / description                                             | Default  |
| ----------- | ----------------------------------------------------------------- | -------- |
| `--measure` | `phq9`, `gad7`, `phq2`                                            | `phq9`   |
| `--country` | Country code for helplines; an unknown code gives the generic message | *(US and findahelpline.com)* |
| `--save`    | After the results, offer to save them to the encrypted history | off |

`lisa history show`, `export OUT`, `passphrase` and `delete`:

| Option      | Description                                                            | Default |
| ----------- | ---------------------------------------------------------------------- | ------- |
| `--measure` | `show` only: `phq9`, `gad7`, `phq2` | *(all)* |
| `--country` | `show` only: country code for helplines, shown if any result reported self-harm | *(US and findahelpline.com)* |
| `--yes`     | `delete` only: skip typing `DELETE` | off |

Set `LISA_DATA_DIR` (an absolute path) to keep the history somewhere else. An
existing directory must already be private (`chmod 700`); Lisa does not change it.
Coming from moodcheck: `MOODCHECK_DATA_DIR` still works (with a deprecation warning), and an
existing `moodcheck` directory with a `history.mcv` file keeps being used, so your history stays.
Passphrases are only ever typed at the hidden prompt in an interactive terminal.

`lisa web` (needs `pip install '.[web]'`; always listens on `127.0.0.1` only):

| Option      | Description                                                            | Default |
| ----------- | ---------------------------------------------------------------------- | ------- |
| `--port`    | Port to listen on (1 to 65535)                                         | `8501`  |
| `--country` | Country code to start with; it can be changed in the app              | *(US)* |
| `--engine`, `--llm-model`, `--ollama-url`, `--allow-remote-llm` | Same as `lisa chat` | `eliza` |

`lisa research train`, `lisa research predict FILE` and
`lisa research evaluate`:

| Option         | Choices                                                          | Default   |
| -------------- | ---------------------------------------------------------------- | --------- |
| `--model`      | `svm`, `multinomial_nb`, `gaussian_nb`, `random_forest`, `mlp`   | `svm`     |
| `--vectorizer` | `tfidf`, `count`                                                 | `tfidf`   |
| `--ngram`      | `unigram`, `bigram`                                              | `unigram` |
| `--data`       | Path to your own CSV (`text`, `label`[, `group`]); `train`, `predict` and `evaluate` | *(bundled corpora)* |

`lisa research evaluate` only:

| Option         | Description                                                                 | Default |
| -------------- | --------------------------------------------------------------------------- | ------- |
| `--folds`      | Number of cross-validation folds (2 to 20; fewer are used, and reported, if the data cannot support that many) | `5` |
| `--all-models` | Evaluate every model, vectorizer and ngram combination in one table (under a minute on a laptop); cannot be combined with `--model`, `--vectorizer` or `--ngram` | off |

## Roadmap

The project is moving towards a safe check-in companion. See the
[improvement plan](plans/pending/improvement-plan.md) for details.

1. ~~A validated questionnaire (PHQ-9) for the actual check-in result, with
   plain-language guidance and crisis resources.~~ Done: `lisa checkin`.
   Saving results is opt-in: `lisa checkin --save` (encrypted history).
2. An honest research mode, as described above.
3. Optional better conversation through a self-hosted LLM (Ollama on
   `localhost`). No cloud APIs.
4. ~~A local web interface (Streamlit).~~ Done: `lisa web`.

## Data and licensing

The code is released under the [MIT License](LICENSE). **The corpora in
`src/lisa_companion/research/data/` are not**: one is verbatim Reddit posts used
without their authors' consent, and the other is a slice of HappyDB, which states
no license. For this reason the package is marked `Private :: Do Not Upload` and
is not published to PyPI. See the [data card](src/lisa_companion/research/data/README.md).

## Project history

Started in 2018 as a university NLP project. The original report is in git
history:
[`report.pdf`](https://github.com/rohitgollarahalli/lisa/blob/f00e128b2bf75694236be5dc146c80f27d3bbd46/report.pdf).
Its accuracy claims predate the data card and should be read with the caveats
above.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) for setup, linting, type-checking and
tests, and [CHANGELOG.md](CHANGELOG.md) for changes.
