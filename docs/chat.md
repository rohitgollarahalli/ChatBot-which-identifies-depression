# Chat (`lisa chat`)

```bash
lisa chat                      # talk; type good-bye to finish. Saves nothing.
lisa chat --save ~/talk.txt    # also save what you typed to a new file
lisa chat --country GB         # helplines for your country in the crisis message
export LISA_COUNTRY=GB         # the same, for every command (see checkin.md; also applies to breathe, report, history, safety-plan, web)
lisa chat --engine ollama      # a language model on this computer, see local-model.md
```

At the start, Lisa says once that it is a program, not a person and not a medical device.

With `--save`, the chat keeps going until you have typed at least 31 words, and
then `good-bye` (or Ctrl-D) saves and finishes. Ctrl-C leaves without saving. The
file must not exist yet. It starts with a header line, then has one message per
line, and `research predict` votes on each message (and each sentence within it).
Any other text file is read as ordinary prose and split into sentences.

Messages over 2000 characters (the web app's limit) are still checked in full for crisis language. If nothing is found, Lisa asks you to send them in shorter pieces, and the long text is not kept in the saved transcript.

Every message you type is screened for crisis language before anything else happens, and so
is every reply; see the Safety section of the [README](../README.md#safety).
Spaced-out letters ("k i l l") and look-alike letters from other alphabets are read as plain text before the check.
The screen is English first: besides English it only knows a short list of common phrases in German,
French, Dutch and Spanish, and misses many other ways of saying the same. A message in any
other language gets no crisis check.

- [Optional local language model](local-model.md)
- [Research mode](research.md)
