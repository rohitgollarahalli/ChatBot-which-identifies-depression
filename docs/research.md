# Research mode (`lisa research`)

> **Bundled data is in a git checkout only.** The training text (Reddit posts, a HappyDB
> slice, GoEmotions comments) has no redistribution licence, so the pip/pipx package leaves it
> out. Without a checkout, add `--data your.csv` to `train`, `predict` and `evaluate`
> (format below). With a checkout (`git clone`, then `pip install -e .`) the commands below
> work as written. The crisis screen runs first either way.

```bash
lisa research train --model svm --vectorizer tfidf --ngram unigram
lisa research predict ~/talk.txt   # any UTF-8 text file up to 512 KB works
lisa research evaluate --model svm # honest cross-validated estimate
```

`train` fits the model on all the data and saves it in your cache directory;
`predict` reuses it (or trains one the first time). `train` prints no score,
because one split says little: run `evaluate` for that. The first run downloads
NLTK's small `stopwords` list; if that fails, a built-in shorter list is used.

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
| `src/lisa_companion/screening/` | PHQ-9, GAD-7, PHQ-2 and WHO-5: wording, scoring, bands, guidance, the check-in flow |
| `src/lisa_companion/helpline_data.py` | Verified helplines per country, with sources |
| `src/lisa_companion/helplines.py` | The country-aware crisis message built from that data |
| `src/lisa_companion/conversation/` | Engine interface (screens input and output), ELIZA engine, optional local Ollama engine with ELIZA fallback, chat loop |
| `src/lisa_companion/research/` | Corpus loading, preprocessing, classifier, saved models |
| `src/lisa_companion/research/data/` | The two corpora and their [data card](../src/lisa_companion/research/data/README.md) |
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
[data card](../src/lisa_companion/research/data/README.md#bring-your-own-data).

Full details, sources, licensing and known biases:
[`src/lisa_companion/research/data/README.md`](../src/lisa_companion/research/data/README.md).

### Command-line options

`lisa chat`:

| Option   | Description                                                             | Default  |
| -------- | ----------------------------------------------------------------------- | -------- |
| `--save` | Save your messages to this new file when you finish (never overwrites)  | *(none)* |
| `--country` | Country code (`US`, `CA`, `GB`, `IE`, `AU`, `IN`, `NZ`, `DE`, `FR`, `NL`) for local helplines in the crisis message | *(US and findahelpline.com)* |
| `--engine` | `eliza` (built-in) or `ollama` (a model on this computer; see below)  | `eliza`  |
| `--llm-model` | Ollama model name, with `--engine ollama`                           | `llama3.2` |
| `--ollama-url` | Ollama server address; anything not on this computer is refused    | `http://localhost:11434` |
| `--allow-remote-llm` | Allow a server on another computer (https only). Your messages leave this computer | off |
`lisa checkin`:

| Option      | Choices / description                                             | Default  |
| ----------- | ----------------------------------------------------------------- | -------- |
| `--measure` | `phq9`, `gad7`, `phq2`, `who5`                                    | `phq9`   |
| `--country` | Country code for helplines; an unknown code gives the generic message | *(US and findahelpline.com)* |
| `--save`    | After the results, offer to save them to the encrypted history | off |

`lisa history show`, `export OUT`, `passphrase` and `delete`:

| Option      | Description                                                            | Default |
| ----------- | ---------------------------------------------------------------------- | ------- |
| `--measure` | `show` only: `phq9`, `gad7`, `phq2`, `who5` | *(all)* |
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
| `--data`       | Path to your own CSV (`text`, `label`[, `group`]); `train`, `predict` and `evaluate` | *(bundled corpora, git checkout only)* |

`lisa research evaluate` only:

| Option         | Description                                                                 | Default |
| -------------- | --------------------------------------------------------------------------- | ------- |
| `--folds`      | Number of cross-validation folds (2 to 20; fewer are used, and reported, if the data cannot support that many) | `5` |
| `--all-models` | Evaluate every model, vectorizer and ngram combination in one table (under a minute on a laptop); cannot be combined with `--model`, `--vectorizer` or `--ngram` | off |
