import json
import os
import stat
import time

import pytest

from moodcheck import vault
from moodcheck.screening.measures import PHQ9
from moodcheck.vault import (
    Vault,
    VaultCorruptError,
    VaultError,
    VaultExistsError,
    VaultLocationError,
    WeakPassphraseError,
    WrongPassphraseError,
)

PASS = "correct horse battery"
posix_only = pytest.mark.skipif(os.name != "posix", reason="POSIX permissions")


def _result(total_each=1, difficulty=1):
    return PHQ9.score([total_each] * 9, difficulty)


@pytest.fixture
def vdir(tmp_path):
    return tmp_path / "moodcheck"


@pytest.fixture
def made(vdir, fast_kdf):
    v = Vault.create(PASS, vdir)
    v.add(_result())
    return v


def test_round_trip(made, vdir):
    again = Vault.open(PASS, vdir)
    (rec,) = again.records()
    assert rec["measure"] == "phq9" and rec["total"] == 9 and rec["band"] == "Mild"
    assert rec["answers"] == [1] * 9 and rec["difficulty"] == 1 and rec["self_harm"] is True
    assert rec["timestamp"].endswith("+00:00")
    assert set(rec) == set(vault.RECORD_KEYS)


def test_file_is_not_plaintext(made, vdir):
    blob = (vdir / "history.mcv").read_bytes()
    assert b"phq9" not in blob and b"Mild" not in blob
    header = json.loads(blob.split(b"\n", 1)[0])
    assert header["kdf"] == "scrypt" and header["version"] == 1
    assert "salt" in header and "nonce" in header


def test_wrong_passphrase_is_distinct_and_leaves_file(made, vdir):
    before = (vdir / "history.mcv").read_bytes()
    with pytest.raises(WrongPassphraseError) as info:
        Vault.open("not the passphrase", vdir)
    assert "wrong passphrase" in str(info.value)
    assert (vdir / "history.mcv").read_bytes() == before


def test_tampered_ciphertext_rejected(made, vdir):
    path = vdir / "history.mcv"
    blob = bytearray(path.read_bytes())
    blob[-5] ^= 0x01
    path.write_bytes(bytes(blob))
    with pytest.raises(VaultCorruptError) as info:
        Vault.open(PASS, vdir)
    assert "changed or is damaged" in str(info.value)
    assert path.read_bytes() == bytes(blob)  # never rewritten


def test_tampered_header_rejected(made, vdir):
    path = vdir / "history.mcv"
    original = path.read_bytes()
    header_end = original.index(b"\n")
    rejected = 0
    for pos in range(0, header_end, 7):
        blob = bytearray(original)
        blob[pos] ^= 0x01
        path.write_bytes(bytes(blob))
        with pytest.raises((VaultCorruptError, WrongPassphraseError)):
            Vault.open(PASS, vdir)
        rejected += 1
    assert rejected > 10


def test_header_is_authenticated_data(made, vdir):
    # Swap in a header with a changed (but harmless, valid) field: GCM must refuse it.
    path = vdir / "history.mcv"
    header_bytes, _, ct = path.read_bytes().partition(b"\n")
    header = json.loads(header_bytes)
    header["note"] = "x"
    new = json.dumps(header, sort_keys=True, separators=(",", ":")).encode()
    path.write_bytes(new + b"\n" + ct)
    with pytest.raises(VaultCorruptError):
        Vault.open(PASS, vdir)


def test_garbage_and_truncated_files(made, vdir):
    path = vdir / "history.mcv"
    for junk in (b"", b"hello", b"{}\n", b"[1]\nabc", b"\xff\xfe\n"):
        path.write_bytes(junk)
        with pytest.raises(VaultCorruptError):
            Vault.open(PASS, vdir)


def test_hostile_kdf_params_are_refused(made, vdir):
    path = vdir / "history.mcv"
    header_bytes, _, ct = path.read_bytes().partition(b"\n")
    header = json.loads(header_bytes)
    header["kdf"], header["kdf_params"] = (
        "argon2id",
        {"iterations": 1, "lanes": 4, "memory_cost": 2**40},
    )
    path.write_bytes(json.dumps(header).encode() + b"\n" + ct)
    with pytest.raises(VaultCorruptError):
        Vault.open(PASS, vdir)


def test_errors_do_not_leak_internals(made, vdir):
    with pytest.raises(WrongPassphraseError) as info:
        Vault.open("x" * 12, vdir)
    text = str(info.value)
    assert "Traceback" not in text and "InvalidTag" not in text and "Argon" not in text


def test_nonce_differs_between_writes(vdir, fast_kdf):
    v = Vault.create(PASS, vdir)
    nonces = set()
    for _ in range(4):
        v.add(_result())
        header = json.loads((vdir / "history.mcv").read_bytes().split(b"\n", 1)[0])
        nonces.add(header["nonce"])
    assert len(nonces) == 4


@posix_only
def test_permissions(made, vdir):
    assert stat.S_IMODE(vdir.stat().st_mode) == 0o700
    assert stat.S_IMODE((vdir / "history.mcv").stat().st_mode) == 0o600
    assert sorted(p.name for p in vdir.iterdir()) == [".lock", "history.mcv"]  # no temp files


def test_symlink_directory_refused(tmp_path, fast_kdf):
    real = tmp_path / "real"
    real.mkdir()
    link = tmp_path / "link"
    link.symlink_to(real)
    with pytest.raises(VaultLocationError):
        Vault.create(PASS, link)
    assert list(real.iterdir()) == []


@posix_only
def test_directory_owned_by_other_user_refused(vdir, fast_kdf, monkeypatch):
    vdir.mkdir(mode=0o700)
    monkeypatch.setattr(os, "getuid", lambda: os.stat(vdir).st_uid + 1)
    with pytest.raises(VaultLocationError):
        Vault.create(PASS, vdir)


@posix_only
def test_symlinked_history_file_is_not_followed(vdir, fast_kdf, tmp_path):
    vdir.mkdir(mode=0o700)
    target = tmp_path / "elsewhere"
    target.write_bytes(b"x")
    (vdir / "history.mcv").symlink_to(target)
    with pytest.raises(VaultExistsError):
        Vault.create(PASS, vdir)
    with pytest.raises(VaultError):
        Vault.open(PASS, vdir)
    with pytest.raises(VaultLocationError):
        vault.delete_vault(vdir)
    assert target.read_bytes() == b"x"


def test_atomic_write_keeps_old_file_on_failure(made, vdir, monkeypatch):
    path = vdir / "history.mcv"
    before = path.read_bytes()

    def boom(*_a, **_k):
        raise OSError("disk exploded")

    monkeypatch.setattr(os, "replace", boom)
    with pytest.raises(VaultError):
        made.add(_result(2))
    assert path.read_bytes() == before
    assert not [p for p in vdir.iterdir() if p.name.endswith(".tmp")]
    assert len(made.records()) == 1  # in-memory state rolled back too


def test_create_never_overwrites(made, vdir):
    before = (vdir / "history.mcv").read_bytes()
    with pytest.raises(VaultExistsError):
        Vault.create("another passphrase", vdir)
    assert (vdir / "history.mcv").read_bytes() == before


def test_short_passphrase_refused(vdir, fast_kdf):
    with pytest.raises(WeakPassphraseError):
        Vault.create("short", vdir)
    assert not vdir.exists() or list(vdir.iterdir()) == []


def test_export_writes_plaintext_and_refuses_existing(made, tmp_path):
    out = tmp_path / "out.json"
    made.export(out)
    data = json.loads(out.read_text())
    assert data["records"][0]["total"] == 9
    if os.name == "posix":
        assert stat.S_IMODE(out.stat().st_mode) == 0o600
    before = out.read_bytes()
    with pytest.raises(VaultError):
        made.export(out)
    assert out.read_bytes() == before


def test_change_passphrase(made, vdir, fast_kdf):
    path = vdir / "history.mcv"
    old_header = json.loads(path.read_bytes().split(b"\n", 1)[0])
    made.change_passphrase("a brand new passphrase")
    new_header = json.loads(path.read_bytes().split(b"\n", 1)[0])
    assert new_header["salt"] != old_header["salt"]
    with pytest.raises(WrongPassphraseError):
        Vault.open(PASS, vdir)
    assert len(Vault.open("a brand new passphrase", vdir).records()) == 1


def test_delete_removes_file_and_empty_directory(made, vdir):
    assert vault.delete_vault(vdir) is True
    assert not vdir.exists()
    assert vault.delete_vault(vdir) is False


def test_delete_overwrites_before_unlinking(made, vdir, monkeypatch):
    path = vdir / "history.mcv"
    original = path.read_bytes()
    seen = {}
    real_unlink = type(path).unlink

    def spy(self, *a, **k):
        if self == path:
            seen["content"] = path.read_bytes()
        return real_unlink(self, *a, **k)

    monkeypatch.setattr(type(path), "unlink", spy)
    vault.delete_vault(vdir)
    assert len(seen["content"]) == len(original) and seen["content"] != original


def test_delete_keeps_directory_with_other_files(made, vdir):
    (vdir / "other.txt").write_text("keep")
    vault.delete_vault(vdir)
    assert (vdir / "other.txt").exists() and not (vdir / "history.mcv").exists()


def test_records_hold_no_chat_text(made, vdir):
    # The only inputs are a Result; the record has exactly the documented fields.
    (rec,) = made.records()
    assert sorted(rec) == sorted(vault.RECORD_KEYS)


def test_records_sorted_by_time(vdir, fast_kdf):
    from datetime import datetime, timezone

    v = Vault.create(PASS, vdir)
    v.add(_result(2), datetime(2026, 2, 1, tzinfo=timezone.utc))
    v.add(_result(1), datetime(2026, 1, 1, tzinfo=timezone.utc))
    assert [r["total"] for r in v.records()] == [9, 18]


def test_default_data_dir(monkeypatch, tmp_path):
    monkeypatch.delenv("MOODCHECK_DATA_DIR")
    monkeypatch.setattr(vault.sys, "platform", "linux")
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "xdg"))
    assert vault.default_data_dir() == tmp_path / "xdg" / "moodcheck"
    monkeypatch.setenv("XDG_DATA_HOME", "relative/path")  # ignored
    assert vault.default_data_dir() == tmp_path / "home" / ".local" / "share" / "moodcheck"
    monkeypatch.setattr(vault.sys, "platform", "darwin")
    assert vault.default_data_dir() == (
        tmp_path / "home" / "Library" / "Application Support" / "moodcheck"
    )
    monkeypatch.setattr(vault.sys, "platform", "win32")
    monkeypatch.setenv("APPDATA", str(tmp_path / "roaming"))
    assert vault.default_data_dir() == tmp_path / "roaming" / "moodcheck"
    monkeypatch.setenv("MOODCHECK_DATA_DIR", str(tmp_path / "custom"))
    assert vault.default_data_dir() == tmp_path / "custom"


def test_scrypt_fallback_when_argon2id_unavailable(monkeypatch):
    monkeypatch.setattr(vault, "_argon2id_available", lambda: False)
    kdf = vault.default_kdf()
    assert kdf.name == "scrypt" and kdf.params == {"n": 2**17, "r": 8, "p": 1}


def test_real_argon2id_params_round_trip(vdir):
    if not vault._argon2id_available():
        pytest.skip("Argon2id unavailable")
    kdf = vault.default_kdf()
    assert kdf.name == "argon2id" and kdf.params["memory_cost"] == 2**16
    start = time.monotonic()
    try:
        v = Vault.create(PASS, vdir)
    except (MemoryError, VaultError):
        pytest.skip("not enough memory for the real parameters")
    assert Vault.open(PASS, vdir).records() == v.records()
    assert time.monotonic() - start < 10


# --- review fixes ---------------------------------------------------------------------


def test_two_vaults_adding_keep_both_records(vdir, fast_kdf):
    Vault.create(PASS, vdir)
    a, b = Vault.open(PASS, vdir), Vault.open(PASS, vdir)
    a.add(_result(1))
    b.add(_result(2))
    assert [r["total"] for r in Vault.open(PASS, vdir).records()] == [9, 18]
    assert len(b.records()) == 2  # the second writer saw the first one's record


def test_create_never_replaces_a_file_that_appears_concurrently(made, vdir, monkeypatch):
    before = (vdir / "history.mcv").read_bytes()
    monkeypatch.setattr(Vault, "exists", classmethod(lambda cls, directory=None: False))
    with pytest.raises(VaultExistsError):
        Vault.create("another passphrase", vdir)
    assert (vdir / "history.mcv").read_bytes() == before
    assert [p.name for p in vdir.iterdir() if p.name.endswith(".tmp")] == []


def test_encryption_and_key_check_use_different_keys(made, vdir):
    from cryptography.exceptions import InvalidTag
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    header_bytes, _, ct = (vdir / "history.mcv").read_bytes().partition(b"\n")
    header = json.loads(header_bytes)
    import base64

    salt = base64.b64decode(header["salt"])
    master = vault.Kdf(header["kdf"], header["kdf_params"]).derive(PASS, salt)
    with pytest.raises(InvalidTag):
        AESGCM(master).decrypt(base64.b64decode(header["nonce"]), ct, header_bytes)
    enc, check = vault._subkeys(master)
    assert enc != check and master not in (enc, check)
    assert header["key_check"] == vault._key_check(check)


@pytest.mark.parametrize(
    ("kdf", "params"),
    [
        ("argon2id", {"iterations": 11, "lanes": 4, "memory_cost": 2**16}),
        ("argon2id", {"iterations": 3, "lanes": 9, "memory_cost": 2**16}),
        ("argon2id", {"iterations": 3, "lanes": 4, "memory_cost": 2**20}),
        ("scrypt", {"n": 2**19, "r": 8, "p": 1}),
        ("scrypt", {"n": 2**17, "r": 9, "p": 1}),
        ("scrypt", {"n": 2**17, "r": 8, "p": 5}),
    ],
)
def test_kdf_caps_reject_quickly(made, vdir, kdf, params):
    path = vdir / "history.mcv"
    header_bytes, _, ct = path.read_bytes().partition(b"\n")
    header = json.loads(header_bytes)
    header["kdf"], header["kdf_params"] = kdf, params
    path.write_bytes(json.dumps(header).encode() + b"\n" + ct)
    start = time.monotonic()
    with pytest.raises(VaultCorruptError):
        Vault.open(PASS, vdir)
    assert time.monotonic() - start < 1


def test_default_kdf_params_are_within_caps():
    for kdf in (
        vault.Kdf("argon2id", dict(vault.ARGON2ID_PARAMS)),
        vault.Kdf("scrypt", dict(vault.SCRYPT_PARAMS)),
    ):
        kdf.check_limits()


def test_wrong_passphrase_message_admits_settings_edits(made, vdir):
    with pytest.raises(WrongPassphraseError, match="key settings were changed"):
        Vault.open("x" * 12, vdir)


def test_whitespace_only_passphrase_refused(vdir, fast_kdf):
    for bad in ("        ", "a b c d e f g", " \t\n   x    y "):
        with pytest.raises(WeakPassphraseError):
            Vault.create(bad, vdir)


def test_relative_data_dir_refused(monkeypatch, tmp_path):
    monkeypatch.setenv("MOODCHECK_DATA_DIR", "relative/dir")
    with pytest.raises(VaultLocationError, match="absolute"):
        vault.default_data_dir()


@posix_only
def test_existing_loose_directory_is_refused_not_chmodded(vdir, fast_kdf):
    vdir.mkdir(mode=0o755)
    vdir.chmod(0o755)
    with pytest.raises(VaultLocationError, match="chmod 700"):
        Vault.create(PASS, vdir)
    assert stat.S_IMODE(vdir.stat().st_mode) == 0o755
    assert list(vdir.iterdir()) == []


@posix_only
def test_new_directory_is_private(vdir, fast_kdf):
    Vault.create(PASS, vdir)
    assert stat.S_IMODE(vdir.stat().st_mode) == 0o700


def test_delete_removes_stale_temp_and_lock_files(tmp_path, fast_kdf):
    d = tmp_path / "moodcheck"
    Vault.create(PASS, d).add(_result())
    (d / ".history.mcv.abc123.tmp").write_bytes(b"old ciphertext")
    assert vault.delete_vault(d) is True
    assert not d.exists()


def test_delete_keeps_directory_not_named_moodcheck(tmp_path, fast_kdf):
    other = tmp_path / "Documents"
    Vault.create(PASS, other)
    assert vault.delete_vault(other) is True
    assert other.exists() and list(other.iterdir()) == []


def test_delete_fails_loudly_if_file_is_still_there(made, vdir, monkeypatch):
    monkeypatch.setattr(vault.Path, "unlink", lambda self, missing_ok=False: None)
    with pytest.raises(VaultError):
        vault.delete_vault(vdir)


def test_write_failures_become_vault_errors_without_temp_paths(made, vdir, monkeypatch):
    def boom(*_a, **_k):
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(os, "replace", boom)
    with pytest.raises(VaultError) as info:
        made.add(_result(2))
    assert ".tmp" not in str(info.value) and str(vdir) not in str(info.value)
    assert len(made.records()) == 1


def test_exists_oserror_becomes_vault_error(vdir, monkeypatch):
    def boom(self, *a, **k):
        raise PermissionError(13, "Permission denied")

    monkeypatch.setattr(vault.Path, "exists", boom)
    with pytest.raises(VaultError):
        Vault.exists(vdir)


def test_no_home_directory_is_a_vault_error(monkeypatch):
    monkeypatch.delenv("MOODCHECK_DATA_DIR")
    monkeypatch.delenv("XDG_DATA_HOME", raising=False)
    monkeypatch.setattr(vault.sys, "platform", "linux")

    def no_home():
        raise RuntimeError("Could not determine home directory.")

    monkeypatch.setattr(vault.Path, "home", staticmethod(no_home))
    with pytest.raises(VaultError):
        vault.default_data_dir()


def test_refresh_picks_up_records_added_by_another_writer(made, vdir):
    other = Vault.open(PASS, vdir)
    other.add(_result(2))
    assert len(made.records()) == 1
    assert len(made.refresh()) == 2
    assert len(made.records()) == 2


def test_refresh_refuses_a_replaced_file(made, vdir, fast_kdf):
    vault.delete_vault(vdir)
    Vault.create("another passphrase!", vdir)
    with pytest.raises(VaultError, match="replaced"):
        made.refresh()
