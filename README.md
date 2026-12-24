# TRACE-DF
### Evidence-Centric Digital Forensics & Investigation Intelligence Platform

**Beyond Evidence. Towards Intelligence.**

TRACE-DF is an academic cybersecurity project exploring an evidence-centred, case-based digital-forensics workflow. The project aims to help investigators organise cases, preserve digital evidence, examine supported artifacts, correlate indicators, reconstruct timelines and document investigative activity.

> **Project status:** Integrated development branch `work/trace-df-auth-and-ux`. Backend and frontend changes are connected and the repository CI pipeline validates backend tests, frontend type-check/build, browser tests and documentation. This is an academic development build, not a production forensic system. `main` remains separate until the team reviews and merges the branch.
>
> **Academic session:** 2026–2027  
> **Domain:** Cybersecurity · Digital Forensics · Investigation Intelligence

---

## 1. Project objective

Digital investigations can involve evidence from many devices, formats and sources. Investigators need to preserve source material, understand where extracted artifacts came from, examine relationships, review possible correlations and maintain a defensible record of actions.

TRACE-DF is intended to support this workflow:

1. Create and manage an investigation case.
2. Register evidence and preserve the original source material.
3. Calculate and record a trusted integrity digest.
4. Process supported formats and retain processing provenance.
5. Review extracted artifacts and time-based events.
6. Explore cross-evidence indicators and relationships.
7. Record investigator decisions and findings.
8. Prepare structured reports and maintain case history.

The connected development branch implements the core case/evidence/processing/review workflow, curated historical-reference records with lexical candidate retrieval, and deterministic read-only analyst-assist tasks. Specialist forensic adapters, LLM orchestration, verified historical-source ingestion and production deployment remain bounded future work.

## 2. Current repository state

The current `main` branch contains an initial Flask backend at the repository root:

| Area | Current state | Boundary |
|---|---|---|
| Python API | Flask application factory and JSON API blueprints | Initial implementation; not production deployed |
| Database | SQLite schema | No migration framework or production database deployment |
| Authentication | Argon2id password verification, expiring bearer tokens, identity endpoint, CLI provisioning and token revocation | No refresh-token flow, MFA or external identity provider |
| Case management | Create, list, read, metadata updates, status transitions, membership assignment/removal, manifest and activity routes | No pagination or enterprise identity integration |
| Evidence intake | Multipart upload to a quarantine directory | Development implementation; security hardening still required |
| Integrity | SHA-256 acquisition digest and re-verification | Detects changes to stored originals; does not establish authenticity/admissibility |
| Chain of custody | Hash-linked event records and verification | Application log, not blockchain or digitally signed evidence |
| Processing | Bounded UTF-8 and JSON/XML/CSV field extraction; image dimensions/EXIF/GPS; PDF document properties; DOCX core properties; audio technical metadata/tags; MP4/MOV/video and audio stream metadata through FFprobe or MediaInfo; classic PCAP/PCAPNG headers and bounded DNS questions; MBR/GPT partition metadata; bounded filesystem geometry; ZIP central-directory and SQLite schema metadata | No filesystem recovery, packet reassembly, payload decoding, archive extraction, SQLite row queries, full memory image parsing or EWF adapter |
| Timeline | Events derived from supported completed processing artifacts | Limited to what the current parser extracts |
| Correlation | Exact indicator type/value matches across evidence items | A match is a lead for review, not proof of a relationship |
| Graph | Evidence and shared-indicator nodes/edges | No graph database or semantic entity-resolution engine |
| Analyst-assist workflows | Five persisted, audited, deterministic read-only workflows (inventory, artifact, timeline, correlation, historical review), plus an optional explicitly configured LLM synthesis adapter with strict citation filtering | LLM synthesis is opt-in, sends bounded structured summaries only, discards unreferenced claims and cannot approve findings or modify evidence |
| Findings and reports | Source-linked finding drafts, submit/review decisions, reviewer attribution, persisted report snapshots and Markdown/JSON/PDF/DOCX exports | Unsigned draft only; no external digital signature or certification |
| Frontend | React/TypeScript connected workspace with password sign-in, cases, evidence upload/verification, processing, timeline, graph, findings and report workflows | Demo mode remains explicitly separate; not yet merged into `main` |

## 3. Current development-branch additions

The development branch contains additional functionality beyond the initial `main` snapshot:

- **Automatic acquisition queue:** uploads create a durable SQLite processing job in the same database transaction as the acquisition and custody records. Local single-process Flask development starts an embedded queue consumer; hardened Compose deployment disables that embedded consumer and uses a separate restricted worker.
- **Processing boundaries:** parser work runs in a disposable child process with a parent-enforced timeout. The dedicated Linux worker applies CPU, address-space, file-size and open-file limits. The local Windows development path cannot apply POSIX resource limits and must not be represented as equivalent to the hardened Linux deployment.
- **Explainable triage:** a deterministic, rule-based priority assessment is stored with source-artifact references and human-review limitations. It is not an LLM output, probability, attribution or finding.
- **Cross-case correlation:** investigators can select cases they are authorized to access. Results identify the source evidence and occurrences; exact matches remain investigative leads, not proof of a relationship.
- **Historical reference catalogue:** the database seeds a small idempotent, source-cited starter set (an Indian Supreme Court digital/electronic-evidence reference and the U.S. *Riley v. California* mobile-search decision). Structured profiles record jurisdiction, procedural status, people/roles, agencies, evidence categories, chronology, proceedings, outcomes, lessons and unresolved questions. Historical context remains separate from live evidence.
- **Historical links and comparisons:** candidate retrieval is lexical overlap, not semantic embeddings or GraphRAG. Links require an investigator rationale and reviewer decision, and access is checked against case membership.
- **Case Stories:** the API compiles case background, acquisition and completed parser artifacts with source references and limitations. The browser can narrate returned chapter text using its local speech synthesis. This does not create downloadable audio and does not claim LLM-generated facts.
- **Comparison-copy integrity:** a re-uploaded comparison file is hashed and compared with acquisition fingerprints; the copy itself is not retained.

These additions are in active development and must pass the latest CI run before acceptance. They do not establish production readiness.

## 4. Technology stack

| Layer | Technology currently present |
|---|---|
| Frontend prototype | React 19, TypeScript, Vite |
| Frontend motion | Motion for React |
| Frontend icons | Lucide React |
| Backend | Python, Flask and Click |
| Database | SQLite |
| Integrity digest | Python `hashlib`, SHA-256 |
| Backend API | Flask JSON endpoints and multipart evidence upload |

The backend implementation is **Python/Flask, not Java/Spring Boot**. The frontend uses React and TypeScript. These are independent code areas until API authentication, DTOs and integration are agreed and tested.

Volatility 3, The Sleuth Kit, a graph database, and Docker are candidates for future evaluation and are not integrated. An optional OpenAI-compatible chat-completions adapter supports hosted HTTPS providers and local loopback Ollama (`http://127.0.0.1:11434/v1`). It sends bounded extracted metadata/artifact summaries rather than original evidence bytes, validates exact source references, and stores output as an unapproved human-review task. No provider key is committed.

## 4. Current Python API

The Flask application factory is `create_app` in the repository-root Python package. The current API prefix is `/api`.

| Method | Endpoint | Current purpose |
|---|---|---|
| GET | `/api/health` | Public health check |
| POST | `/api/cases` | Create a case |
| GET | `/api/cases` | List cases |
| GET | `/api/cases/{case_id}` | Retrieve a case |
| PATCH | `/api/cases/{case_id}/status` | Apply an allowed case status transition |
| GET | `/api/cases/{case_id}/manifest` | Evidence manifest and digest |
| GET | `/api/cases/{case_id}/activity` | Case activity/custody records |
| POST | `/api/evidence/upload` | Multipart evidence upload using `case_id` and `file` |
| GET | `/api/evidence` | List evidence, optionally filtered by `case_id` |
| GET | `/api/evidence/{evidence_id}` | Retrieve evidence metadata |
| POST | `/api/evidence/{evidence_id}/verify` | Re-hash the stored original and record the result |
| GET | `/api/evidence/{evidence_id}/custody` | Evidence custody history |
| POST | `/api/processing` | Run a supported processing profile |
| GET | `/api/processing` | List processing runs |
| GET | `/api/processing/{run_id}` | Retrieve a processing run |
| GET | `/api/artifacts` | List artifacts for an evidence item or processing run |
| GET | `/api/timeline?case_id=...` | Build a timeline from extracted events |
| GET | `/api/correlation?case_id=...` | Return exact cross-evidence indicator matches |
| GET | `/api/graph?case_id=...` | Return evidence/indicator nodes and edges |
| GET | `/api/custody/verify` | Verify the hash-linked custody sequence |
| GET | `/api/agents/catalogue` | List deterministic read-only analyst-assist workflows |
| POST | `/api/agents/run` | Execute and persist a case-scoped analyst-assist task |
| POST | `/api/agents/run-llm` | Optional HTTPS provider-assisted synthesis over bounded structured summaries; exact source refs required |
| GET | `/api/agents/tasks?case_id=...` | List case-scoped analyst-assist task history |
| GET | `/api/cases/{case_id}/historical-candidates` | Rank curated historical references using lexical overlap |
| GET | `/api/cases/{case_id}/historical-graph` | Project investigator-linked historical context separately from active evidence |
| GET | `/api/cases/{case_id}/reports` | List persisted case report snapshots |
| GET | `/api/reports/{report_id}/export.md` | Export a persisted report snapshot as Markdown |

All routes except `GET /api/health` and `POST /api/auth/login` require a bearer token. User roles are `admin`, `investigator` and `reviewer`. Password login issues an expiring bearer token; `/api/me` returns the server-verified identity and role. Admins can provision users through the Flask CLI, set passwords and revoke tokens. Tokens are held in frontend memory and are cleared on sign-out/reload.

### Case lifecycle

The backend case statuses are:

- `open`
- `in_progress`
- `under_review`
- `closed`
- `archived`

The API enforces a transition table. The frontend prototype currently has its own local demonstration labels; a deliberate mapping is required before integration.

## 5. Current forensic processing boundaries

The current deterministic processor identifies supported file signatures and extracts pattern-based indicators/timestamps from UTF-8 text, plus bounded metadata from common image, PDF, DOCX, audio and video containers. Video extraction uses FFprobe when installed or MediaInfo when its native library is available.

It can identify formats including common images/documents, ZIP containers, PE/ELF executables, SQLite, gzip, PCAP/PCAPNG and EWF. Bounded adapters now inspect ZIP central-directory metadata without extracting members, SQLite schema metadata using an immutable read-only connection, MBR/GPT partition-table metadata (GPT header and entry CRCs verified), limited NTFS/FAT12/16/32/exFAT/ext2/3/4 boot/superblock geometry, and classic-PCAP/PCAPNG Ethernet IPv4/IPv6 base headers, VLAN tags, TCP/UDP metadata and DNS questions. Text extraction includes validated IPv6 and MD5/SHA-1/SHA-256 indicators. Identification does not mean the file is fully parsed.

PCAPNG support is limited to bounded Ethernet Enhanced Packet Blocks and supported interface metadata. Filesystem support is limited to boot/superblock geometry; directory traversal, file recovery, journals and unallocated-space analysis are not implemented. Full EWF parsing, full memory analysis with Volatility 3, packet reassembly, TCP stream reconstruction, payload decoding, and autonomous LLM tool orchestration remain unimplemented.

Exact indicator matches and extracted timestamps should be treated as investigative leads. They must retain source references and be reviewed by an investigator.

## 6. Evidence integrity and responsible handling

The current backend calculates SHA-256 during evidence acquisition, stores uploaded files in a quarantine directory, and can re-hash the stored original during a later integrity check.

The custody implementation links each event to the previous event hash. This is a hash-linked application log. It is **not blockchain**, a digital-signature system or an externally anchored ledger.

Before real evidence is ever handled, the system requires reviewed access control, private storage, secure configuration, upload failure cleanup, transaction/concurrency design, encryption and backup policy, retention/deletion policy, monitoring and deployment hardening.

**Use synthetic training files only. Do not upload real, confidential or personal forensic evidence to the current development build.**

## 7. Frontend prototype

The React frontend is currently developed on [`feature/trace-df-frontend-foundation`](https://github.com/vagiiii/minor/tree/feature/trace-df-frontend-foundation) and proposed for integration through [PR #1](https://github.com/vagiiii/minor/pull/1).

The prototype includes:
- Investigator Dashboard and multi-case register.
- Case-specific workspace routes and ten module sections.
- Local create/edit/status interactions for demonstration records.
- Sample graph exploration with node search, type filtering, zoom and an inspector.
- Metadata-only local evidence drafts.
- Motion-based page transitions and responsive layouts.

The connected frontend uses the Flask API for authenticated cases, evidence, integrity checks, processing, timeline, graph, findings and reports. Demo mode remains a separate synthetic experience and does not call the API. Connected evidence uploads are processed and hashed by the server; local demo drafts are metadata-only and never represented as uploaded evidence.

## 8. Team ownership

| Team member | Responsibility |
|---|---|
| Vagisha Goyal — 0827CY241071 | React/TypeScript frontend, UI/UX, animation, accessibility and frontend integration |
| Vaidika Rai — 0827CY241072 | Python/Flask backend, data model, API, evidence handling, processing and backend tests |
| Shared | Requirements, API contract, security review, integration testing and final acceptance |

**Project guide:** Prof. Sweta Gupta  
**Institution:** Acropolis Institute of Technology and Research  
**Department:** CSIT · Cybersecurity  
**Academic session:** 2026–2027

## 9. Research foundations

The design is informed by established digital-forensics guidance and standards, including:

- NIST SP 800-86, *Guide to Integrating Forensic Techniques into Incident Response*.
- RFC 3227, *Guidelines for Evidence Collection and Archiving*.
- CASE — Cyber-investigation Analysis Standard Expression.
- UCO — Unified Cyber Ontology.
- Relevant forensic tool documentation, including The Sleuth Kit and Volatility 3.

These are research and design references. Listing a standard or tool does not imply that a corresponding integration exists in the current code.

---

*TRACE-DF is an academic project under development. The integration branch contains a connected React/TypeScript frontend and Python/Flask backend with evidence, processing, analysis, findings and reporting workflows. It is not a production-ready forensic platform; use synthetic training evidence only.*


## 10. Validation and development boundary

The working branch has GitHub Actions checks for the Python backend pytest suite, React TypeScript type-check and production bundle, Playwright browser end-to-end tests, and required documentation/conflict-marker checks. Check the latest run on the working branch before relying on a change. A passing CI suite validates covered synthetic scenarios; it is not a security certification or proof of forensic admissibility.

### Explicitly out of scope for this development build

- Filesystem traversal and recovery, memory analysis with Volatility 3, specialist EWF adapters, packet reassembly, TCP stream reconstruction and payload decoding.
- Autonomous AI agents. The optional LLM adapter is a constrained synthesis aid, not an autonomous investigator; its suggestions require human review and exact source references.
- Broad India/world historical case coverage. Historical records require verified sources and curator review; lexical candidate retrieval is not semantic RAG.
- Production evidence handling, multi-worker custody transaction guarantees, immutable storage, external timestamp/signature anchoring, encryption/key management, monitoring, disaster recovery and deployment security.
- Signed expert reports or digitally certified exports.

Use synthetic training evidence only until a formal security and operational review is completed.
