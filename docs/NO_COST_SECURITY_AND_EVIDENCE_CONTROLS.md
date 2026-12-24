# TRACE-DF no-cost evidence protection and security assessment

**Deployment profile:** academic demonstration / single-host controlled environment.
**Cost:** no paid cloud, SaaS, KMS, HSM, object storage or external certificate is required.
**Assurance boundary:** this is a documented self-assessment, not independent certification or a claim of absolute immutability.

## Local evidence protection

TRACE-DF stores acquired originals in its local quarantine/evidence directory. Acquisition records SHA-256, SHA-1 and MD5 fingerprints while streaming the upload; SHA-256 is the primary integrity identifier. When configured, evidence bytes are encrypted with AES-256-GCM before being committed. The application marks completed evidence files read-only and records acquisition/quarantine custody events.

The integrity-check operation re-reads the stored bytes, recomputes fingerprints and records whether the object is verified, missing or tampered. A successful check means the bytes matched the acquisition fingerprints at that time; it does not prove who originally created the file or that the source content is authentic.

## Local tamper-evidence and limitations

The custody log is hash-linked. The chain verifier detects altered event contents and broken links within the retained database. For a stronger no-cost operational boundary:

1. Keep the evidence directory and database on a host account that is not used for daily application administration.
2. Restrict write access to the application service account; grant investigators read access only through the application.
3. Keep encrypted backup bundles on a second physically separate device or removable drive.
4. After each case milestone, export and retain a verified backup and its SHA-256 digest separately.
5. Record who made each copy, when it was made, the destination media identifier and the verification result in the case custody log.
6. Periodically restore a backup to a new staging directory and compare the database and evidence fingerprints before any cutover.

Read-only filesystem permissions are not WORM storage. A host administrator or someone controlling the underlying disk can change files, permissions, the database and local hash-chain history. A digest stored only beside the file it protects is not an independent anchor. This profile is therefore tamper-evident against accidental changes and ordinary application-level modification, not resistant to a privileged host administrator.

## Encryption-key handling

- Generate a high-entropy key locally using a cryptographically secure random generator.
- Keep the active key outside source control and outside the evidence directory.
- Restrict its filesystem permissions to the service account.
- Keep a separately protected recovery copy; losing the key makes encrypted evidence and backups unrecoverable.
- Rotate by decrypting and re-encrypting each object, verify the unchanged acquisition fingerprints, then securely retire the old key only after a verified recovery backup exists.
- Never paste keys into issues, chat, logs, screenshots or the repository.

## Backup and restore acceptance

Use the application CLI commands documented in the backup/recovery runbook:

1. Create an encrypted backup containing the database and evidence.
2. Verify it using the active recovery key.
3. Restore into an empty staging directory, never over the live database or evidence tree.
4. Open the staged database read-only and confirm expected case/evidence counts.
5. Recompute evidence hashes and compare them with acquisition records.
6. Record the operator, time, backup digest and restore outcome.
7. Only perform a live cutover during a planned maintenance window with services stopped and a second rollback copy available.

## Parser worker security

The worker is intended to run without network access, with a read-only root filesystem, read-only evidence mount, dropped Linux capabilities, no-new-privileges, resource limits, parser deadlines, disposable parser processes and a dedicated seccomp profile. The effective seccomp profile and Compose configuration must be checked on the actual Docker/Podman host. A passing unit test does not establish that the host runtime loaded the profile.

## Self-assessment procedure

Run the repository's automated test suite and record the exact commit SHA and CI run URL. Review:

- authentication, token expiry/revocation and role/case authorization;
- upload path handling, size limits, interrupted uploads and hash consistency;
- missing, modified, replaced and undecryptable evidence;
- custody-chain mutation, deletion and reordering;
- wrong report-signing key, changed report content and unavailable verification key;
- parser timeout, malformed files, resource exhaustion and worker network denial;
- backup wrong-key rejection, archive path traversal rejection, checksum mismatch and staged restore;
- analyst observations and generated report claims for source citations and human-review status.

Record every failed test, unresolved issue and environment-specific assumption. Do not describe this self-assessment as an independent security audit.

## Residual risks

| Risk | Current no-cost mitigation | Residual limitation |
|---|---|---|
| Privileged host administrator changes evidence and database | Separate OS account, read-only evidence objects, offline verified backups | No independent WORM enforcement or remote anchor |
| Key loss or compromise | Restricted key file, protected recovery copy, rotation procedure | No institutional KMS/HSM |
| Physical device loss | Encrypted backups on separate removable media | Depends on physical custody |
| Docker host ignores or rejects seccomp profile | Runtime inspection and smoke test | Host-specific validation required |
| Undiscovered application vulnerability | Automated tests and documented threat review | No independent penetration test |
| AI-generated unsupported interpretation | Source-linked observations, uncertainty and human review | Human investigator remains responsible |

## Academic demonstration statement

TRACE-DF demonstrates local evidence acquisition, fingerprinting, metadata extraction, bounded forensic processing, provenance-linked observations, integrity verification, custody logging, report generation and encrypted backup/restore. The demonstration uses a controlled local deployment and synthetic or explicitly authorized evidence. It does not claim external WORM storage, independent certification, legal admissibility or production readiness.
