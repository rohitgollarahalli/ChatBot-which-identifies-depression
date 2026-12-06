# Local web app (`lisa web`)

A browser interface to the same chat, check-in and encrypted history. It runs on your
computer only: the server listens on `127.0.0.1` (there is no option to change that),
Streamlit's usage statistics are turned off, and nothing is saved unless you choose to
save a check-in result.

```bash
pip install '.[web]'     # adds Streamlit; the core install does not need it
lisa web            # then open http://127.0.0.1:8501
lisa web --port 8600 --country GB --engine ollama
```

- The starting country is `--country`, else `LISA_COUNTRY`, else the US.
- **Always visible:** a "If you're struggling right now" box with helplines for the country
  you pick (US by default), the not-a-diagnosis note and a "your data stays on this
  computer" notice, on every page.
- **Chat:** every message goes through the same crisis screen as `lisa chat`; the
  conversation lives only in the open browser session ("Clear conversation" empties it).
  "I'm done" shows a short goodbye. If a crisis message came up in the chat (even if you
  cleared it since), or you answered the check-in's self-harm question above "Not at all"
  at any point in this browser session, it also shows the same short helplines line for
  the chosen country that `lisa chat` ends with. It clears and saves nothing; "Clear
  conversation" afterwards removes the goodbye and the line along with the chat.
- **Check-in:** PHQ-9, GAD-7, PHQ-2 or WHO-5, all questions on one page with nothing pre-selected, kept if you visit another page and come back. If
  you answer the self-harm question (PHQ-9 item 9) above "Not at all", help is shown right
  below it, before you submit, and again at the top and bottom of the results. The results
  use the same wording as `lisa checkin`. Because every question is on one page you can change
  any answer at any time; "Change my answers" on the result takes you back to the questions with
  all answers kept (it is not offered once the result is saved). The result uses your final
  answers. Help that was shown stays shown: if you change the self-harm answer to "Not at all",
  the help box stays on the page, and the result is the normal one followed by a short helpline
  reminder, as in `lisa checkin` (its `b` key does the same one question at a time). This is
  remembered per questionnaire; starting a new check-in or taking the follow-up PHQ-9 clears it.
- **Save and History:** "Save to my encrypted history" asks for a passphrase and uses the
  same encrypted file as `lisa checkin --save`. History unlocks with that passphrase for
  the open session only ("Lock" forgets it, and it locks itself after 10 minutes without
  activity), shows a table, a chart per measure and the trend, and deletes the file after you
  type `DELETE` and prove you have the passphrase (unlocked history, or type it).
- **Idle lock:** the open page checks the clock every 15 seconds, so an untouched tab
  locks too, within about 10 minutes and 15 seconds (a browser may slow the timer of a
  hidden tab, so it can take a little longer). Clicking or sending something restarts the
  clock; typing a draft you have not sent does not, because the server cannot see it.
  Locking hides the records and forgets the key; the chat, check-in answers and the page
  you are on stay as they are. If the tab is closed the timer cannot run; the key lives only in the server's memory for
  that session. While the computer sleeps nothing runs; on Linux that time counts as idle,
  so the first check after waking locks, on other systems it may not be counted.
- **Only reachable as this computer:** besides listening on `127.0.0.1` only, the app checks
  the request's Host header and shows nothing but a short "open it at
  http://127.0.0.1:PORT" note (and the helplines) unless the page was opened as
  `127.0.0.1:PORT`, `localhost:PORT` or `[::1]:PORT`. This blocks DNS-rebinding attacks from
  other websites ([details](privacy.md)). The launcher also runs Streamlit from an empty
  directory and ignores `STREAMLIT_*` environment variables, so stray configuration files do
  not change these settings.

Every input has a visible label, except the chat box, which Streamlit's `st.chat_input` only
lets carry placeholder text ("Type a message"). Nothing relies on colour alone, but the app
has not been audited with assistive technology: please report problems.
