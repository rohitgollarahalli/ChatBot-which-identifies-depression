# Privacy: what Lisa stores, where, and how to remove it

Lisa runs on your computer. It has no accounts, no server of its own, no telemetry
and no analytics. This page lists everything it can write to disk and every network
connection it can make.

## What is stored, per feature

| Feature | Stored by default | If you opt in | Where, and in what form |
| --- | --- | --- | --- |
| `lisa chat` | Nothing | `--save PATH`: what you typed, one message per line | The path you give. Plain text, not encrypted, created readable only by you (mode 0600). Never overwrites an existing file. Nothing is saved if you typed fewer than 31 words. |
| `lisa checkin` | Nothing | `--save`: the result (measure, UTC time, your answers, total, band label, whether item 9 was above zero, the difficulty answer) | `history.lisa` in the data directory (below). Encrypted with a passphrase you choose. No chat text is ever put in it. |
| `lisa history ...` | Nothing new | `export OUT` writes a new plaintext JSON file | Only the file you name; it is not encrypted. |
| `lisa research ...` | A trained model and a small JSON file describing it | Same, trained on `--data` if you pass your own CSV | The cache directory (below). Models hold learned word weights, not your documents, but a model trained on your own CSV can contain words and phrases from it: do not share it unless your data agreement allows it. |
| `lisa chat --engine ollama` | Nothing on disk | — | Your messages and the last six exchanges are sent to the Ollama server, which must be on this computer (loopback address, checked before every request) unless you pass `--allow-remote-llm` (https only). Lisa keeps the conversation in memory only; what the Ollama server itself logs is up to its own settings. No cloud APIs. |
| `lisa web` | Nothing. The chat and your answers stay in the memory of the running server for as long as the browser session lasts | Saving a check-in result (same file as `checkin --save`); "Delete my history" removes it | `history.lisa` in the data directory, encrypted with a passphrase you choose. The server listens on `127.0.0.1` only (there is no option to change that) and answers only requests addressed to `127.0.0.1`, `localhost` or `[::1]` on its port (see below); the unlocked history is forgotten after 10 idle minutes (the open page checks every 15 seconds, so an untouched tab locks too); deleting needs the passphrase; Streamlit's usage statistics are off (`browser.gatherUsageStats=false`) and nothing else is written. With `--engine ollama` the same rules as `chat --engine ollama` apply. |

Without `--save` (or, in the web app, without saving a result), a check-in or chat writes nothing to disk. Quitting, Ctrl-C and end of
input also leave nothing behind.

## Network use

- No telemetry, no analytics, no update checks, no crash reports.
- The only network use is a one-time download of NLTK's small `stopwords` list the first
  time research mode runs. If it fails, a built-in shorter list is used. The download
  sends no text of yours.
- `lisa web` serves pages only to this computer (`127.0.0.1`), with Streamlit's usage
  statistics switched off, XSRF protection on and uploads limited to 1 MB (the app has no
  upload). The browser loads the app's own scripts from that local server.
- Why the app checks the Host header: a website you visit can trick your browser into
  treating the name of its own site as if it were your computer ("DNS rebinding"): the
  site's name suddenly points to `127.0.0.1`, and its page can then talk to local programs
  as if it were you, even though they listen on this computer only. Such requests still
  carry the other site's name, so the app refuses to show anything but a short note unless
  the name is `127.0.0.1`, `localhost` or `[::1]` with the right port. If you see that note
  in a page you opened yourself, use the address it shows.
- With `--engine ollama`, messages go to the Ollama server on this computer. Proxy
  settings are ignored and redirects are refused, so they cannot be sent elsewhere by
  accident. A server on another computer needs `--allow-remote-llm` and https.

## How this is checked

The claims above are tested, not just written down.
[`tests/test_no_network.py`](../tests/test_no_network.py) switches on a guard (`network_guard`
in `tests/conftest.py`) that watches the test's own Python process through the standard
library's audit events. While it is on, these are recorded and refused:

- connecting a network socket, and sending a datagram on one;
- looking up a host name, including the lookup `connect` or `sendto` would do on a name (the
  exact name `localhost` and plain addresses are not counted; spellings such as `127.1` and
  `localhost.` are deliberately treated as non-local, so a test must write the address out);
- starting a program or process: `subprocess`, `os.system`, exec, spawn, fork, `pty` and
  `multiprocessing`;
- loading native code with `ctypes` and looking up a function in it (`CDLL(...)`, attribute
  lookups, `dlsym`). The one exemption: while Python is importing a module, merely loading a
  library is allowed, because numpy does that when it is first imported.

ctypes blocking is best effort. Audit hooks never see a call made through a function pointer,
so the guard works by refusing the lookup that produces the pointer. Native code that was
already loaded, or a pointer obtained some other way, is not caught.

Unix sockets are not counted. The guard does not cover third-party C extensions that open
sockets on their own, connections opened before the guard started, or threads that outlive the
test. It is a test, not a sandbox, and it does not cover what an Ollama server or your
operating system does on its own.

With the guard on, the tests run `lisa chat` (normal and crisis lines), all four check-in
measures, `lisa breathe`, `lisa safety-plan` (create, show, edit, delete), the crisis offer of
the safety plan in chat and check-in, `lisa helplines`, `lisa history show` and `export`, and
`lisa report`, and require zero attempts. Only the default preview of `lisa remind` runs under the guard;
`--install` runs your own `systemctl` or `launchctl`, which is local, and it is off unless you ask. The web app is run through Streamlit's test harness
(`AppTest`), which
runs Lisa's app code but not the web server; that Streamlit's usage statistics are off is
ensured by the flag `lisa web` passes (`--browser.gatherUsageStats false`, tested in
`tests/test_web_cli.py`), not by this test. Other tests show that with `--engine ollama` the
only address contacted is the one you configured (`http://localhost:11434` by default) and that
a remote address is refused before any connection.

The one place Lisa itself reaches out in the default setup is research mode's stop-word
download. A test shows it is attempted once per run, for the single host
`raw.githubusercontent.com`, and that the only argument Lisa gives NLTK is the fixed package
name `stopwords`, so none of your text is passed to it. We have not inspected the bytes NLTK
puts in its own request, so we do not claim more than that. If the download fails, a built-in
word list is used (also tested).

To check it yourself, install the dev tools (`pip install -r requirements-dev.txt`) and run
`pytest tests/test_no_network.py`. To check from outside Python, run `lisa chat` with the
network off (Wi-Fi switched off, or on Linux `unshare -rn lisa chat`, if your kernel allows
unprivileged user namespaces).

## Where the files are

- Data directory (check-in history): `$LISA_DATA_DIR` if set; otherwise
  `$XDG_DATA_HOME/lisa` or `~/.local/share/lisa` on Linux,
  `~/Library/Application Support/lisa` on macOS, `%APPDATA%\lisa` on Windows.
  `LISA_DATA_DIR` must be an absolute path. A directory Lisa creates is readable
  only by you (0700). An existing one is never changed: Lisa refuses to use it if it is
  a symbolic link, belongs to another user, or other users can read it (it tells you to run
  `chmod 700`). These mode and ownership checks exist on Linux and macOS only. On Windows
  they are not done: protection relies on the default permissions of your user profile
  folder (`%APPDATA%`), so keep the directory inside your profile.
  Coming from moodcheck (the earlier name): `MOODCHECK_DATA_DIR` is still read, with a
  deprecation warning, when `LISA_DATA_DIR` is not set. If no `lisa` data directory exists but
  a `moodcheck` one does, Lisa keeps using it, and a `history.mcv` file in it is opened as
  before. Nothing is moved or deleted for you; to switch, move the file to `lisa/history.lisa`.
- Cache directory (research models): `$XDG_CACHE_HOME/lisa` or `~/.cache/lisa`
  (`%LOCALAPPDATA%\lisa` on Windows).
- Transcripts: wherever you told `chat --save` to put them.

## How the history is protected

The history file starts with a small readable header (format version, key-derivation
method and settings, salt, nonce), followed by the encrypted records. The key comes from
your passphrase with Argon2id
([`cryptography` docs](https://cryptography.io/en/latest/hazmat/primitives/key-derivation-functions/)),
using the second recommended setting of
[RFC 9106, section 4](https://www.rfc-editor.org/rfc/rfc9106#section-4)
(16-byte salt, 32-byte key, 3 iterations, 4 lanes, 64 MiB of memory). If the system's
OpenSSL lacks Argon2id, scrypt is used (n=2^17, r=8, p=1) and the header says so. The
data is encrypted with AES-256-GCM
([docs](https://cryptography.io/en/latest/hazmat/primitives/aead/)); the header is
authenticated, so editing the file is detected. A second key, split from the first with
HKDF-SHA256, is used for the quick wrong-passphrase check, so a header edit and a wrong
passphrase give the same message. Each write uses a fresh random nonce and replaces the
file atomically; writes take a lock so two Lisa commands do not lose each other's
results. A file that cannot be decrypted is never overwritten.

- Passphrases (at least 8 characters that are not spaces) are typed at a prompt that does
  not echo, and only when input is an interactive terminal; otherwise Lisa refuses.
  They are never accepted on the command line or from environment variables, so they do not
  end up in shell history or process lists.
- **There is no recovery.** If you forget the passphrase, nobody can read the history.

## Threat model, in plain words

It protects against: someone who copies or finds the history file (a lost laptop, a backup
or cloud-sync folder, a shared computer's disk) and does not know your passphrase.

It does not protect against:

- Rollback, deletion or substitution. Tamper detection covers edits to the file. It does
  not notice someone putting back an older copy of the file, deleting it, or swapping in a
  different history made with the same passphrase.
- Malware, or another person, on your computer while it is unlocked or while you are
  typing the passphrase.
- A weak or reused passphrase. Argon2id slows guessing; it cannot save a guessable
  passphrase. Use a long one.
- Someone who watches you or has your passphrase.
- Copies that already exist: the plaintext export, the screen, terminal scrollback, and
  `chat --save` transcripts, which are not encrypted.
- Anyone learning that a history file exists, its size, or when it was last changed.

## Delete everything

```bash
lisa history delete              # asks you to type DELETE; --yes skips the question
rm -r ~/.cache/lisa              # research models (path as above for your system)
rm -r ~/.cache/moodcheck         # only if you used the program under its old name, moodcheck
rm ~/talk.txt                         # any transcript you saved, and any history export
```

If you used moodcheck before, also check for an old `moodcheck` data directory next to the
`lisa` one (see "Where the files are"); `history delete` removes `history.mcv` there too.
`history delete` overwrites the file once with random bytes, flushes it to disk, removes
it, and removes the directory if it is empty. That does not guarantee the old bytes are
gone: every save writes a new file, so blocks of earlier versions can stay on disk until the
file system reuses them, and SSDs, journaling and snapshot file systems, and backups can keep
copies. `history delete` and a passphrase change cannot remove those. Full-disk encryption is
the dependable protection. To remove the program itself, run
`pip uninstall lisa-companion`.

Lisa is not a medical device, and a saved score is a screening result, not a diagnosis.
For the regulated-setting view, see [clinical-deployment.md](clinical-deployment.md).
