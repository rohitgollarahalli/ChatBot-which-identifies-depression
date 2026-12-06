"""The interactive chat loop."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from lisa_companion.conversation.engine import Engine, Reply
from lisa_companion.helplines import crisis_message, crisis_reminder
from lisa_companion.safety import DISCLAIMER, is_crisis
from lisa_companion.storage import TRANSCRIPT_HEADER, TranscriptSaveError, save_transcript

CrisisHook = Callable[[Callable[[str], str], Callable[[str], None]], str | None]

# What an undecodable byte becomes when input is read with errors="replace".
_UNREADABLE = "\ufffd"

# When saving, wait for this many words so the transcript has enough text to be useful.
MIN_WORDS = 31
EXIT_COMMAND = "good-bye"
INTRO = "Hi, I'm Lisa."  # that Lisa is a program, not a person, is said once, in DISCLAIMER
# Same limit as the web app. A longer message is still crisis-screened in full, then
# the user is asked to send it in shorter pieces (never silently cut, #55).
MAX_MESSAGE_CHARS = 2000  # the web app imports this
TOO_LONG = (
    f"That message is longer than {MAX_MESSAGE_CHARS} characters, so I did not read it as a "
    "conversation turn. Please send it in shorter pieces."
)
CHECKIN_HINT = "If you would like a short, validated questionnaire, run: lisa checkin"


def needs_crisis_reply(message: str) -> bool:
    """Screen a message, also trying the likely readings of undecodable characters."""
    readings = {message, message.replace(_UNREADABLE, ""), message.replace(_UNREADABLE, "'")}
    return any(is_crisis(reading) for reading in readings)


def _run_hook(
    hook: CrisisHook, read: Callable[[str], str], write: Callable[[str], None]
) -> str | None:
    """Run the crisis hook. It is an extra: nothing it does may end or change the chat.
    Returns a line the hook read but did not use, if any."""
    try:
        return hook(read, write)
    except KeyboardInterrupt:
        write("")
    except Exception:  # noqa: BLE001 - the helplines were already shown; carry on
        write("")
    return None


def _enough_words(transcript: list[str]) -> bool:
    return len(" ".join(transcript).split()) >= MIN_WORDS


def _finish(save_path: Path, transcript: list[str], write: Callable[[str], None]) -> None:
    if not _enough_words(transcript):
        write(f"Nothing was saved (fewer than {MIN_WORDS} words).")
        return
    # A header, then one message per line, so prediction can tell messages apart.
    # Other line-separator characters inside a message become spaces.
    lines = [" ".join(message.split()) for message in transcript]
    save_transcript(save_path, "\n".join([TRANSCRIPT_HEADER, *lines]) + "\n")
    write(f"\nThank you. Your responses were saved to {save_path}.")


def run(
    engine: Engine,
    read: Callable[[str], str] = input,
    write: Callable[[str], None] = print,
    save_path: Path | None = None,
    country: str | None = None,
    on_crisis: CrisisHook | None = None,
) -> None:
    """Chat until the user types ``good-bye``, input ends, or they press Ctrl-C.

    Nothing is written to disk unless ``save_path`` is given. With it, the
    transcript is saved on ``good-bye`` or end of input once there are
    ``MIN_WORDS`` words; Ctrl-C discards it. An exit that saves nothing says so.
    ``country`` (a two-letter code) picks the helplines in the crisis message. ``on_crisis``,
    if given, is called with ``read`` and ``write`` once, right after the first crisis message
    (the helplines) has been shown, so it can offer the user's own safety plan. If it read a
    line from the user that was not an answer to its question, it returns that line and the
    chat treats it as the user's next message (so it is screened and answered as usual). An
    error in the hook never ends the chat. A closing line
    suggests ``lisa checkin``. Raises
    ``TranscriptSaveError`` if saving fails, after showing the crisis reminder if one is due.
    """
    transcript: list[str] = []
    crisis_seen = False
    crisis_text = crisis_message(country)
    reminder = crisis_reminder(country)
    show_hint = True
    pending: str | None = None  # a line the crisis hook read but did not use
    write(INTRO)
    write(DISCLAIMER + "\n")
    write("Please answer in full sentences rather than one or two words.")
    if save_path is None:
        write("Nothing you type is saved.")
    else:
        write(
            f"When you finish, your messages will be saved to {save_path} "
            f"if there are at least {MIN_WORDS} words. Press Ctrl-C to leave without saving."
        )
    write(f"When you'd like to finish, just type '{EXIT_COMMAND}'.")
    write("\nHello. How are you feeling today?")

    try:
        while True:
            try:
                if pending is not None:
                    message, pending = pending.strip(), None
                else:
                    message = read("> ").strip()
            except KeyboardInterrupt:
                write("")
                if save_path is not None:
                    write("Nothing was saved.")
                break
            except EOFError:
                write("")
                if save_path is not None:
                    _finish(save_path, transcript, write)
                break

            if message.lower() == EXIT_COMMAND:
                if save_path is None:
                    break
                # Never hold someone in the conversation after a crisis message.
                if crisis_seen or _enough_words(transcript):
                    _finish(save_path, transcript, write)
                    break
                write("Let's chat a little more so we can help. Tell me more about your problem.")
                continue

            if len(message) <= MAX_MESSAGE_CHARS:
                transcript.append(message)
            # Screen here too, before the engine sees the message, so the screen
            # does not depend on how an engine is written.
            try:
                if needs_crisis_reply(message):
                    reply = Reply(crisis_text, crisis=True)
                elif len(message) > MAX_MESSAGE_CHARS:
                    reply = Reply(TOO_LONG)
                else:
                    reply = engine.respond(message)
            except KeyboardInterrupt:
                # Ctrl-C while waiting for a reply ends the chat like Ctrl-C at the prompt.
                write("")
                if save_path is not None:
                    write("Nothing was saved.")
                break
            text = reply.text
            first_crisis = False
            if reply.crisis:
                # Full message once; a short reminder after, so reassurances
                # ("I'm not suicidal") don't get the same wall of text.
                text = reminder if crisis_seen else crisis_text
                first_crisis = not crisis_seen
                crisis_seen = True
            write(text)
            if reply.crisis and first_crisis and on_crisis is not None:
                pending = _run_hook(on_crisis, read, write)
    except TranscriptSaveError:
        show_hint = False  # the save failed: the error is the message, not a suggestion
        raise
    finally:
        # Before the reminder, which stays the last thing shown after a crisis.
        if show_hint:
            write(CHECKIN_HINT)
        if crisis_seen:
            write(reminder)
