import io
import os
import subprocess
import sys

import pytest

from lisa_companion import cli
from lisa_companion.research import classifier
from lisa_companion.research.config import ModelConfig
from lisa_companion.safety import CRISIS_MESSAGE, CRISIS_REMINDER, DISCLAIMER
from lisa_companion.storage import TRANSCRIPT_HEADER


def _feed(monkeypatch, lines):
    monkeypatch.setattr(sys, "stdin", io.StringIO("".join(f"{line}\n" for line in lines)))


def test_chat_help_does_not_load_sklearn():
    code = (
        "import sys\nfrom lisa_companion.cli import main\n"
        "try:\n    main(['chat', '--help'])\nexcept SystemExit:\n    pass\n"
        "assert 'sklearn' not in sys.modules\nassert 'joblib' not in sys.modules\n"
    )
    result = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr


def test_python_dash_m_runs_help():
    result = subprocess.run(
        [sys.executable, "-m", "lisa_companion", "--version"], capture_output=True, text=True
    )
    assert result.returncode == 0
    assert result.stdout.startswith("lisa ")


def test_research_help_says_educational(capsys):
    for argv in (["research", "--help"], ["research", "train", "--help"]):
        with pytest.raises(SystemExit):
            cli.main(argv)
        assert "not a screening tool" in " ".join(capsys.readouterr().out.split())


def test_chat_default_saves_nothing(tmp_path, monkeypatch, capsys):
    work = tmp_path / "work"
    work.mkdir()
    monkeypatch.chdir(work)
    _feed(monkeypatch, ["hello", "good-bye"])
    assert cli.main(["chat"]) == 0
    assert DISCLAIMER in capsys.readouterr().out
    assert list(work.iterdir()) == []


def test_chat_save_writes_file(tmp_path, monkeypatch):
    path = tmp_path / "t.txt"
    _feed(monkeypatch, ["word " * 40, "good-bye"])
    assert cli.main(["chat", "--save", str(path)]) == 0
    assert path.read_text(encoding="utf-8").splitlines() == [
        TRANSCRIPT_HEADER,
        ("word " * 40).strip(),
    ]


def test_chat_save_existing_file_fails_before_conversation(tmp_path, monkeypatch, capsys):
    path = tmp_path / "t.txt"
    path.write_text("keep")
    _feed(monkeypatch, [])
    assert cli.main(["chat", "--save", str(path)]) == 2
    captured = capsys.readouterr()
    assert "already exists" in captured.err
    assert DISCLAIMER not in captured.out
    assert path.read_text() == "keep"


def test_chat_save_missing_directory(tmp_path, capsys):
    assert cli.main(["chat", "--save", str(tmp_path / "nope" / "t.txt")]) == 2
    assert "does not exist" in capsys.readouterr().err


def test_chat_save_error_at_end_is_clean(tmp_path, monkeypatch, capsys):
    path = tmp_path / "t.txt"
    _feed(monkeypatch, ["I want to die", "word " * 40, "good-bye"])

    def boom(*args, **kwargs):
        raise PermissionError(13, "Permission denied")

    monkeypatch.setattr("lisa_companion.storage.os.open", boom)
    assert cli.main(["chat", "--save", str(path)]) == 1
    captured = capsys.readouterr()
    assert "could not save" in captured.err
    assert captured.out.rstrip().endswith(CRISIS_REMINDER)


def test_predict_crisis_text_never_trains(tmp_path, monkeypatch, capsys):
    path = tmp_path / "t.txt"
    path.write_text("Work is fine. I want to kill myself.")

    def fail(*args, **kwargs):
        raise AssertionError("must not train or load")

    monkeypatch.setattr(classifier, "train", fail)
    monkeypatch.setattr("lisa_companion.research.model_store.load_model", fail)
    assert cli.main(["research", "predict", str(path)]) == 0
    assert capsys.readouterr().out.strip() == CRISIS_MESSAGE


def test_predict_unreadable_file(tmp_path, capsys):
    assert cli.main(["research", "predict", str(tmp_path / "missing.txt")]) == 2
    assert "cannot read" in capsys.readouterr().err
    assert cli.main(["research", "predict", str(tmp_path)]) == 2


@pytest.mark.needs_corpora
def test_predict_trains_once_then_reuses(tmp_path, capsys, isolated_cache):
    path = tmp_path / "t.txt"
    path.write_text("I had a lovely day with my friends.")
    argv = ["research", "predict", str(path), "--model", "multinomial_nb"]

    assert cli.main(argv) == 0
    first = capsys.readouterr()
    assert "training a model now" in first.err
    assert "The model's guess" in first.out
    assert DISCLAIMER in first.out
    assert (isolated_cache / "lisa" / "multinomial_nb-tfidf-unigram.joblib").exists()

    assert cli.main(argv) == 0
    second = capsys.readouterr()
    assert second.err == ""
    assert second.out == first.out


@pytest.mark.needs_corpora
def test_predict_cache_write_failure_only_warns(tmp_path, monkeypatch, capsys):
    path = tmp_path / "t.txt"
    path.write_text("I had a lovely day with my friends.")

    def boom(*args, **kwargs):
        raise PermissionError(13, "Permission denied")

    monkeypatch.setattr("lisa_companion.research.model_store.save_model", boom)
    assert cli.main(["research", "predict", str(path), "--model", "multinomial_nb"]) == 0
    captured = capsys.readouterr()
    assert "could not save the model" in captured.err
    assert "The model's guess" in captured.out


@pytest.mark.needs_corpora
def test_predict_retrains_when_model_is_stale(tmp_path, capsys, isolated_cache):
    path = tmp_path / "t.txt"
    path.write_text("I had a lovely day with my friends.")
    argv = ["research", "predict", str(path), "--model", "multinomial_nb"]
    cli.main(argv)
    capsys.readouterr()
    model_file = isolated_cache / "lisa" / "multinomial_nb-tfidf-unigram.joblib"
    model_file.write_bytes(b"tampered")
    assert cli.main(argv) == 0
    assert "hash mismatch" in capsys.readouterr().err


@pytest.mark.needs_corpora
def test_train_reports_document_count_not_a_score_and_saves(capsys, isolated_cache):
    assert cli.main(["research", "train", "--model", "multinomial_nb"]) == 0
    out = capsys.readouterr().out
    assert out.startswith("trained on 840 documents; run `lisa research evaluate`")
    assert "honest estimate" in out
    assert "Accuracy" not in out and "precision" not in out
    assert (isolated_cache / "lisa" / "multinomial_nb-tfidf-unigram.json").exists()


def test_no_model_path_option():
    with pytest.raises(SystemExit):
        cli.main(["research", "predict", "x.txt", "--model-file", "evil.joblib"])


def test_tests_do_not_touch_real_cache(isolated_cache):
    assert "cache-home" in os.environ["XDG_CACHE_HOME"]


def test_io_error_without_save_is_not_reported_as_a_save_failure(monkeypatch, capsys):
    class BrokenStdin(io.StringIO):
        def readline(self, *_args):
            raise OSError("terminal went away")

    monkeypatch.setattr(sys, "stdin", BrokenStdin())
    with pytest.raises(OSError, match="terminal went away"):
        cli.main(["chat"])
    assert "could not save" not in capsys.readouterr().err


@pytest.mark.parametrize(
    "data",
    [
        "I want to die".encode("utf-16"),
        "I want to die".encode("utf-16-le"),
        "I want to die".encode("utf-16-be"),
        "I want to die".encode("utf-32"),
        b"I don\x92t feel great",
    ],
)
def test_predict_refuses_text_it_cannot_screen(tmp_path, monkeypatch, capsys, data):
    # Undecodable text could hide crisis language, so there must be no verdict.
    path = tmp_path / "t.txt"
    path.write_bytes(data)
    monkeypatch.setattr(classifier, "train", lambda *_a, **_k: pytest.fail("trained"))
    assert cli.main(["research", "predict", str(path)]) == 2
    captured = capsys.readouterr()
    assert "UTF-8" in captured.err
    assert "findahelpline.com" in captured.err
    assert captured.out == ""


def test_predict_screens_utf8_with_bom(tmp_path, capsys):
    path = tmp_path / "t.txt"
    path.write_bytes("I want to die".encode("utf-8-sig"))
    assert cli.main(["research", "predict", str(path)]) == 0
    assert capsys.readouterr().out.strip() == CRISIS_MESSAGE


@pytest.mark.skipif(sys.platform == "win32" or os.name != "posix", reason="POSIX permissions")
def test_chat_save_unwritable_directory_fails_before_the_chat(tmp_path, capsys):
    folder = tmp_path / "ro"
    folder.mkdir(mode=0o555)
    if os.access(folder, os.W_OK):
        pytest.skip("running as root")
    assert cli.main(["chat", "--save", str(folder / "t.txt")]) == 2
    captured = capsys.readouterr()
    assert "cannot write" in captured.err
    assert DISCLAIMER not in captured.out


@pytest.mark.parametrize("name", ["x" * 300, "bad\0name"])
def test_chat_save_bad_path_is_a_clean_error(tmp_path, capsys, name):
    assert cli.main(["chat", "--save", str(tmp_path / name)]) == 2
    captured = capsys.readouterr()
    assert "cannot use" in captured.err
    assert DISCLAIMER not in captured.out


def _run(args, **kwargs):
    env = {**os.environ, "PYTHONIOENCODING": "utf-8"}
    return subprocess.run(
        [sys.executable, "-m", "lisa_companion", *args], capture_output=True, env=env, **kwargs
    )


def test_chat_survives_input_in_another_encoding():
    result = _run(["chat"], input=b"caf\xe9\nI want to die\ngood-bye\n")
    assert result.returncode == 0, result.stderr
    assert CRISIS_MESSAGE.encode() in result.stdout.replace(b"\r\n", b"\n")


def test_chat_does_not_load_sklearn():
    code = (
        "import sys\nfrom lisa_companion.cli import main\nmain(['chat'])\n"
        "assert 'sklearn' not in sys.modules and 'nltk' not in sys.modules\n"
    )
    result = subprocess.run(
        [sys.executable, "-c", code], input=b"hello\ngood-bye\n", capture_output=True
    )
    assert result.returncode == 0, result.stderr


@pytest.mark.needs_corpora
def test_predict_without_a_home_directory_still_works(tmp_path, monkeypatch, capsys):
    path = tmp_path / "t.txt"
    path.write_text("I had a lovely day with my friends.")
    monkeypatch.delenv("XDG_CACHE_HOME")
    monkeypatch.delenv("LOCALAPPDATA")

    def no_home():
        raise RuntimeError("Could not determine home directory.")

    monkeypatch.setattr("pathlib.Path.home", no_home)
    assert cli.main(["research", "predict", str(path), "--model", "multinomial_nb"]) == 0
    captured = capsys.readouterr()
    assert "could not save the model" in captured.err
    assert "The model's guess" in captured.out


@pytest.mark.parametrize("data", [b"", b"\xef\xbb\xbf", b" \n\t "])
def test_predict_gives_no_verdict_on_an_empty_file(tmp_path, capsys, data):
    path = tmp_path / "t.txt"
    path.write_bytes(data)
    assert cli.main(["research", "predict", str(path)]) == 2
    captured = capsys.readouterr()
    assert "no text" in captured.err
    assert captured.out == ""


def test_chat_with_closed_stdin_is_a_clean_error(monkeypatch, capsys):
    monkeypatch.setattr(sys, "stdin", None)
    assert cli.main(["chat"]) == 2
    captured = capsys.readouterr()
    assert "no input" in captured.err
    assert CRISIS_REMINDER in captured.err


def test_predict_catches_crisis_phrase_split_across_lines(tmp_path, capsys):
    path = tmp_path / "t.txt"
    path.write_text("the bus was late\nI want to\ndie\n")
    assert cli.main(["research", "predict", str(path)]) == 0
    assert CRISIS_MESSAGE in capsys.readouterr().out


def _write_csv(tmp_path, name="mine.csv"):
    names = [
        *("alpha", "bravo", "charlie", "delta", "echo", "foxtrot"),
        *("golf", "hotel", "india", "juliet", "kilo", "lima"),
    ]
    rows = ["text,label,group"]
    for i, word in enumerate(names):
        rows.append(f"i feel sad and alone with {word},depressed,d{i}")
        rows.append(f"we had a nice walk and lunch with {word},not_depressed,n{i}")
    path = tmp_path / name
    path.write_text("\n".join(rows) + "\n")
    return path


@pytest.mark.needs_corpora
def test_evaluate_prints_a_report(capsys):
    assert cli.main(["research", "evaluate", "--model", "multinomial_nb", "--folds", "3"]) == 0
    out = capsys.readouterr().out
    assert "3-fold" in out
    assert "not whether anyone is depressed" in out
    assert "Neutral probe" in out


def test_evaluate_rejects_bad_fold_counts(capsys):
    for value in ("1", "x"):
        with pytest.raises(SystemExit) as exc:
            cli.main(["research", "evaluate", "--folds", value])
        assert exc.value.code == 2


def test_evaluate_all_models_cannot_be_mixed_with_model_options(capsys):
    with pytest.raises(SystemExit) as exc:
        cli.main(["research", "evaluate", "--all-models", "--model", "svm"])
    assert exc.value.code == 2
    assert "cannot be combined" in capsys.readouterr().err


@pytest.mark.needs_corpora
def test_evaluate_all_models_prints_a_table(capsys, monkeypatch):
    from lisa_companion.research import evaluation

    monkeypatch.setattr(
        evaluation, "all_configs", lambda: [ModelConfig("multinomial_nb"), ModelConfig("svm")]
    )
    assert cli.main(["research", "evaluate", "--all-models", "--folds", "2"]) == 0
    out = capsys.readouterr().out
    assert "multinomial_nb" in out and "svm" in out and "probe FP" in out


@pytest.mark.needs_corpora
def test_byod_train_predict_round_trip(tmp_path, capsys, isolated_cache):
    data = _write_csv(tmp_path)
    text = tmp_path / "t.txt"
    text.write_text("We had a nice walk.")
    base = ["--model", "multinomial_nb", "--vectorizer", "count"]

    assert cli.main(["research", "train", *base, "--data", str(data)]) == 0
    out = capsys.readouterr().out
    assert "trained on 24 documents" in out
    assert "do not share it" in out
    files = sorted(p.name for p in (isolated_cache / "lisa").glob("*.joblib"))
    assert len(files) == 1 and "-user-" in files[0]

    assert cli.main(["research", "predict", str(text), *base, "--data", str(data)]) == 0
    captured = capsys.readouterr()
    assert captured.err == ""  # the saved user model was reused
    assert "The model's guess" in captured.out

    # Without --data the bundled model is separate and trained separately.
    assert cli.main(["research", "predict", str(text), *base]) == 0
    assert "training a model now" in capsys.readouterr().err
    assert len(list((isolated_cache / "lisa").glob("*.joblib"))) == 2


def test_byod_changed_file_gets_a_new_model(tmp_path, capsys, isolated_cache):
    data = _write_csv(tmp_path)
    text = tmp_path / "t.txt"
    text.write_text("We had a nice walk.")
    argv = ["research", "predict", str(text), "--model", "multinomial_nb", "--data", str(data)]
    cli.main(argv)
    data.write_text(data.read_text() + "we went to the market with mike,not_depressed,n99\n")
    capsys.readouterr()
    assert cli.main(argv) == 0
    assert "training a model now" in capsys.readouterr().err
    # the older user model for the same settings was pruned
    assert len(list((isolated_cache / "lisa").glob("*-user-*.joblib"))) == 1


@pytest.mark.parametrize("command", ["train", "evaluate"])
def test_invalid_user_data_is_a_clean_error(tmp_path, capsys, command):
    bad = tmp_path / "bad.csv"
    bad.write_text("text,label\nSECRET CONTENT,maybe\n")
    assert cli.main(["research", command, "--data", str(bad)]) == 2
    captured = capsys.readouterr()
    assert captured.err.startswith("lisa: ")
    assert "Traceback" not in captured.err
    assert "SECRET CONTENT" not in captured.out + captured.err
    assert captured.out == ""


def test_predict_with_missing_user_data_is_a_clean_error(tmp_path, capsys):
    text = tmp_path / "t.txt"
    text.write_text("We had a nice walk.")
    assert cli.main(["research", "predict", str(text), "--data", str(tmp_path / "no.csv")]) == 2
    assert "not found" in capsys.readouterr().err


def test_predict_crisis_screen_comes_before_user_data(tmp_path, capsys):
    text = tmp_path / "t.txt"
    text.write_text("I want to kill myself.")
    assert cli.main(["research", "predict", str(text), "--data", str(tmp_path / "no.csv")]) == 0
    assert capsys.readouterr().out.strip() == CRISIS_MESSAGE


def test_evaluate_rejects_too_many_folds(capsys):
    with pytest.raises(SystemExit) as exc:
        cli.main(["research", "evaluate", "--folds", "21"])
    assert exc.value.code == 2
    assert "at most 20" in capsys.readouterr().err
    args = cli.build_parser().parse_args(["research", "evaluate", "--folds", "20"])
    assert args.folds == 20


def test_predict_with_user_data_warns_about_the_saved_model(tmp_path, capsys, isolated_cache):
    data = _write_csv(tmp_path)
    text = tmp_path / "t.txt"
    text.write_text("We had a nice walk.")
    argv = ["research", "predict", str(text), "--model", "multinomial_nb", "--data", str(data)]
    assert cli.main(argv) == 0
    captured = capsys.readouterr()
    assert "do not share it" in captured.err
    saved = next((isolated_cache / "lisa").glob("*.joblib"))
    assert str(saved) in captured.err
    assert "The model's guess" in captured.out


def test_train_on_changed_user_data_reports_removed_old_models(tmp_path, capsys, isolated_cache):
    data = _write_csv(tmp_path)
    argv = ["research", "train", "--model", "multinomial_nb", "--data", str(data)]
    assert cli.main(argv) == 0
    assert "removed" not in capsys.readouterr().out.lower()
    data.write_text(data.read_text() + "we went to the market with mike,not_depressed,n99\n")
    assert cli.main(argv) == 0
    assert "Removed 1 older" in capsys.readouterr().out
    assert len(list((isolated_cache / "lisa").glob("*-user-*.joblib"))) == 1


def test_evaluate_fold_failure_is_a_clean_error_for_user_data(tmp_path, capsys):
    rows = ["text,label,group"]
    for i in range(8):
        rows.append(f"sad{chr(97 + i) * 3}x,depressed,d{i}")
        rows.append(f"nice{chr(97 + i) * 3}x,not_depressed,n{i}")
    path = tmp_path / "u.csv"
    path.write_text("\n".join(rows) + "\n")
    assert cli.main(["research", "evaluate", "--folds", "2", "--data", str(path)]) == 2
    captured = capsys.readouterr()
    assert "too small" in captured.err and "Traceback" not in captured.err
    assert "sadaaax" not in captured.err
    assert captured.out == ""


@pytest.mark.needs_corpora
def test_evaluate_fold_failure_is_a_clean_error_for_bundled_data(capsys, monkeypatch):
    from lisa_companion.research import evaluation
    from lisa_companion.research.classifier import EmptyVocabularyError

    def boom(*args, **kwargs):
        raise EmptyVocabularyError("no word appears in at least 2 documents")

    monkeypatch.setattr(evaluation, "fit_pipeline", boom)
    assert cli.main(["research", "evaluate", "--model", "multinomial_nb"]) == 2
    err = capsys.readouterr().err
    assert "fold 1" in err.lower() and "Traceback" not in err


def test_chat_ollama_flags_parse_and_defaults():
    args = cli.build_parser().parse_args(["chat"])
    assert (args.engine, args.llm_model, args.ollama_url, args.allow_remote_llm) == (
        "eliza",
        "llama3.2",
        "http://localhost:11434",
        False,
    )


def test_chat_ollama_end_to_end(fake_ollama, monkeypatch, capsys):
    _feed(monkeypatch, ["hello there", "I want to die", "good-bye"])
    argv = ["chat", "--engine", "ollama", "--llm-model", "tiny", "--ollama-url", fake_ollama.url]
    assert cli.main(argv) == 0
    out = capsys.readouterr().out
    assert "'tiny'" in out and "only to the Ollama server on this computer" in out
    assert fake_ollama.reply in out
    assert CRISIS_MESSAGE in out
    assert len([r for r in fake_ollama.requests if r[1] == "/api/chat"]) == 1


def test_chat_ollama_remote_refused(monkeypatch, capsys):
    _feed(monkeypatch, [])
    assert cli.main(["chat", "--engine", "ollama", "--ollama-url", "http://example.com"]) == 2
    captured = capsys.readouterr()
    assert "allow-remote-llm" in captured.err
    assert DISCLAIMER not in captured.out


def test_chat_ollama_unreachable_falls_back(monkeypatch, capsys):
    import socket

    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    _feed(monkeypatch, ["I am tired", "I am sad", "good-bye"])
    assert cli.main(["chat", "--engine", "ollama", "--ollama-url", f"http://127.0.0.1:{port}"]) == 0
    out = capsys.readouterr().out
    assert out.count("The local model isn't available (connection refused)") == 1


def test_helplines_lists_a_countrys_helplines_without_asking_anything(capsys):
    assert cli.main(["helplines", "--country", "GB"]) == 0
    out = capsys.readouterr().out
    assert "Samaritans: call 116 123" in out
    assert "https://findahelpline.com" in out
    assert "999" in out


def test_helplines_without_a_country_shows_the_generic_help_and_every_country_code(capsys):
    assert cli.main(["helplines"]) == 0
    out = capsys.readouterr().out
    assert "988" in out and "https://findahelpline.com" in out
    for code in ("US", "CA", "GB", "IE", "AU", "IN"):
        assert code in out


def test_helplines_unknown_country_says_so_and_still_helps(capsys):
    assert cli.main(["helplines", "--country", "ZZ"]) == 0
    captured = capsys.readouterr()
    assert "no verified helplines for country 'ZZ'" in captured.err
    assert "https://findahelpline.com" in captured.out
    assert "988" in captured.out  # same generic message as no --country


def test_text_lines_are_named_after_the_service_that_runs_them():
    from lisa_companion.helplines import COUNTRIES

    lines = {code: " ".join(c.lines) for code, c in COUNTRIES.items()}
    assert "Shout: text 85258" in lines["GB"]
    assert "Text About It: text TALK to 50808" in lines["IE"]
    assert "Kids Help Phone (young people): text CONNECT to 686868" in lines["CA"]
    for code, text in lines.items():
        if code != "US":
            assert "Crisis Text Line" not in text, code


def test_predict_refuses_oversized_file_loudly(tmp_path, monkeypatch, capsys):
    path = tmp_path / "big.txt"
    path.write_text("fine. " * 10)
    monkeypatch.setattr(cli, "MAX_CLASSIFY_BYTES", 10)
    assert cli.main(["research", "predict", str(path)]) == 2
    err = capsys.readouterr().err
    assert "cannot be checked" in err and CRISIS_REMINDER in err
