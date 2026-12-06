"""An encrypted, passphrase-protected local history of check-in results.

What is stored: check-in results (measure, UTC time, answers, total, band, the self-harm
flag, the difficulty answer) and, if the user wrote one, their personal safety plan (see
``safety_plan.py``): a mapping of section name to a list of short text entries. Never chat
text. The plan lives in the same encrypted payload under the key ``safety_plan``; files
without it are read as "no plan".

File format (``history.lisa``): one line of compact JSON (the header: format version,
key-derivation name and parameters, base64 salt and nonce, a key check), a newline, then
the AES-256-GCM ciphertext of a JSON payload. The header bytes are the GCM associated
data, so changing any header byte makes decryption fail.

The passphrase goes through Argon2id (parameters from the ``cryptography`` documentation),
or scrypt where the OpenSSL build has no Argon2id. HKDF-SHA256 then splits that output
into two keys with different labels: one for AES-GCM, one for the key check (an HMAC of a
constant). The check lets a wrong passphrase be reported quickly; a header edit looks the
same as a wrong passphrase. There is no recovery: lose the passphrase and the history is
gone.

Writes take an exclusive lock on a ``.lock`` file in the data directory (``fcntl.flock``
on POSIX, ``msvcrt.locking`` on Windows) and re-read the current file first, so two
Lisa processes do not lose each other's records. A new file is published with
``os.link`` so it can never replace an existing one (where hard links are unsupported,
``O_EXCL`` on the final name is the fallback; a crash then can leave a partial file).

This protects the file against someone who copies it, and detects edits to it. It does not
detect a rollback to an older copy, deletion, or substitution of another vault made with
the same passphrase. It does not protect against malware on an unlocked computer or
against a weak passphrase. Every save writes a new file, so blocks of earlier versions may
stay on disk until the file system reuses them.

Sources: https://cryptography.io/en/latest/hazmat/primitives/aead/ and
https://cryptography.io/en/latest/hazmat/primitives/key-derivation-functions/
"""

from __future__ import annotations

import base64
import binascii
import contextlib
import errno
import hashlib
import hmac
import json
import os
import secrets
import sys
import time
import unicodedata
import warnings
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from cryptography.exceptions import InvalidTag, UnsupportedAlgorithm
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.argon2 import Argon2id
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from cryptography.hazmat.primitives.kdf.scrypt import Scrypt

FORMAT_VERSION = 1
# A file that holds a safety plan is written with this version, so a Lisa from before safety
# plans refuses to open it (and so cannot rewrite it and silently drop the plan). Files
# without a plan keep version 1.
PLAN_FORMAT_VERSION = 2
_READABLE_VERSIONS = (FORMAT_VERSION, PLAN_FORMAT_VERSION)
FILE_NAME = "history.lisa"
MIN_PASSPHRASE_LENGTH = 8  # characters other than whitespace
LOCK_NAME = ".lock"
LOCK_WAIT_SECONDS = 10.0
DIRECTORY_NAME = "lisa"
# Names used before the project was renamed from moodcheck. Existing histories keep working.
LEGACY_FILE_NAME = "history.mcv"
LEGACY_DIRECTORY_NAME = "moodcheck"
LEGACY_DATA_DIR_VARIABLE = "MOODCHECK_DATA_DIR"
_legacy_variable_warned = False  # the deprecation warning shows once per process
_FORMATS = ("lisa-vault", "moodcheck-vault")  # the first is written; both are read
MAX_FILE_BYTES = 64 * 1024 * 1024
# Key-derivation labels are part of the file format, not branding. They keep their original
# values so a history saved before the rename still decrypts. Do not "fix" the names.
_KEY_CHECK_LABEL = b"moodcheck-vault-key-check"
_ENC_INFO = b"moodcheck vault enc v1"
_CHECK_INFO = b"moodcheck vault check v1"

NO_RECOVERY_WARNING = (
    "There is NO recovery: if you forget this passphrase, your saved history cannot be "
    "read by anyone, including the author of this program."
)
DELETE_NOTE = (
    "The file was overwritten once with random data and removed. On SSDs, with journaling "
    "or snapshot file systems, and in backups, old copies can survive: full-disk "
    "encryption is the dependable protection."
)
EXPORT_WARNING = (
    "The exported file is NOT encrypted. Anyone who can read it can read your results. "
    "Keep it somewhere private and delete it when you no longer need it."
)


class VaultError(Exception):
    """Base class; the message is safe to show to the user."""


class VaultLocationError(VaultError):
    """The data directory is unsafe to use (a symlink, or owned by someone else)."""


class VaultExistsError(VaultError):
    """A history file is already there."""


class VaultMissingError(VaultError):
    """There is no history file yet."""


class WrongPassphraseError(VaultError):
    """The passphrase does not match this history file."""


class VaultCorruptError(VaultError):
    """The file is damaged, was changed, or is not a lisa history file."""


class NoTerminalError(VaultError):
    """A passphrase was needed but there is no interactive terminal to type it in."""


class WeakPassphraseError(VaultError):
    """The new passphrase is too short."""


@dataclass(frozen=True)
class Kdf:
    """A key-derivation function and its parameters."""

    name: str  # "argon2id" or "scrypt"
    params: dict[str, int]

    def derive(self, passphrase: str, salt: bytes) -> bytes:
        material = _normalise(passphrase)
        try:
            if self.name == "argon2id":
                return Argon2id(
                    salt=salt,
                    length=32,
                    iterations=self.params["iterations"],
                    lanes=self.params["lanes"],
                    memory_cost=self.params["memory_cost"],
                ).derive(material)
            if self.name == "scrypt":
                return Scrypt(
                    salt=salt,
                    length=32,
                    n=self.params["n"],
                    r=self.params["r"],
                    p=self.params["p"],
                ).derive(material)
        except UnsupportedAlgorithm:
            raise VaultError(f"this system's cryptography library cannot run {self.name}") from None
        except (ValueError, KeyError, MemoryError):
            raise VaultCorruptError(
                "the history file uses key settings this system cannot run"
            ) from None
        raise VaultCorruptError("the history file uses an unknown key-derivation method")

    def check_limits(self) -> None:
        """Refuse parameters a damaged or hostile file could use to exhaust memory."""
        limits = {
            "argon2id": {"iterations": 10, "lanes": 8, "memory_cost": 2**19},  # 512 MiB
            "scrypt": {"n": 2**18, "r": 8, "p": 4},
        }.get(self.name)
        if limits is None or set(self.params) != set(limits):
            raise VaultCorruptError("the history file uses an unknown key-derivation method")
        for key, top in limits.items():
            value = self.params[key]
            if type(value) is not int or not 1 <= value <= top:
                raise VaultCorruptError("the history file has invalid key settings")


# RFC 9106 section 4, second recommended option (64 MiB), so a laptop with little
# free memory can still unlock the history. https://www.rfc-editor.org/rfc/rfc9106#section-4
ARGON2ID_PARAMS = {"iterations": 3, "lanes": 4, "memory_cost": 2**16}
SCRYPT_PARAMS = {"n": 2**17, "r": 8, "p": 1}


def _argon2id_available() -> bool:
    try:
        Argon2id(salt=b"\0" * 16, length=32, iterations=1, lanes=1, memory_cost=8).derive(b"probe")
    except UnsupportedAlgorithm:
        return False
    return True


def default_kdf() -> Kdf:
    """Argon2id with the documented parameters; scrypt if Argon2id is unavailable."""
    if _argon2id_available():
        return Kdf("argon2id", dict(ARGON2ID_PARAMS))
    return Kdf("scrypt", dict(SCRYPT_PARAMS))


def _normalise(passphrase: str) -> bytes:
    return unicodedata.normalize("NFC", passphrase).encode("utf-8")


def check_new_passphrase(passphrase: str) -> None:
    if len("".join(passphrase.split())) < MIN_PASSPHRASE_LENGTH:
        raise WeakPassphraseError(
            f"the passphrase must be at least {MIN_PASSPHRASE_LENGTH} characters long, "
            "not counting spaces"
        )


# --- location -------------------------------------------------------------------------


def default_data_dir() -> Path:
    """``$LISA_DATA_DIR``, else the platform's per-user data directory plus ``lisa``.

    Two fallbacks keep an upgrade from losing history: ``$MOODCHECK_DATA_DIR`` is read (with
    a deprecation warning, shown once per process) when ``LISA_DATA_DIR`` is unset, and an
    existing ``moodcheck`` directory is used while no ``lisa`` directory exists yet.
    """
    name = "LISA_DATA_DIR"
    override = os.environ.get(name)
    if not override and os.environ.get(LEGACY_DATA_DIR_VARIABLE):
        global _legacy_variable_warned
        name, override = LEGACY_DATA_DIR_VARIABLE, os.environ[LEGACY_DATA_DIR_VARIABLE]
        if not _legacy_variable_warned:
            warnings.warn(
                f"{LEGACY_DATA_DIR_VARIABLE} is deprecated; set LISA_DATA_DIR instead",
                FutureWarning,
                stacklevel=2,
            )
            _legacy_variable_warned = True  # after warn(): under -W error it is not "used up"
    if override:
        path = Path(override)
        if not path.is_absolute():
            raise VaultLocationError(f"{name} must be an absolute path")
        return path
    if sys.platform == "win32":
        base = Path(os.environ.get("APPDATA", ""))
        fallback: tuple[str, ...] = ("AppData", "Roaming")
    elif sys.platform == "darwin":
        base = Path()
        fallback = ("Library", "Application Support")
    else:
        base = Path(os.environ.get("XDG_DATA_HOME", ""))
        fallback = (".local", "share")
    # A relative base is ignored (the XDG rule): the working directory must not pick the file.
    if not base.is_absolute():
        try:
            base = Path.home().joinpath(*fallback)
        except (RuntimeError, KeyError, OSError) as exc:
            raise VaultLocationError("cannot find your home directory") from exc
    current, legacy = base / DIRECTORY_NAME, base / LEGACY_DIRECTORY_NAME
    # Use the old directory while it holds the only history, even if an empty ``lisa``
    # directory has appeared, so the old history is never silently left behind.
    if not (current / FILE_NAME).exists() and (legacy / LEGACY_FILE_NAME).exists():
        return legacy
    return current


def history_file_name(directory: Path) -> str:
    """Name of the history file in ``directory`` (the old name if only that one exists)."""
    return _history_name(directory)


def _history_name(directory: Path) -> str:
    """``history.lisa``, or ``history.mcv`` if only that older file is in ``directory``."""
    current = directory / FILE_NAME
    legacy = directory / LEGACY_FILE_NAME
    if (
        not current.exists()
        and not current.is_symlink()
        and (legacy.exists() or legacy.is_symlink())
    ):
        return LEGACY_FILE_NAME
    return FILE_NAME


def _secure_directory(directory: Path, create: bool) -> None:
    """Make sure ``directory`` exists (if ``create``) and is private to this user.

    A directory Lisa creates is made 0700. One that already exists is never
    changed: if other users can reach it, the user is told to fix it.
    """
    try:
        if directory.is_symlink():
            raise VaultLocationError(f"{directory} is a symbolic link; refusing to use it")
        if create:
            try:
                directory.parent.mkdir(parents=True, exist_ok=True)
                directory.mkdir(mode=0o700)
                if os.name == "posix":
                    directory.chmod(0o700)  # our own new directory: independent of the umask
            except FileExistsError:
                pass
        info = directory.lstat()
    except FileNotFoundError:
        raise VaultMissingError("there is no saved history yet") from None
    except OSError as exc:
        raise VaultLocationError(f"cannot use {directory}: {exc.strerror}") from None
    if not directory.is_dir():
        raise VaultLocationError(f"{directory} is not a directory")
    if os.name == "posix":
        if info.st_uid != os.getuid():
            raise VaultLocationError(f"{directory} is owned by another user; refusing to use it")
        if info.st_mode & 0o077:
            raise VaultLocationError(
                f"{directory} can be read by other users. Make it private with: "
                f"chmod 700 {directory}"
            )


@contextmanager
def _locked(directory: Path) -> Iterator[None]:
    """Hold an exclusive lock on ``directory/.lock`` (waits up to ``LOCK_WAIT_SECONDS``)."""
    lock_path = directory / LOCK_NAME
    try:
        fd = os.open(lock_path, os.O_RDWR | os.O_CREAT | getattr(os, "O_NOFOLLOW", 0), 0o600)
    except OSError as exc:
        raise VaultError(f"cannot lock the history: {exc.strerror}") from None
    try:
        deadline = time.monotonic() + LOCK_WAIT_SECONDS
        while True:
            try:
                _try_lock(fd)
                break
            except OSError:
                if time.monotonic() >= deadline:
                    raise VaultError(
                        "another Lisa command is using the history; try again"
                    ) from None
                time.sleep(0.05)
        try:
            yield
        finally:
            with contextlib.suppress(OSError):
                _unlock_fd(fd)
    finally:
        os.close(fd)


def _try_lock(fd: int) -> None:
    if sys.platform == "win32":
        import msvcrt

        os.lseek(fd, 0, os.SEEK_SET)
        msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
    else:
        import fcntl

        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)


def _unlock_fd(fd: int) -> None:
    if sys.platform == "win32":
        import msvcrt

        os.lseek(fd, 0, os.SEEK_SET)
        msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
    else:
        import fcntl

        fcntl.flock(fd, fcntl.LOCK_UN)


# --- file format ----------------------------------------------------------------------


def _b64(data: bytes) -> str:
    return base64.b64encode(data).decode("ascii")


def _unb64(text: Any) -> bytes:
    if not isinstance(text, str):
        raise VaultCorruptError("the history file header is damaged")
    try:
        return base64.b64decode(text, validate=True)
    except (binascii.Error, ValueError):
        raise VaultCorruptError("the history file header is damaged") from None


def _subkeys(master: bytes) -> tuple[bytes, bytes]:
    """(encryption key, key-check key) from the KDF output, with HKDF-SHA256."""
    enc = HKDF(algorithm=hashes.SHA256(), length=32, salt=None, info=_ENC_INFO).derive(master)
    check = HKDF(algorithm=hashes.SHA256(), length=32, salt=None, info=_CHECK_INFO).derive(master)
    return enc, check


def _key_check(check_key: bytes) -> str:
    return hmac.new(check_key, _KEY_CHECK_LABEL, hashlib.sha256).hexdigest()


def _header_bytes(
    kdf: Kdf, salt: bytes, nonce: bytes, check_key: bytes, version: int = FORMAT_VERSION
) -> bytes:
    header = {
        "format": "lisa-vault",
        "version": version,
        "kdf": kdf.name,
        "kdf_params": kdf.params,
        "salt": _b64(salt),
        "nonce": _b64(nonce),
        "cipher": "aes-256-gcm",
        "key_check": _key_check(check_key),
    }
    return json.dumps(header, sort_keys=True, separators=(",", ":")).encode("ascii")


def _parse(blob: bytes) -> tuple[bytes, dict[str, Any], bytes]:
    """Split a file into (header bytes, parsed header, ciphertext)."""
    header_bytes, sep, ciphertext = blob.partition(b"\n")
    if not sep:
        raise VaultCorruptError("this is not a lisa history file")
    try:
        header = json.loads(header_bytes)
    except (ValueError, RecursionError):
        raise VaultCorruptError("this is not a lisa history file") from None
    if not isinstance(header, dict) or header.get("format") not in _FORMATS:
        raise VaultCorruptError("this is not a lisa history file")
    if header.get("version") not in _READABLE_VERSIONS or header.get("cipher") != "aes-256-gcm":
        raise VaultCorruptError("this history file was written by a different version of Lisa")
    return header_bytes, header, ciphertext


# --- safety plan ------------------------------------------------------------------------

Plan = dict[str, list[str]]
MAX_PLAN_SECTIONS = 12
MAX_PLAN_ENTRIES = 30  # per section
MAX_ENTRY_CHARS = 500


def _valid_plan(plan: Any) -> bool:
    return (
        isinstance(plan, dict)
        and len(plan) <= MAX_PLAN_SECTIONS
        and all(
            isinstance(key, str)
            and isinstance(entries, list)
            and len(entries) <= MAX_PLAN_ENTRIES
            and all(isinstance(e, str) and len(e) <= MAX_ENTRY_CHARS for e in entries)
            for key, entries in plan.items()
        )
    )


# --- records --------------------------------------------------------------------------

RECORD_KEYS = ("measure", "timestamp", "answers", "total", "band", "self_harm", "difficulty")


def make_record(result: Any, now: datetime | None = None) -> dict[str, Any]:
    """A storable record from a screening ``Result``. Holds no chat text."""
    moment = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    return {
        "measure": result.measure_id,
        "timestamp": moment.isoformat(timespec="seconds"),
        "answers": list(result.answers),
        "total": result.total,
        "band": result.band,
        "self_harm": bool(result.self_harm),
        "difficulty": result.difficulty,
    }


def _valid_record(record: Any) -> bool:
    return (
        isinstance(record, dict)
        and set(record) == set(RECORD_KEYS)
        and isinstance(record["measure"], str)
        and isinstance(record["timestamp"], str)
        and isinstance(record["answers"], list)
        and all(type(a) is int for a in record["answers"])
        and type(record["total"]) is int
        and isinstance(record["band"], str)
        and type(record["self_harm"]) is bool
        and (record["difficulty"] is None or type(record["difficulty"]) is int)
    )


# --- files ----------------------------------------------------------------------------


def _why(exc: OSError) -> str:
    return exc.strerror or "unknown error"


def _read_file(path: Path) -> bytes:
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
    try:
        fd = os.open(path, flags)
    except FileNotFoundError:
        raise VaultMissingError("there is no saved history yet") from None
    except OSError as exc:
        raise VaultError(f"cannot read the history file: {_why(exc)}") from None
    try:
        with os.fdopen(fd, "rb") as fh:
            blob = fh.read(MAX_FILE_BYTES + 1)
    except OSError as exc:
        raise VaultError(f"cannot read the history file: {_why(exc)}") from None
    if len(blob) > MAX_FILE_BYTES:
        raise VaultCorruptError("the history file is far too large to be a lisa history")
    return blob


def _fsync_directory(directory: Path) -> None:
    if os.name != "posix":
        return
    with contextlib.suppress(OSError):
        fd = os.open(directory, os.O_RDONLY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)


def _write_new_file(path: Path, data: bytes) -> None:
    """Create ``path`` (0600, must not exist), write, fsync. Remove it again on failure."""
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
            fh.flush()
            os.fsync(fh.fileno())
    except BaseException:
        path.unlink(missing_ok=True)
        raise


_NO_HARD_LINKS = {
    getattr(errno, name)
    for name in ("EPERM", "ENOTSUP", "EOPNOTSUPP", "ENOSYS")
    if hasattr(errno, name)
}


def _publish(directory: Path, blob: bytes, replace: bool) -> None:
    """Put ``blob`` at the history path via a temp file.

    ``replace=False`` never replaces an existing file (``os.link`` fails if the name is
    taken); on file systems without hard links it falls back to ``O_EXCL`` on the final
    name, which is not atomic.
    """
    name = _history_name(directory)
    final = directory / name
    tmp = directory / f".{name}.{secrets.token_hex(8)}.tmp"
    try:
        _write_new_file(tmp, blob)
        if replace:
            os.replace(tmp, final)
        else:
            try:
                os.link(tmp, final)
            except FileExistsError:
                raise
            except OSError as exc:
                if exc.errno not in _NO_HARD_LINKS:
                    raise
                _write_new_file(final, blob)
    except FileExistsError:
        raise VaultExistsError(f"a history file already exists at {final}") from None
    except OSError as exc:
        raise VaultError(f"cannot save the history file: {_why(exc)}") from None
    finally:
        with contextlib.suppress(OSError):
            tmp.unlink(missing_ok=True)
    _fsync_directory(directory)


def _encode(
    kdf: Kdf,
    salt: bytes,
    enc: bytes,
    check: bytes,
    records: list[dict[str, Any]],
    plan: Plan | None = None,
) -> bytes:
    nonce = secrets.token_bytes(12)  # fresh for every write
    version = FORMAT_VERSION if plan is None else PLAN_FORMAT_VERSION
    header = _header_bytes(kdf, salt, nonce, check, version)
    body: dict[str, Any] = {"records": records}
    if plan is not None:
        body["safety_plan"] = plan
    payload = json.dumps(body, separators=(",", ":")).encode("utf-8")
    return header + b"\n" + AESGCM(enc).encrypt(nonce, payload, header)


def _header_fields(header: dict[str, Any]) -> tuple[Kdf, bytes, bytes]:
    try:
        kdf = Kdf(str(header["kdf"]), dict(header["kdf_params"]))
    except (KeyError, TypeError, ValueError):
        raise VaultCorruptError("the history file header is damaged") from None
    kdf.check_limits()
    salt = _unb64(header.get("salt"))
    nonce = _unb64(header.get("nonce"))
    if len(salt) != 16 or len(nonce) != 12:
        raise VaultCorruptError("the history file header is damaged")
    return kdf, salt, nonce


def _decrypt(
    enc: bytes, nonce: bytes, ciphertext: bytes, header_bytes: bytes
) -> tuple[list[dict[str, Any]], Plan | None]:
    try:
        plain = AESGCM(enc).decrypt(nonce, ciphertext, header_bytes)
    except InvalidTag:
        raise VaultCorruptError(
            "the history file has been changed or is damaged and cannot be read; "
            "it was left untouched"
        ) from None
    return _load_records(plain)


def _key_matches(header: dict[str, Any], check: bytes) -> bool:
    expected = header.get("key_check")
    return isinstance(expected, str) and hmac.compare_digest(expected, _key_check(check))


class Vault:
    """An unlocked history. Build one with ``create`` or ``open``."""

    def __init__(
        self,
        directory: Path,
        keys: tuple[bytes, bytes],
        kdf: Kdf,
        salt: bytes,
        records: list[dict[str, Any]],
        plan: Plan | None = None,
    ) -> None:
        self.directory = directory
        self._enc, self._check = keys  # kept for this session only
        self._kdf = kdf
        self._salt = salt
        self._records = records
        self._plan = plan

    @property
    def path(self) -> Path:
        return self.directory / _history_name(self.directory)

    # construction

    @classmethod
    def exists(cls, directory: Path | None = None) -> bool:
        directory = directory or default_data_dir()
        try:
            path = directory / _history_name(directory)
            return path.exists() or path.is_symlink()
        except OSError as exc:
            raise VaultError(f"cannot check for the history file: {_why(exc)}") from None

    @classmethod
    def create(
        cls, passphrase: str, directory: Path | None = None, kdf: Kdf | None = None
    ) -> Vault:
        """Make a new, empty history. Never replaces an existing file."""
        directory = directory or default_data_dir()
        check_new_passphrase(passphrase)
        _secure_directory(directory, create=True)
        kdf = kdf or default_kdf()
        salt = secrets.token_bytes(16)
        keys = _subkeys(kdf.derive(passphrase, salt))
        with _locked(directory):
            if cls.exists(directory):
                raise VaultExistsError(
                    f"a history file already exists at {directory / _history_name(directory)}"
                )
            _publish(directory, _encode(kdf, salt, *keys, []), replace=False)
        return cls(directory, keys, kdf, salt, [])

    @classmethod
    def open(cls, passphrase: str, directory: Path | None = None) -> Vault:
        """Unlock the history. Raises ``WrongPassphraseError`` or ``VaultCorruptError``."""
        directory = directory or default_data_dir()
        _secure_directory(directory, create=False)
        blob = _read_file(directory / _history_name(directory))
        header_bytes, header, ciphertext = _parse(blob)
        kdf, salt, nonce = _header_fields(header)
        keys = _subkeys(kdf.derive(passphrase, salt))
        if not _key_matches(header, keys[1]):
            raise WrongPassphraseError("wrong passphrase, or the file's key settings were changed")
        records, plan = _decrypt(keys[0], nonce, ciphertext, header_bytes)
        return cls(directory, keys, kdf, salt, records, plan)

    # operations

    def records(self) -> list[dict[str, Any]]:
        """All records, oldest first."""
        return sorted((dict(r) for r in self._records), key=lambda r: r["timestamp"])

    def _reload(self) -> tuple[list[dict[str, Any]], Plan | None]:
        """The records and plan currently on disk. Call with the lock held."""
        header_bytes, header, ciphertext = _parse(_read_file(self.path))
        kdf, salt, nonce = _header_fields(header)
        if kdf != self._kdf or salt != self._salt or not _key_matches(header, self._check):
            raise VaultError(
                "the history file was replaced by another program; run the command again"
            )
        return _decrypt(self._enc, nonce, ciphertext, header_bytes)

    def refresh(self) -> list[dict[str, Any]]:
        """Re-read the file (other programs may have added records) and return all records.

        Raises ``VaultError`` if the file is gone or was replaced by another history.
        """
        with _locked(self.directory):
            self._records, self._plan = self._reload()
        return self.records()

    def add(self, result: Any, now: datetime | None = None) -> dict[str, Any]:
        """Append a record. Re-reads the file under a lock so other writers' records stay."""
        record = make_record(result, now)
        with _locked(self.directory):
            current, plan = self._reload()
            records = [*current, record]
            blob = _encode(self._kdf, self._salt, self._enc, self._check, records, plan)
            _publish(self.directory, blob, replace=True)
            self._records, self._plan = records, plan
        return record

    def safety_plan(self) -> Plan | None:
        """The saved safety plan (a copy), or ``None`` if there is none."""
        return None if self._plan is None else {k: list(v) for k, v in self._plan.items()}

    def set_safety_plan(self, plan: Plan) -> None:
        """Save ``plan`` (replacing any earlier one), keeping every record."""
        if not _valid_plan(plan):
            raise VaultError("the safety plan is too large or malformed")
        with _locked(self.directory):
            records, _ = self._reload()
            blob = _encode(self._kdf, self._salt, self._enc, self._check, records, plan)
            _publish(self.directory, blob, replace=True)
            self._records, self._plan = records, {k: list(v) for k, v in plan.items()}

    def clear_safety_plan(self) -> None:
        """Remove the plan and keep the records. If the file then holds nothing at all, it is
        overwritten and removed like ``delete_vault`` does, so no empty file is left behind.
        """
        try:
            for path in (self.directory, self.path):
                if path.is_symlink():
                    raise VaultLocationError(f"{path} is a symbolic link; refusing to use it")
            with _locked(self.directory):  # one lock for the check and the removal
                records, _ = self._reload()
                if records:
                    blob = _encode(self._kdf, self._salt, self._enc, self._check, records, None)
                    _publish(self.directory, blob, replace=True)
                    self._records, self._plan = records, None
                    return
                for stale in sorted(self.directory.glob(f".{self.path.name}.*.tmp")):
                    _wipe_and_unlink(stale)
                _wipe_and_unlink(self.path)
            self._records, self._plan = [], None
            _remove_lock_and_directory(self.directory)
        except OSError as exc:
            raise VaultError(f"cannot delete the safety plan: {_why(exc)}") from None

    def export(self, out: Path) -> None:
        """Write the records as plaintext JSON to a new file (0600). Never overwrites."""
        data = json.dumps({"records": self.records()}, indent=2).encode("utf-8") + b"\n"
        try:
            _write_new_file(out, data)
        except FileExistsError:
            raise VaultError(f"{out} already exists; choose a new file name") from None
        except OSError as exc:
            raise VaultError(f"cannot write {out}: {_why(exc)}") from None

    def change_passphrase(self, new_passphrase: str, kdf: Kdf | None = None) -> None:
        """Re-encrypt under a new passphrase with a new random salt."""
        check_new_passphrase(new_passphrase)
        new_kdf = kdf or self._kdf
        salt = secrets.token_bytes(16)
        keys = _subkeys(new_kdf.derive(new_passphrase, salt))
        with _locked(self.directory):
            records, plan = self._reload()
            _publish(self.directory, _encode(new_kdf, salt, *keys, records, plan), replace=True)
            self._enc, self._check = keys
            self._kdf, self._salt, self._records, self._plan = new_kdf, salt, records, plan


def _load_records(plain: bytes) -> tuple[list[dict[str, Any]], Plan | None]:
    try:
        payload = json.loads(plain)
    except (ValueError, RecursionError):
        raise VaultCorruptError("the history file has been damaged") from None
    records = payload.get("records") if isinstance(payload, dict) else None
    if not isinstance(records, list) or not all(_valid_record(r) for r in records):
        raise VaultCorruptError("the history file has been damaged")
    plan = payload.get("safety_plan")
    if plan is not None and not _valid_plan(plan):
        raise VaultCorruptError("the history file has been damaged")
    return records, plan


def _wipe_and_unlink(path: Path) -> None:
    """Overwrite a file once with random bytes, fsync, unlink. A symlink is just unlinked."""
    if path.is_symlink():
        path.unlink()
        return
    size = path.stat().st_size
    fd = os.open(path, os.O_WRONLY | getattr(os, "O_NOFOLLOW", 0))
    with os.fdopen(fd, "wb") as fh:
        remaining = size
        while remaining > 0:
            chunk = min(remaining, 1 << 20)
            fh.write(secrets.token_bytes(chunk))
            remaining -= chunk
        fh.flush()
        os.fsync(fh.fileno())
    path.unlink()


def _remove_lock_and_directory(directory: Path) -> None:
    """After the file is gone: drop the lock file, and the directory if it is ours and empty."""
    (directory / LOCK_NAME).unlink(missing_ok=True)
    if directory.name in (DIRECTORY_NAME, LEGACY_DIRECTORY_NAME):
        with contextlib.suppress(OSError):  # not empty, or not ours to remove
            directory.rmdir()


def delete_vault(directory: Path | None = None) -> bool:
    """Overwrite the history file (and stale temp files) once with random bytes, unlink them.

    Also removes the lock file, and the directory if it is named ``lisa`` and empty.
    Returns False if there was nothing to delete. No passphrase is needed. Raises
    ``VaultError`` if the file is still there afterwards. See ``DELETE_NOTE`` for what this
    cannot guarantee.
    """
    directory = directory or default_data_dir()
    paths = [directory / FILE_NAME, directory / LEGACY_FILE_NAME]  # both, so none is left behind
    try:
        if directory.is_symlink():
            raise VaultLocationError(f"{directory} is a symbolic link; refusing to use it")
        for path in paths:
            if path.is_symlink():
                raise VaultLocationError(f"{path} is a symbolic link; refusing to use it")
        present = [path for path in paths if path.exists()]
        stale = (
            sorted(
                t
                for name in (FILE_NAME, LEGACY_FILE_NAME)
                for t in directory.glob(f".{name}.*.tmp")
            )
            if directory.is_dir()
            else []
        )
        if not present and not stale:
            return False
        with _locked(directory):
            for target in [*stale, *present]:
                _wipe_and_unlink(target)
        _remove_lock_and_directory(directory)
        if any(path.exists() for path in paths):
            raise VaultError("the history file is still there after deleting it")
    except OSError as exc:
        raise VaultError(f"cannot delete the history file: {_why(exc)}") from None
    return True
