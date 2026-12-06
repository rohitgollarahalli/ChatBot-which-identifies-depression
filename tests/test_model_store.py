import io
import json
import os
import stat
import sys

import joblib
import pytest
import sklearn

from lisa_companion.research import corpus, model_store
from lisa_companion.research.classifier import TrainedModel, predict_text, train
from lisa_companion.research.config import ModelConfig
from lisa_companion.research.model_store import (
    ModelUnavailable,
    default_cache_dir,
    load_model,
    model_paths,
    save_model,
)

CONFIG = ModelConfig("multinomial_nb", "count", "unigram")


@pytest.fixture(scope="module")
def trained() -> TrainedModel:
    return train(CONFIG)


@pytest.fixture
def saved(trained, tmp_path):
    save_model(trained, tmp_path)
    return tmp_path


@pytest.fixture
def load_spy(monkeypatch):
    calls = []

    def spy(*args, **kwargs):
        calls.append(args)
        raise AssertionError("joblib.load must not be called")

    monkeypatch.setattr(joblib, "load", spy)
    return calls


def _edit_sidecar(directory, **changes):
    _, sidecar = model_paths(CONFIG, directory)
    data = json.loads(sidecar.read_text())
    data.update(changes)
    sidecar.write_text(json.dumps(data))


@pytest.mark.needs_corpora
def test_roundtrip(trained, saved):
    loaded = load_model(CONFIG, saved)
    assert loaded.config == CONFIG
    assert loaded.n_documents == trained.n_documents
    assert loaded.data_sha256 is None
    text = "I feel hopeless and empty."
    assert predict_text(text, loaded) == predict_text(text, trained)


@pytest.mark.needs_corpora
def test_sidecar_contents(saved):
    _, sidecar = model_paths(CONFIG, saved)
    data = json.loads(sidecar.read_text())
    assert data["format_version"] == model_store.FORMAT_VERSION
    assert data["scikit_learn_version"] == sklearn.__version__
    assert data["config"] == {"model": "multinomial_nb", "vectorizer": "count", "ngram": "unigram"}
    for key in ("lisa_version", "python_version", "preprocessing_fingerprint"):
        assert data[key]
    assert len(data["corpus_sha256"]) == len(data["model_sha256"]) == 64
    assert data["data_source"] == "bundled"
    assert data["user_data_sha256"] is None


@pytest.mark.needs_corpora
def test_no_leftover_temp_files(saved):
    assert sorted(p.suffix for p in saved.iterdir()) == [".joblib", ".json"]


@pytest.mark.needs_corpora
def test_missing_sidecar(saved, load_spy):
    model_paths(CONFIG, saved)[1].unlink()
    with pytest.raises(ModelUnavailable, match="no saved model"):
        load_model(CONFIG, saved)
    assert load_spy == []


def test_nothing_saved_yet(tmp_path):
    with pytest.raises(ModelUnavailable):
        load_model(CONFIG, tmp_path / "empty")


@pytest.mark.needs_corpora
@pytest.mark.parametrize("content", ["{not json", "[]", "null", ""])
def test_corrupt_sidecar(saved, load_spy, content):
    model_paths(CONFIG, saved)[1].write_text(content)
    with pytest.raises(ModelUnavailable):
        load_model(CONFIG, saved)
    assert load_spy == []


@pytest.mark.needs_corpora
def test_tampered_model_file(saved, load_spy):
    model_file = model_paths(CONFIG, saved)[0]
    model_file.write_bytes(model_file.read_bytes() + b"x")
    with pytest.raises(ModelUnavailable, match="hash"):
        load_model(CONFIG, saved)
    assert load_spy == []


@pytest.mark.needs_corpora
def test_missing_model_file(saved, load_spy):
    model_paths(CONFIG, saved)[0].unlink()
    with pytest.raises(ModelUnavailable):
        load_model(CONFIG, saved)
    assert load_spy == []


@pytest.mark.needs_corpora
@pytest.mark.parametrize(
    "field, value",
    [
        ("scikit_learn_version", "0.0.1"),
        ("python_version", "2.7"),
        ("lisa_version", "0.0.0"),
        ("format_version", 99),
        ("preprocessing_fingerprint", "abc"),
        ("corpus_sha256", "abc"),
        ("data_source", "user"),
        ("user_data_sha256", "abc"),
        ("config", {"model": "svm", "vectorizer": "count", "ngram": "unigram"}),
    ],
)
def test_stamp_mismatch_never_unpickles(saved, load_spy, field, value):
    _edit_sidecar(saved, **{field: value})
    with pytest.raises(ModelUnavailable):
        load_model(CONFIG, saved)
    assert load_spy == []


@pytest.mark.needs_corpora
def test_wrong_sklearn_version_reason(saved):
    _edit_sidecar(saved, scikit_learn_version="0.0.1")
    with pytest.raises(ModelUnavailable, match="scikit_learn_version"):
        load_model(CONFIG, saved)


@pytest.mark.needs_corpora
def test_unloadable_payload_is_unavailable(saved, monkeypatch):
    monkeypatch.setattr(joblib, "load", lambda *a, **k: {"pipeline": 1})
    with pytest.raises(ModelUnavailable):
        load_model(CONFIG, saved)


def test_one_file_per_config(tmp_path):
    other = ModelConfig("svm", "tfidf", "bigram")
    assert model_paths(CONFIG, tmp_path)[0] != model_paths(other, tmp_path)[0]


def test_default_cache_dir_uses_xdg(monkeypatch, tmp_path):
    monkeypatch.setattr(model_store.sys, "platform", "linux")
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path / "x"))
    assert default_cache_dir() == tmp_path / "x" / "lisa"


def test_default_cache_dir_falls_back_to_home(monkeypatch, tmp_path):
    monkeypatch.setattr(model_store.sys, "platform", "linux")
    monkeypatch.delenv("XDG_CACHE_HOME")
    assert default_cache_dir() == tmp_path / "home" / ".cache" / "lisa"


def test_default_cache_dir_windows(monkeypatch, tmp_path):
    monkeypatch.setattr(model_store.sys, "platform", "win32")
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
    assert default_cache_dir() == tmp_path / "local" / "lisa"


@pytest.mark.needs_corpora
@pytest.mark.skipif(sys.platform == "win32", reason="POSIX permissions")
def test_cache_dir_is_private(trained, tmp_path):
    target = tmp_path / "fresh" / "lisa"
    save_model(trained, target)
    assert stat.S_IMODE(target.stat().st_mode) & 0o077 == 0
    for path in target.iterdir():
        assert stat.S_IMODE(path.stat().st_mode) & 0o077 == 0


def test_relative_xdg_cache_home_is_ignored(monkeypatch, tmp_path):
    # The XDG spec says relative paths are invalid. Honouring one would unpickle
    # files from whatever directory the user happens to be in.
    monkeypatch.setattr(model_store.sys, "platform", "linux")
    monkeypatch.setenv("XDG_CACHE_HOME", "rel")
    assert default_cache_dir() == tmp_path / "home" / ".cache" / "lisa"


@pytest.mark.needs_corpora
@pytest.mark.parametrize("name", ["training_code_sha256", "nltk_version"])
def test_training_code_and_nltk_version_are_stamped(saved, load_spy, name):
    _edit_sidecar(saved, **{name: "other"})
    with pytest.raises(ModelUnavailable, match=name):
        load_model(CONFIG, saved)
    assert load_spy == []


@pytest.mark.needs_corpora
def test_changed_training_code_invalidates_the_model(saved, load_spy, monkeypatch):
    monkeypatch.setattr(model_store, "training_code_sha256", lambda: "changed")
    with pytest.raises(ModelUnavailable, match="training_code"):
        load_model(CONFIG, saved)
    assert load_spy == []


@pytest.mark.needs_corpora
def test_loads_the_hashed_bytes_not_the_path(saved, monkeypatch):
    # Loading by path would let the file change between the hash check and the load.
    sources = []
    real = joblib.load

    def spy(source, *args, **kwargs):
        sources.append(source)
        return real(source, *args, **kwargs)

    monkeypatch.setattr(joblib, "load", spy)
    load_model(CONFIG, saved)
    assert [type(source) for source in sources] == [io.BytesIO]


@pytest.mark.needs_corpora
@pytest.mark.parametrize("name", ["depressed.txt", "not_depressed.txt"])
def test_corpus_hash_covers_each_file(monkeypatch, name):
    before = corpus.corpus_sha256()
    real = corpus._read_bytes
    monkeypatch.setattr(corpus, "_read_bytes", lambda n: real(n) + (b"x" if n == name else b""))
    assert corpus.corpus_sha256() != before


@pytest.mark.needs_corpora
def test_deeply_nested_sidecar_is_unavailable(saved, load_spy):
    _, sidecar = model_paths(CONFIG, saved)
    sidecar.write_text("[" * 200_000)
    with pytest.raises(ModelUnavailable):
        load_model(CONFIG, saved)
    assert load_spy == []


@pytest.mark.needs_corpora
@pytest.mark.skipif(os.name != "posix", reason="POSIX permissions")
@pytest.mark.parametrize("which", ["directory", "model", "sidecar"])
def test_files_others_can_write_are_never_loaded(saved, load_spy, which):
    model_file, sidecar = model_paths(CONFIG, saved)
    {"directory": saved, "model": model_file, "sidecar": sidecar}[which].chmod(0o777)
    with pytest.raises(ModelUnavailable, match="other users"):
        load_model(CONFIG, saved)
    assert load_spy == []


@pytest.mark.needs_corpora
@pytest.mark.skipif(os.name != "posix", reason="POSIX ownership")
def test_files_owned_by_someone_else_are_never_loaded(saved, load_spy, monkeypatch):
    uid = os.getuid()
    monkeypatch.setattr(model_store.os, "getuid", lambda: uid + 1)
    with pytest.raises(ModelUnavailable, match="other users"):
        load_model(CONFIG, saved)
    assert load_spy == []


@pytest.mark.needs_corpora
@pytest.mark.skipif(os.name != "posix", reason="POSIX permissions")
def test_refuses_to_save_into_a_shared_directory(trained, tmp_path):
    shared = tmp_path / "shared"
    shared.mkdir()
    shared.chmod(0o777)
    with pytest.raises(OSError, match="other users"):
        save_model(trained, shared)
    assert list(shared.iterdir()) == []


def test_format_version_was_bumped_so_old_models_retrain():
    assert model_store.FORMAT_VERSION >= 2


@pytest.mark.needs_corpora
def test_old_format_models_are_rejected(saved, load_spy):
    _edit_sidecar(saved, format_version=1)
    with pytest.raises(ModelUnavailable, match="format_version"):
        load_model(CONFIG, saved)
    assert load_spy == []


USER_SHA = "ab" * 32


@pytest.fixture(scope="module")
def trained_user(tmp_path_factory) -> TrainedModel:
    path = tmp_path_factory.mktemp("data") / "d.csv"
    rows = ["text,label,group"]
    names = [
        *("alpha", "bravo", "charlie", "delta", "echo", "foxtrot"),
        *("golf", "hotel", "india", "juliet", "kilo", "lima"),
    ]
    for i, name in enumerate(names):
        rows.append(f"i feel sad and alone with {name},depressed,d{i}")
        rows.append(f"we had a nice walk and lunch with {name},not_depressed,n{i}")
    path.write_text("\n".join(rows) + "\n")
    return train(CONFIG, data_path=path)


def test_user_models_have_their_own_file_name(tmp_path):
    bundled = model_paths(CONFIG, tmp_path)
    user = model_paths(CONFIG, tmp_path, USER_SHA)
    assert user != bundled
    assert f"user-{USER_SHA[:12]}" in user[0].name
    assert model_paths(CONFIG, tmp_path, "cd" * 32) != user


@pytest.mark.needs_corpora
def test_user_model_roundtrip_never_touches_the_bundled_model(trained, trained_user, tmp_path):
    save_model(trained, tmp_path)
    save_model(trained_user, tmp_path)
    assert len(list(tmp_path.glob("*.joblib"))) == 2
    sha = trained_user.data_sha256
    assert sha and len(sha) == 64
    loaded = load_model(CONFIG, tmp_path, sha)
    assert loaded.data_sha256 == sha
    assert loaded.n_documents == trained_user.n_documents == 24
    assert load_model(CONFIG, tmp_path).n_documents == trained.n_documents


def test_user_model_is_rejected_for_other_data_or_when_edited(trained_user, tmp_path, load_spy):
    save_model(trained_user, tmp_path)
    sha = trained_user.data_sha256
    with pytest.raises(ModelUnavailable):
        load_model(CONFIG, tmp_path, "cd" * 32)
    with pytest.raises(ModelUnavailable):
        load_model(CONFIG, tmp_path)  # the bundled name does not exist
    sidecar = model_paths(CONFIG, tmp_path, sha)[1]
    stamp = json.loads(sidecar.read_text())
    stamp["user_data_sha256"] = "cd" * 32
    sidecar.write_text(json.dumps(stamp))
    with pytest.raises(ModelUnavailable, match="user_data_sha256"):
        load_model(CONFIG, tmp_path, sha)
    assert load_spy == []


def _stem(suffix=""):
    return f"{CONFIG.model}-{CONFIG.vectorizer}-{CONFIG.ngram}{suffix}"


def test_saving_a_user_model_removes_older_user_models_of_the_same_config(trained_user, tmp_path):
    old = _stem("-user-" + "0" * 12)
    for ext in (".joblib", ".json"):
        (tmp_path / f"{old}{ext}").write_text("old")
    keep = [
        "svm-tfidf-unigram-user-000000000000.joblib",
        "notes-user-000000000000.joblib",
        f"{_stem()}.joblib",
        f"{_stem('-user-xyz')}.joblib",
        f"{_stem('-user-' + '0' * 12)}.joblib.bak",
    ]
    for name in keep:
        (tmp_path / name).write_text("keep")
    removed: list = []
    path = save_model(trained_user, tmp_path, removed=removed)
    names = {p.name for p in tmp_path.iterdir()}
    assert [p.name for p in removed] == [f"{old}.joblib"]
    assert f"{old}.joblib" not in names and f"{old}.json" not in names
    assert path.name in names
    assert set(keep) <= names


@pytest.mark.needs_corpora
def test_saving_a_bundled_model_removes_nothing(trained, tmp_path):
    (tmp_path / f"{_stem('-user-' + '0' * 12)}.joblib").write_text("user")
    removed: list = []
    save_model(trained, tmp_path, removed=removed)
    assert removed == [] and len(list(tmp_path.glob("*-user-*"))) == 1


def test_resaving_the_same_user_model_removes_nothing(trained_user, tmp_path):
    save_model(trained_user, tmp_path)
    removed: list = []
    save_model(trained_user, tmp_path, removed=removed)
    assert removed == [] and len(list(tmp_path.glob("*.joblib"))) == 1
