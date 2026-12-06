# Security Policy

## This project is not a crisis service

Lisa is a self-help program, not a clinician. It cannot diagnose anything and it does not
monitor anyone. **If you or someone near you is in crisis or at risk of harm:**

- **United States:** call or text **988** (Suicide & Crisis Lifeline).
- **Elsewhere:** find a local helpline at https://findahelpline.com.
- In an emergency, contact your local emergency services.

Please do not use GitHub issues or security reports to seek help.

## Reporting a vulnerability

Please report security issues privately through GitHub private vulnerability
reporting: open the repository's **Security** tab and choose
**Report a vulnerability**. Do not open a public issue for security problems.
The same private channel is used for Code of Conduct reports.

Include what you found, how to reproduce it, and the version or commit. This is a
volunteer-maintained project, so responses are best effort.

## Scope

The saved check-in history (`history.lisa`, see [docs/privacy.md](docs/privacy.md)) is an
encrypted file: a small JSON header (format version, key-derivation method and settings,
salt, nonce) followed by AES-256-GCM ciphertext, with the header authenticated. The key
comes from the passphrase with Argon2id (scrypt if Argon2id is unavailable), using the
`cryptography` package. Please report any weakness in that format, key handling, file
permissions or deletion the same way, privately. The vault protects a copied file and detects edits to it. It does not
detect rollback to an older copy, deletion, or substitution of another vault with the same
passphrase; it does not defend against malware on an unlocked computer or a weak passphrase;
and because every save writes a new file, earlier versions' blocks and backups can remain on
disk (`delete` and a passphrase change cannot remove them; use full-disk encryption). On
Windows the directory mode and ownership checks are not done. Lisa is not
HIPAA compliant or certified (see [docs/clinical-deployment.md](docs/clinical-deployment.md)).

Of particular interest: ways to make the crisis screen miss clearly worded crisis
language in a harmful way, unintended disclosure of conversation content or saved results, flaws in the history
vault's cryptography, and
vulnerabilities in dependencies or CI configuration.
