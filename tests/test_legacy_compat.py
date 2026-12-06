"""Upgrading from the moodcheck days: old env var, old data directory, old history file."""

import shutil
import warnings
from pathlib import Path

import pytest

from lisa_companion import vault
from lisa_companion.screening.measures import PHQ9
from lisa_companion.vault import Vault, VaultExistsError, VaultLocationError

LEGACY_FIXTURE = Path(__file__).parent / "data" / "legacy_history.mcv"
LEGACY_PASS = "legacy test passphrase"  # test-only; the fixture was written by the old code


@pytest.fixture
def legacy_dir(tmp_path):
    """A data directory holding a history file written by the last moodcheck release."""
    directory = tmp_path / "old-data" / "moodcheck"
    directory.mkdir(parents=True, mode=0o700)
    shutil.copy(LEGACY_FIXTURE, directory / "history.mcv")
    return directory


def test_old_data_dir_variable_warns_once_per_process(monkeypatch, tmp_path):
    monkeypatch.delenv("LISA_DATA_DIR")
    monkeypatch.setenv("MOODCHECK_DATA_DIR", str(tmp_path / "mine"))
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        for _ in range(3):
            assert vault.default_data_dir() == tmp_path / "mine"
    assert len([w for w in caught if issubclass(w.category, FutureWarning)]) == 1


def test_old_data_dir_variable_still_works_and_warns(monkeypatch, tmp_path):
    monkeypatch.delenv("LISA_DATA_DIR")
    monkeypatch.setenv("MOODCHECK_DATA_DIR", str(tmp_path / "mine"))
    with pytest.warns(FutureWarning, match="MOODCHECK_DATA_DIR.*LISA_DATA_DIR"):
        assert vault.default_data_dir() == tmp_path / "mine"


def test_new_variable_wins_and_does_not_warn(monkeypatch, tmp_path):
    monkeypatch.setenv("LISA_DATA_DIR", str(tmp_path / "new"))
    monkeypatch.setenv("MOODCHECK_DATA_DIR", str(tmp_path / "old"))
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        assert vault.default_data_dir() == tmp_path / "new"


def test_old_variable_must_still_be_absolute(monkeypatch):
    monkeypatch.delenv("LISA_DATA_DIR")
    monkeypatch.setenv("MOODCHECK_DATA_DIR", "relative/dir")
    with pytest.warns(FutureWarning), pytest.raises(VaultLocationError, match="MOODCHECK_DATA_DIR"):
        vault.default_data_dir()


def _linux_xdg(monkeypatch, tmp_path):
    monkeypatch.delenv("LISA_DATA_DIR")
    monkeypatch.delenv("MOODCHECK_DATA_DIR", raising=False)
    monkeypatch.setattr(vault.sys, "platform", "linux")
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "xdg"))
    return tmp_path / "xdg"


def test_old_default_directory_is_used_when_new_one_is_missing(monkeypatch, tmp_path):
    base = _linux_xdg(monkeypatch, tmp_path)
    (base / "moodcheck").mkdir(parents=True)
    (base / "moodcheck" / "history.mcv").write_bytes(b"x")
    assert vault.default_data_dir() == base / "moodcheck"


def test_old_directory_still_wins_over_an_empty_new_one(monkeypatch, tmp_path):
    base = _linux_xdg(monkeypatch, tmp_path)
    (base / "moodcheck").mkdir(parents=True)
    (base / "moodcheck" / "history.mcv").write_bytes(b"x")
    (base / "lisa").mkdir()
    assert vault.default_data_dir() == base / "moodcheck"


def test_empty_old_directory_does_not_hide_the_new_default(monkeypatch, tmp_path):
    base = _linux_xdg(monkeypatch, tmp_path)
    (base / "moodcheck").mkdir(parents=True)
    assert vault.default_data_dir() == base / "lisa"


def test_new_default_directory_wins_when_both_exist(monkeypatch, tmp_path):
    base = _linux_xdg(monkeypatch, tmp_path)
    (base / "moodcheck").mkdir(parents=True)
    (base / "moodcheck" / "history.mcv").write_bytes(b"x")
    (base / "lisa").mkdir()
    (base / "lisa" / "history.lisa").write_bytes(b"x")
    assert vault.default_data_dir() == base / "lisa"


def test_fresh_install_uses_new_default_directory(monkeypatch, tmp_path):
    base = _linux_xdg(monkeypatch, tmp_path)
    assert vault.default_data_dir() == base / "lisa"


def test_old_history_file_opens_with_the_same_passphrase(legacy_dir):
    assert Vault.exists(legacy_dir)
    opened = Vault.open(LEGACY_PASS, legacy_dir)
    (record,) = opened.records()
    assert record["measure"] == "phq9" and record["total"] == 9 and record["self_harm"] is True


def test_adding_to_an_old_history_keeps_it_in_the_old_file(legacy_dir, fast_kdf):
    opened = Vault.open(LEGACY_PASS, legacy_dir)
    opened.add(PHQ9.score([2] * 9, 1))
    assert not (legacy_dir / vault.FILE_NAME).exists()
    again = Vault.open(LEGACY_PASS, legacy_dir)
    assert [r["total"] for r in again.records()] == [9, 18]


def test_changing_passphrase_of_an_old_history_works(legacy_dir, fast_kdf):
    Vault.open(LEGACY_PASS, legacy_dir).change_passphrase("a brand new passphrase", fast_kdf)
    assert len(Vault.open("a brand new passphrase", legacy_dir).records()) == 1


def test_cannot_create_a_second_history_next_to_an_old_one(legacy_dir, fast_kdf):
    with pytest.raises(VaultExistsError):
        Vault.create("another passphrase", legacy_dir, fast_kdf)
    assert not (legacy_dir / vault.FILE_NAME).exists()


def test_delete_removes_the_old_history_file(legacy_dir):
    assert vault.delete_vault(legacy_dir) is True
    assert not (legacy_dir / "history.mcv").exists()
    assert not legacy_dir.exists()  # an empty directory named moodcheck is removed too


def test_new_history_file_is_used_when_it_exists(legacy_dir, fast_kdf):
    new = Vault.create("another passphrase", legacy_dir.parent / "lisa", fast_kdf)
    assert new.path.name == "history.lisa"
    shutil.copy(LEGACY_FIXTURE, new.directory / "history.mcv")
    assert Vault.open("another passphrase", new.directory).records() == []


def test_delete_removes_both_files_when_both_exist(legacy_dir, fast_kdf):
    directory = legacy_dir.parent / "lisa"
    Vault.create("another passphrase", directory, fast_kdf)
    shutil.copy(LEGACY_FIXTURE, directory / "history.mcv")
    stale = directory / ".history.mcv.0123abcd.tmp"
    stale.write_bytes(b"x")
    assert vault.delete_vault(directory) is True
    assert not (directory / "history.lisa").exists()
    assert not (directory / "history.mcv").exists()
    assert not stale.exists()


def test_dangling_legacy_symlink_counts_as_a_history(legacy_dir):
    (legacy_dir / "history.mcv").unlink()
    (legacy_dir / "history.mcv").symlink_to(legacy_dir / "nowhere")
    assert Vault.exists(legacy_dir)


def test_build_script_writes_into_the_real_package_directory():
    import importlib.util

    root = Path(__file__).resolve().parents[1]
    spec = importlib.util.spec_from_file_location(
        "bns", root / "scripts" / "build_neutral_subset.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert module.DEFAULT_OUTPUT.parent.is_dir()
