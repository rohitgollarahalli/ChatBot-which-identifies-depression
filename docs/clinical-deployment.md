# Using moodcheck in a HIPAA-regulated setting

**moodcheck is not HIPAA compliant and is not certified, and no software can be compliant
by itself.** HIPAA obligations fall on organizations and the way they run their systems.
Nothing in this project claims otherwise.

## Who HIPAA applies to

HIPAA applies to covered entities (health plans, clearinghouses, and health care providers
that transmit certain transactions electronically) and to business associates, the outside
parties that handle protected health information for them under a written agreement
([CMS](https://www.cms.gov/priorities/key-initiatives/burden-reduction/administrative-simplification/hipaa/covered-entities);
definitions in [45 CFR 160.103](https://www.law.cornell.edu/cfr/text/45/160.103)).

A person using moodcheck on their own computer, not on behalf of a covered entity, is
generally outside HIPAA. If a covered entity or business associate deploys it, the duties
sit with that organization.

## What moodcheck gives an operator, and what it does not

The Security Rule's technical safeguards are in
[45 CFR 164.312](https://www.law.cornell.edu/cfr/text/45/164.312); the administrative and
physical ones are in [164.308](https://www.law.cornell.edu/cfr/text/45/164.308) and
[164.310](https://www.law.cornell.edu/cfr/text/45/164.310). "Required" and "Addressable" are
the labels the rule uses.

| Safeguard | What moodcheck provides | What the operator must add |
| --- | --- | --- |
| 164.312(a) Access control: unique user ID (Required) | Nothing per person. The history is one passphrase-protected file per operating-system account; there are no user accounts. | Individual operating-system accounts, one per person, with no sharing of accounts or passphrases. |
| 164.312(a) Emergency access procedure (Required) | Nothing. There is no passphrase recovery, by design. | A documented way to reach data in an emergency, for example an escrowed passphrase held under your policy. |
| 164.312(a) Automatic logoff (Addressable) | Nothing. | Screen lock and session timeouts on the workstation. |
| 164.312(a) Encryption and decryption (Addressable) | History file encrypted at rest with AES-256-GCM, key from Argon2id. Not covered: chat transcripts and the plaintext export are unencrypted; research models are not encrypted. | Full-disk encryption; key management; a policy on transcripts and exports; a decision on whether to keep any of this data at all. |
| 164.312(b) Audit controls | No audit log. | Operating-system or endpoint logging of who accessed which files and when. |
| 164.312(c) Integrity (mechanism to authenticate ePHI is Addressable) | Edits to the history file are detected (authenticated encryption), and writes are atomic. Rollback to an older copy, deletion, and substitution of another vault made with the same passphrase are not detected. | Backups, file integrity monitoring (it also covers rollback and deletion), and integrity controls for everything outside the history file. |
| 164.312(d) Person or entity authentication | A passphrase unlocks the file. That authenticates whoever types it, not a named person. | Strong operating-system sign-in, ideally with multi-factor authentication. |
| 164.312(e) Transmission security (integrity controls and encryption are Addressable) | Check-in history is never transmitted. Chat text goes to the configured Ollama server (`chat --engine ollama`), which is remote only with `--allow-remote-llm` (https). The other network use is a one-time download of an NLTK word list. | Encrypted channels for any transfer you add, for example when moving an export, and a decision on whether chat may use a remote server at all. |
| 164.308(a)(1) Risk analysis and risk management (Required) | None. | A documented risk analysis that covers this tool, where it runs, and what is stored. |
| 164.308(a)(5) Security awareness and training | `docs/privacy.md` says what is stored. | Workforce training, including passphrase handling. |
| 164.308(a)(7) Contingency plan: backup, disaster recovery, emergency mode (Required) | None. A lost passphrase or deleted file cannot be recovered. | Backup and restore procedures, and a plan for loss of the passphrase. |
| 164.310 Workstation use and security | None. | Physical protection and rules for the computers it runs on. |
| 164.310(d) Device and media controls: disposal and media re-use (Required) | `history delete` overwrites the file once and removes it. Every save writes a new file, so earlier versions' blocks can remain on disk until the file system reuses them; `delete` and a passphrase change cannot remove those, SSD or snapshot copies, or backups. | Media sanitization and disposal procedures; full-disk encryption. |

Not covered above and left to the operator: business associate agreements, breach
notification procedures, minimum-necessary rules, a privacy officer, and clinical
governance of how screening scores are used. moodcheck is a screening aid, not a
diagnostic tool.

## Rules that may change

In January 2025 HHS proposed an update to the Security Rule
([90 FR 898](https://www.govinfo.gov/content/pkg/FR-2025-01-06/html/2024-30983.htm)). It
would make encryption and multi-factor authentication mandatory instead of "addressable".
It is a proposal. It was not finalized as of the sources checked
([Clark Hill, 13 Jul 2026](https://clarkhill.com/news-events/news/hipaa-security-rule-update-delayed-until-2027/);
[Verticomply, Oct 2026](https://verticomply.com/blog/hipaa-security-rule-update-2026-status)),
and the current rule remains in force. The status in the primary source (the regulatory
agenda) was not confirmed. Check the current status before relying on this.

## If you distribute a modified version to consumers

The FTC's Health Breach Notification Rule may apply. It targets vendors of personal health
records and related entities; health apps that can draw information from multiple sources
are likely to count, and the 2024 amendments clarify that it covers health apps. An
unauthorized disclosure counts as a breach, not only a hack. HIPAA covered entities, and
business associates acting in that capacity, are excluded. Anyone offering a changed
moodcheck to consumers outside HIPAA should read the
[FTC guidance](https://www.ftc.gov/business-guidance/resources/complying-ftcs-health-breach-notification-rule-0).

## Using real patient text with `--data`

Research mode can train and evaluate on your own CSV. If that text came from patients,
treat it as protected health information, and do not put it through moodcheck unless it is
de-identified or your organization's policies allow the use. The Safe Harbor method of
[45 CFR 164.514(b)(2)(i)](https://www.law.cornell.edu/cfr/text/45/164.514) requires removing
18 kinds of identifiers: names; geographic units smaller than a state (a 3-digit ZIP code
may stay only under the rule's population conditions); all dates except the year, and ages
over 89; phone numbers; fax numbers; email addresses; Social Security numbers; medical
record numbers; health plan beneficiary numbers; account numbers; certificate and licence
numbers; vehicle identifiers, including licence plates; device identifiers; URLs; IP
addresses; biometric identifiers; full-face photographs; and any other unique identifying
number, characteristic or code. You must also have no actual knowledge that what remains
could identify someone. The other method is Expert Determination (45 CFR 164.514(b)(1)). A model trained on your CSV can contain
words from it, so handle the model file like the data.

Research mode is an educational exercise and is not a screening tool.

*This is not legal advice. Consult your privacy officer or counsel.*
