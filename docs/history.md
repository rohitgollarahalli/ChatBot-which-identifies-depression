# Encrypted history

`lisa checkin --save` asks, after your results, whether to keep them. The first time
it creates an encrypted history file on your computer, protected by a passphrase you
choose (at least 8 characters that are not spaces, typed twice at a hidden prompt, and only in an
interactive terminal: Lisa refuses when input is piped, so the passphrase is never shown). **There is no recovery: if you
forget the passphrase, the history cannot be read.** Only results are stored (measure,
time, answers, total, band, the self-harm flag, the difficulty answer), never chat text.

```bash
lisa history show [--measure phq9|gad7|phq2|who5] [--country GB]   # dated list and a text trend
lisa history export results.json    # NEW plaintext JSON file (not encrypted)
lisa history passphrase             # change the passphrase
lisa history delete                 # asks you to type DELETE (or use --yes); also removes a safety plan saved in the file
```

The file is encrypted with AES-256-GCM using a key from Argon2id. Details, the threat model
and how to delete everything: [docs/privacy.md](privacy.md).

## Report for a professional

```bash
lisa report                                   # show the summary on screen only
lisa report --since 2026-10-01                # only results on or after this date (UTC)
lisa report --out summary.html                # printable, self-contained web page
lisa report --out summary.md --country GB     # Markdown; helplines for a country
```

`lisa report` asks for your history passphrase, then builds a short page you can bring to an
appointment: the dated scores for each of the PHQ-9, GAD-7, PHQ-2 and WHO-5 with their severity
band (the WHO-5 is also shown as a 0-100 percentage and marked "higher = better wellbeing",
the opposite of the symptom scales, where higher means more symptoms), the trend when
there are two or more results, and the same band ranges Lisa uses everywhere else. If PHQ-9
item 9 (thoughts of being better off dead or of hurting yourself) was ever answered above 0,
that is listed first, with helplines. This looks at every saved result, so `--since` never
hides it; older ones are marked "before this period", and the page says how many earlier
results were left out. The page says plainly that
it is a screening result, not a diagnosis.

- Nothing is written unless you pass `--out FILE`. A `.html` name makes the web page,
  anything else Markdown; `--format md|html` overrides that. The HTML has no scripts, fonts,
  images or links, so it opens offline and prints cleanly.
- **The written file is NOT encrypted.** Lisa warns you each time. Keep it private and
  delete it when you are done.
- An existing file is never replaced unless you add `--force`. Lisa will not write inside its own history folder.
- No network is used.
