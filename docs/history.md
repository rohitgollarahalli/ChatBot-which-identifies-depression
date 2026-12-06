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
lisa history delete                 # asks you to type DELETE (or use --yes)
```

The file is encrypted with AES-256-GCM using a key from Argon2id. Details, the threat model
and how to delete everything: [docs/privacy.md](privacy.md).
