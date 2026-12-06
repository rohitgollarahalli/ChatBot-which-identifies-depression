"""Command-line wiring. Heavy modules (scikit-learn, nltk) are imported lazily."""

from __future__ import annotations

import argparse
import io
import os
import sys
from collections.abc import Callable
from datetime import date
from pathlib import Path

from lisa_companion import __version__
from lisa_companion.helplines import COUNTRIES, crisis_reminder, helpline_lines, normalize_country
from lisa_companion.research.config import MODEL_NAMES, NGRAM_NAMES, VECTORIZER_NAMES, ModelConfig
from lisa_companion.research.corpus import (
    UserDataError,
    UserFile,
    corpus_sha256,
    read_user_file,
)
from lisa_companion.safety import CRISIS_MESSAGE, CRISIS_REMINDER, is_crisis
from lisa_companion.screening.flow import run_checkin_outcome
from lisa_companion.screening.measures import MEASURES

MAX_FOLDS = 20
MAX_CLASSIFY_BYTES = 512 * 1024

RESEARCH_NOTE = (
    "Research mode is an educational exercise in text classification. It is not a "
    "screening tool and cannot tell you whether anyone is depressed."
)

_CODES = ", ".join(COUNTRIES)  # generated: adding a country needs one edit


def _err(message: str) -> None:
    print(f"lisa: {message}", file=sys.stderr)


def _add_model_options(parser: argparse.ArgumentParser, default: bool = True) -> None:
    parser.add_argument("--model", choices=MODEL_NAMES, default="svm" if default else None)
    parser.add_argument(
        "--vectorizer", choices=VECTORIZER_NAMES, default="tfidf" if default else None
    )
    parser.add_argument("--ngram", choices=NGRAM_NAMES, default="unigram" if default else None)


def _add_data_option(parser: argparse.ArgumentParser, what: str) -> None:
    parser.add_argument(
        "--data",
        type=Path,
        metavar="PATH",
        help=f"{what} your own CSV (columns text, label[, group]) instead of the bundled "
        "corpora. Models trained on it are cached under a separate name and must not be "
        "shared if the data is restricted.",
    )


def _add_engine_options(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--engine",
        choices=("eliza", "ollama"),
        default="eliza",
        help="eliza: simple built-in reflection (default). ollama: a language model "
        "running on this computer through Ollama (see docs/local-model.md).",
    )
    parser.add_argument(
        "--llm-model",
        default="llama3.2",
        metavar="NAME",
        help="Ollama model to use with --engine ollama (default llama3.2).",
    )
    parser.add_argument(
        "--ollama-url",
        default="http://localhost:11434",
        metavar="URL",
        help="Ollama server address (default http://localhost:11434). Anything not on this "
        "computer is refused unless --allow-remote-llm is given.",
    )
    parser.add_argument(
        "--allow-remote-llm",
        action="store_true",
        help="Allow an Ollama server on another computer (https only). Your messages "
        "will leave this computer.",
    )


def _rounds(value: str) -> int:
    try:
        number = int(value)
    except ValueError:
        number = 0
    if number < 1:
        raise argparse.ArgumentTypeError("must be a whole number, 1 or more")
    return number


def _since_date(value: str) -> date:
    from lisa_companion.report import parse_since

    try:
        return parse_since(value)
    except ValueError:
        raise argparse.ArgumentTypeError(f"{value!r} is not a date; use YYYY-MM-DD") from None


def _port(value: str) -> int:
    try:
        port = int(value)
    except ValueError:
        raise argparse.ArgumentTypeError(f"{value!r} is not a whole number") from None
    if not 1 <= port <= 65535:
        raise argparse.ArgumentTypeError("must be from 1 to 65535")
    return port


def _folds(value: str) -> int:
    try:
        folds = int(value)
    except ValueError:
        raise argparse.ArgumentTypeError(f"{value!r} is not a whole number") from None
    if folds < 2:
        raise argparse.ArgumentTypeError("must be at least 2")
    if folds > MAX_FOLDS:
        raise argparse.ArgumentTypeError(f"must be at most {MAX_FOLDS}")
    return folds


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="lisa",
        description="A reflective chatbot with a crisis-language safety screen. "
        "Not a medical device.",
    )
    parser.add_argument("--version", action="version", version=f"lisa {__version__}")
    commands = parser.add_subparsers(dest="command", required=True)

    chat = commands.add_parser("chat", help="Have a conversation with the chatbot.")
    chat.add_argument(
        "--save",
        type=Path,
        metavar="PATH",
        help="Save what you type to PATH when you finish. Off by default: without this "
        "option nothing is written to disk. Refuses to overwrite an existing file.",
    )

    _add_engine_options(chat)
    chat.add_argument(
        "--country",
        metavar="CC",
        help=f"Two-letter country code ({_CODES}) for local helplines in the "
        "crisis message. Other codes give the generic message.",
    )

    helplines = commands.add_parser(
        "helplines",
        help="Show helplines for your country, without asking anything.",
        description="Show the helplines Lisa has verified. Nothing is asked or saved. "
        "Lisa is not a crisis service.",
    )
    helplines.add_argument(
        "--country",
        metavar="CC",
        help=f"Two-letter country code ({_CODES}). Without it, the US line "
        "and a pointer to https://findahelpline.com are shown.",
    )

    checkin = commands.add_parser(
        "checkin",
        help="Answer a validated screening questionnaire (PHQ-9, GAD-7, PHQ-2 or WHO-5).",
        description="A short screening questionnaire with plain-language guidance. It is a "
        "screening score, not a diagnosis. Nothing is saved unless you use --save.",
    )
    checkin.add_argument("--measure", choices=sorted(MEASURES), default="phq9")
    checkin.add_argument(
        "--country",
        metavar="CC",
        help=f"Two-letter country code ({_CODES}) for local helplines.",
    )
    checkin.add_argument(
        "--save",
        action="store_true",
        help="After the results, offer to save them to an encrypted, passphrase-protected "
        "history on this computer. Off by default: without it nothing is written to disk.",
    )

    history = commands.add_parser(
        "history",
        help="Show or manage your saved check-in history (encrypted).",
        description="Your saved check-in results, encrypted with a passphrase you choose. "
        "There is no passphrase recovery. Results are screening scores, not diagnoses.",
    )
    history_commands = history.add_subparsers(dest="history_command", required=True)
    show = history_commands.add_parser("show", help="List saved results and the trend.")
    show.add_argument("--measure", choices=sorted(MEASURES), help="Only this measure.")
    show.add_argument(
        "--country",
        metavar="CC",
        help="Two-letter country code for helplines, shown if any result reported self-harm.",
    )
    export = history_commands.add_parser(
        "export", help="Write the history to a new PLAINTEXT JSON file (not encrypted)."
    )
    export.add_argument("out", type=Path, metavar="OUT", help="New file; must not exist.")
    history_commands.add_parser("passphrase", help="Change the passphrase.")
    delete = history_commands.add_parser("delete", help="Overwrite and remove the saved history.")
    delete.add_argument("--yes", action="store_true", help="Do not ask for confirmation.")

    plan = commands.add_parser(
        "safety-plan",
        help="Write, show or delete your own personal safety plan (encrypted).",
        description="Write a personal safety plan in your own words, in the style of the "
        "Stanley-Brown Safety Planning Intervention. It is stored encrypted with the same "
        "passphrase as your history, and Lisa can show it when the crisis screen fires. "
        "Lisa is not a crisis service and gives no advice beyond what you write.",
    )
    plan_commands = plan.add_subparsers(dest="plan_command", required=True)
    for name, text in (
        ("create", "Write a new safety plan, part by part (any part can be skipped)."),
        ("edit", "Change your saved safety plan."),
        ("show", "Show your saved safety plan."),
    ):
        sub = plan_commands.add_parser(name, help=text)
        sub.add_argument(
            "--country",
            metavar="CC",
            help=f"Two-letter country code ({_CODES}) for the helplines listed in the plan.",
        )
    plan_delete = plan_commands.add_parser("delete", help="Overwrite and remove the safety plan.")
    plan_delete.add_argument("--yes", action="store_true", help="Do not ask for confirmation.")

    report = commands.add_parser(
        "report",
        help="Make a one-page summary of your saved results to show a professional.",
        description="Reads your encrypted history (passphrase needed) and prints a summary, "
        "or writes it with --out. A written file is NOT encrypted. Results are screening "
        "scores, not diagnoses.",
    )
    report.add_argument(
        "--since",
        type=_since_date,
        metavar="YYYY-MM-DD",
        help="Only results on or after this date (UTC).",
    )
    report.add_argument(
        "--out",
        type=Path,
        metavar="FILE",
        help="Write the report to this new file (.html makes a printable web page, anything "
        "else Markdown). Without it the report is only shown on screen.",
    )
    report.add_argument(
        "--format", choices=("md", "html"), help="Force the format instead of using the file name."
    )
    report.add_argument("--force", action="store_true", help="Replace --out if it exists.")
    report.add_argument(
        "--country",
        metavar="CC",
        help="Two-letter country code for the helplines listed on the page.",
    )

    breathe = commands.add_parser(
        "breathe",
        help="A guided breathing or grounding exercise (nothing is saved).",
        description="A short guided exercise with a plain-text countdown. It may help you feel "
        "calmer; it is not a treatment. Press Ctrl-C at any time to stop.",
    )
    breathe.add_argument(
        "exercise",
        nargs="?",
        default="calm",
        choices=("calm", "box", "4-7-8", "grounding"),
        help="calm (NHS, the default), box (4-4-4-4), 4-7-8, or grounding (5-4-3-2-1).",
    )
    breathe.add_argument(
        "--rounds",
        type=_rounds,
        metavar="N",
        help="Number of breaths (default depends on exercise).",
    )
    breathe.add_argument(
        "--no-animation",
        action="store_true",
        help="One line per step instead of a live countdown (better for screen readers).",
    )
    breathe.add_argument(
        "--country", metavar="CC", help="Two-letter country code for the helplines reminder."
    )

    remind = commands.add_parser(
        "remind",
        help="Opt-in local check-in reminder (shows what it would do unless --install).",
        description="Prints a local reminder setup and changes nothing unless you pass "
        "--install. It is one scheduled desktop notification from your own computer: no "
        "network, no account, no background process of Lisa's. Turn it off with --off.",
    )
    remind.add_argument(
        "--every",
        default="2w",
        metavar="1w|2w|4w",
        help="1w weekly, 2w twice a month (default), 4w monthly.",
    )
    remind.add_argument(
        "--platform",
        choices=("linux", "macos", "windows"),
        help="Preview the setup for another system. --install and --off only work for this one.",
    )
    remind.add_argument("--install", action="store_true", help="Install the reminder.")
    remind.add_argument("--off", action="store_true", help="Remove the reminder.")
    remind.add_argument(
        "--country",
        metavar="CC",
        help=f"Two-letter country code ({_CODES}) for the helplines line shown after the "
        "setup. Without it: LISA_COUNTRY, else the US line.",
    )

    web = commands.add_parser(
        "web",
        help="Run the local web app (needs: pip install 'lisa-companion[web]').",
        description="A browser interface to the chat, the check-in and the encrypted history, "
        "served on this computer only (127.0.0.1). No telemetry. Nothing is saved unless you "
        "choose to save a check-in result.",
    )
    web.add_argument("--port", type=_port, default=8501, help="Port to listen on (default 8501).")
    _add_engine_options(web)
    web.add_argument(
        "--country",
        metavar="CC",
        help=f"Two-letter country code ({_CODES}) to start with; it can be "
        "changed in the app. Other codes give the generic helplines.",
    )

    research = commands.add_parser(
        "research", help="Research mode (educational).", description=RESEARCH_NOTE
    )
    research_commands = research.add_subparsers(dest="research_command", required=True)

    train = research_commands.add_parser(
        "train",
        help="Train the classifier on all the data and save it.",
        description=RESEARCH_NOTE,
    )
    _add_model_options(train)
    _add_data_option(train, "Train on")

    predict = research_commands.add_parser(
        "predict",
        help="Classify a text file with the saved model (trains one first if needed).",
        description=RESEARCH_NOTE,
    )
    predict.add_argument("file", type=Path, help="Text file to classify.")
    _add_model_options(predict)
    _add_data_option(predict, "Use a model trained on")

    evaluate = research_commands.add_parser(
        "evaluate",
        help="Cross-validate the classifier and report precision, recall, F1 and a neutral probe.",
        description=RESEARCH_NOTE
        + " The numbers measure how well a model separates these sources of text, "
        "not whether anyone is depressed.",
    )
    _add_model_options(evaluate, default=False)
    _add_data_option(evaluate, "Evaluate on")
    evaluate.add_argument(
        "--folds",
        type=_folds,
        default=5,
        metavar="N",
        help="Number of cross-validation folds (default 5; fewer are used if the data "
        "cannot support that many).",
    )
    evaluate.add_argument(
        "--all-models",
        action="store_true",
        help="Evaluate every model, vectorizer and ngram combination in one table "
        "(under a minute on a laptop). Cannot be combined with --model, --vectorizer or --ngram.",
    )
    return parser


def _save_problem(save: Path) -> str | None:
    """Why a transcript could not be saved to ``save``, checked before the chat starts."""
    try:
        if save.exists() or save.is_symlink():
            return f"{save} already exists; choose a new file name (nothing was overwritten)."
        parent = save.resolve().parent
        if not parent.is_dir():
            return f"the directory for {save} does not exist."
        if not os.access(parent, os.W_OK | os.X_OK):
            return f"cannot write to the directory for {save}."
        # Reject a name the filesystem will not accept (too long, NUL byte).
        os.lstat(save)
    except FileNotFoundError:
        return None
    except (OSError, RuntimeError, ValueError) as exc:
        return f"cannot use {str(save)!r}: {exc}"
    return None


COUNTRY_ENV = "LISA_COUNTRY"


def _country_arg(raw: str | None) -> str | None:
    """Resolve the country: ``--country`` first, else ``LISA_COUNTRY``, else ``None``.

    An unknown ``--country`` code is reported on stderr and kept (the message is then the
    generic one with findahelpline.com). An unknown ``LISA_COUNTRY`` is reported in one line
    (naming the variable) and treated the same way, so both give the same message.
    """
    code = normalize_country(raw)
    supported = ", ".join(sorted([*COUNTRIES, "UK"]))
    if code is not None:
        if code not in COUNTRIES:
            _err(
                f"no verified helplines for country {code!r}; showing the generic "
                f"message. Supported codes: {supported}."
            )
        return code
    from_env = normalize_country(os.environ.get(COUNTRY_ENV))
    if from_env is None:
        return None
    if from_env not in COUNTRIES:
        _err(
            f"{COUNTRY_ENV}={from_env!r}: no verified helplines for it; showing the generic "
            f"message. Supported codes: {supported}."
        )
    return from_env


def _helplines(args: argparse.Namespace) -> int:
    country = _country_arg(args.country)
    if country not in COUNTRIES:
        country = None  # unknown code: the same generic message as no --country
    print("\n".join(helpline_lines(country)))
    if country is None:
        print(f"\nChecked helplines are available for: {', '.join(COUNTRIES)} (--country CC).")
    return 0


def _chat(args: argparse.Namespace) -> int:
    save: Path | None = args.save
    country = _country_arg(args.country)
    if sys.stdin is None:
        _err(f"there is no input to read from.\n{crisis_reminder(country)}")
        return 2

    from lisa_companion.conversation.eliza import ElizaEngine
    from lisa_companion.conversation.engine import Engine
    from lisa_companion.conversation.session import run
    from lisa_companion.storage import TranscriptSaveError

    if save is not None:
        problem = _save_problem(save)
        if problem:
            _err(problem)
            return 2
    # A byte the terminal encoding cannot represent must not end the conversation.
    for stream in (sys.stdin, sys.stdout):
        if isinstance(stream, io.TextIOWrapper):
            stream.reconfigure(errors="replace")
    engine: Engine = ElizaEngine()
    if args.engine == "ollama":
        from lisa_companion.conversation.fallback import FallbackEngine
        from lisa_companion.conversation.ollama import EndpointError, OllamaEngine, display_url

        try:
            ollama = OllamaEngine(
                args.llm_model, args.ollama_url, allow_remote=args.allow_remote_llm
            )
        except (EndpointError, ValueError) as exc:
            _err(str(exc))
            return 2
        shown = display_url(args.ollama_url)
        if ollama.is_local:
            print(
                f"Using the local model {ollama.model!r}. Your messages go only to the "
                f"Ollama server on this computer ({shown}). The model can still "
                "say wrong or unhelpful things.\n"
            )
        else:
            print(f"WARNING: your messages will be sent to {shown}, which is not this computer.\n")
        engine = FallbackEngine(ollama, engine)
    try:
        run(engine, save_path=save, country=country, on_crisis=_plan_offer(country))
    except TranscriptSaveError as exc:
        _err(f"could not save to {save}: {exc}. Nothing was saved.")
        return 1
    return 0


def _plan_offer(
    country: str | None,
) -> Callable[[Callable[[str], str], Callable[[str], None]], str | None]:
    """The hook that offers the user's safety plan after the helplines (imported lazily)."""

    def offer(read: Callable[[str], str], write: Callable[[str], None]) -> str | None:
        from lisa_companion.safety_plan import offer_plan

        return offer_plan(country, read=read, write=write)

    return offer


def _safety_plan(args: argparse.Namespace) -> int:
    from lisa_companion import safety_plan

    for stream in (sys.stdin, sys.stdout):
        if isinstance(stream, io.TextIOWrapper):
            stream.reconfigure(errors="replace")
    command = args.plan_command
    if command == "delete":
        return safety_plan.cmd_delete(args.yes)
    country = _country_arg(args.country)
    if command == "show":
        return safety_plan.cmd_show(country)
    return safety_plan.cmd_write(command == "create", country)


def _web(args: argparse.Namespace) -> int:
    from lisa_companion.web import launch
    from lisa_companion.web.settings import Settings

    if not launch.streamlit_available():
        _err(launch.INSTALL_HINT)
        return 2
    settings = Settings(
        port=args.port,
        engine=args.engine,
        llm_model=args.llm_model,
        ollama_url=args.ollama_url,
        allow_remote_llm=args.allow_remote_llm,
        country=_country_arg(args.country),
    )
    if settings.engine == "ollama":
        from lisa_companion.web.engine import EngineSetupError, build_engine

        try:  # refuse a bad Ollama address now, not inside the browser
            _, note = build_engine(settings, lambda _text: None)
        except EngineSetupError as exc:
            _err(str(exc))
            return 2
        print(f"{note}\n")
    return launch.run(args.port, settings)


def _checkin(measure: str, country: str | None, save: bool = False) -> int:
    if sys.stdin is None:
        _err(f"there is no input to read from.\n{crisis_reminder(country)}")
        return 2
    for stream in (sys.stdin, sys.stdout):
        if isinstance(stream, io.TextIOWrapper):
            stream.reconfigure(errors="replace")
    outcome = run_checkin_outcome(
        measure, country, will_offer_save=save, on_crisis=_plan_offer(country)
    )
    if save and outcome.offer_save:
        from lisa_companion.history import offer_save

        offer_save(outcome.results)
    from lisa_companion.breathe import OFFER_LINE, should_offer_after

    if should_offer_after(outcome):
        print(f"\n{OFFER_LINE}")
    return 0


def _breathe(args: argparse.Namespace, parser: argparse.ArgumentParser) -> int:
    from lisa_companion import breathe

    problem = breathe.rounds_problem(args.exercise, args.rounds)
    if problem is not None:
        parser.error(problem)
    if sys.stdin is None:
        _err("there is no input to read from.")
        return 2
    for stream in (sys.stdin, sys.stdout):
        if isinstance(stream, io.TextIOWrapper):
            stream.reconfigure(errors="replace")
    return breathe.cmd_breathe(
        args.exercise,
        rounds=args.rounds,
        animate=not args.no_animation,
        country=_country_arg(args.country),
    )


def _remind(args: argparse.Namespace, parser: argparse.ArgumentParser) -> int:
    from lisa_companion import remind

    if args.install and args.off:
        parser.error("--install and --off cannot be used together")
    return remind.cmd_remind(
        every=args.every,
        install=args.install,
        off=args.off,
        platform=args.platform,
        country=_country_arg(args.country),
    )


def _history(args: argparse.Namespace) -> int:
    from lisa_companion import history

    for stream in (sys.stdin, sys.stdout):
        if isinstance(stream, io.TextIOWrapper):
            stream.reconfigure(errors="replace")
    command = args.history_command
    if command == "show":
        return history.cmd_show(args.measure, _country_arg(args.country))
    if command == "export":
        return history.cmd_export(args.out)
    if command == "passphrase":
        return history.cmd_passphrase()
    return history.cmd_delete(args.yes)


def _report(args: argparse.Namespace) -> int:
    from lisa_companion import report

    for stream in (sys.stdin, sys.stdout):
        if isinstance(stream, io.TextIOWrapper):
            stream.reconfigure(errors="replace")
    return report.cmd_report(
        args.since, args.out, args.format, args.force, _country_arg(args.country)
    )


def _read_user_file(data: Path | None) -> UserFile | None:
    """Read the user's CSV once; the same bytes are then hashed, parsed and trained on."""
    return None if data is None else read_user_file(data)


def _train(config: ModelConfig, data: Path | None) -> int:
    from lisa_companion.research.classifier import train
    from lisa_companion.research.model_store import save_model

    user_file = _read_user_file(data)
    trained = train(config, data_path=user_file)
    print(
        f"trained on {trained.n_documents} documents; "
        "run `lisa research evaluate` for an honest estimate"
    )
    removed: list[Path] = []
    try:
        path = save_model(trained, removed=removed)
    except OSError as exc:
        _err(f"could not save the model: {exc}")
        return 1
    print(f"Model saved to {path}")
    if user_file is not None:
        print(_USER_MODEL_WARNING.format(path=path))
        _say_removed(removed, print)
    return 0


_USER_MODEL_WARNING = (
    "This model was trained on your own data. Its vocabulary can contain words and phrases "
    "from that data, so do not share it unless your data-use agreement allows it: {path}\n"
    "For an honest estimate on your data, run `lisa research evaluate` with the same "
    "--data option."
)


def _say_removed(removed: list[Path], emit: Callable[[str], None]) -> None:
    if removed:
        count = len(removed)
        emit(
            f"Removed {count} older model{'s' if count != 1 else ''} trained on other versions "
            "of data files with the same model settings."
        )


def _predict(file: Path, config: ModelConfig, data: Path | None) -> int:
    try:
        # Read one byte past the limit so pipes and growing files are caught too.
        with file.open("rb") as handle:
            raw = handle.read(MAX_CLASSIFY_BYTES + 1)
        if len(raw) > MAX_CLASSIFY_BYTES:
            # Refuse loudly: a file we do not screen in full must not get a verdict.
            _err(
                f"{file} is larger than {MAX_CLASSIFY_BYTES // 1024} KB, so it cannot "
                f"be checked in reasonable time. Split it and run each part. {CRISIS_REMINDER}"
            )
            return 2
        text = raw.decode("utf-8-sig")
        if "\0" in text:  # UTF-16/32 without a BOM can decode as UTF-8 with NULs
            raise UnicodeError("contains NUL characters")
    except OSError as exc:
        _err(f"cannot read {file}: {exc.strerror or exc}")
        return 2
    except UnicodeError:
        # Dropping bytes could hide crisis language, so refuse instead of guessing.
        _err(f"{file} is not UTF-8 text, so it cannot be checked safely. {CRISIS_REMINDER}")
        return 2

    if not text.strip():
        _err(f"{file} contains no text to classify.")
        return 2

    # The crisis screen comes before any model work and is never overridden.
    if is_crisis(text):
        print(CRISIS_MESSAGE)
        return 0

    from lisa_companion.research.classifier import predict_text, train, verdict_message
    from lisa_companion.research.model_store import ModelUnavailable, load_model, save_model

    user_file = _read_user_file(data)
    sha = user_file.sha256 if user_file else None
    if user_file is None:
        corpus_sha256()  # raises BundledDataMissing before any "training now" message
    try:
        trained = load_model(config, data_sha256=sha)
    except ModelUnavailable as exc:
        _err(f"{exc}; training a model now (this happens once).")
        trained = train(config, data_path=user_file)
        removed: list[Path] = []
        try:
            path = save_model(trained, removed=removed)
        except OSError as save_exc:
            _err(f"warning: could not save the model for next time: {save_exc}")
        else:
            if user_file is not None:
                print(_USER_MODEL_WARNING.format(path=path), file=sys.stderr)
                _say_removed(removed, _err)

    print(verdict_message(predict_text(text, trained), text))
    return 0


def _evaluate(args: argparse.Namespace) -> int:
    from lisa_companion.research.evaluation import (
        EvaluationError,
        evaluate,
        evaluate_all,
        format_report,
        format_table,
    )

    user_file = _read_user_file(args.data)
    try:
        if args.all_models:
            print(format_table(evaluate_all(data_path=user_file, folds=args.folds)))
        else:
            config = ModelConfig(
                args.model or "svm", args.vectorizer or "tfidf", args.ngram or "unigram"
            )
            print(format_report(evaluate(config, data_path=user_file, folds=args.folds)))
    except EvaluationError as exc:
        _err(str(exc))
        return 2
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command == "chat":
        return _chat(args)
    if args.command == "helplines":
        return _helplines(args)
    if args.command == "checkin":
        return _checkin(args.measure, _country_arg(args.country), args.save)
    if args.command == "report":
        return _report(args)
    if args.command == "breathe":
        return _breathe(args, parser)
    if args.command == "remind":
        return _remind(args, parser)
    if args.command == "history":
        return _history(args)
    if args.command == "safety-plan":
        return _safety_plan(args)
    if args.command == "web":
        return _web(args)
    if (
        args.research_command == "evaluate"
        and args.all_models
        and (args.model or args.vectorizer or args.ngram)
    ):
        parser.error("--all-models cannot be combined with --model, --vectorizer or --ngram")
    try:
        if args.research_command == "evaluate":
            return _evaluate(args)
        config = ModelConfig(args.model, args.vectorizer, args.ngram)
        if args.research_command == "train":
            return _train(config, args.data)
        return _predict(args.file, config, args.data)
    except UserDataError as exc:
        _err(str(exc))
        return 2
