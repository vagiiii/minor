# TRACE-DF — API Contract and Integration Map

**Frontend owner:** Vagisha Goyal — React/TypeScript  
**Backend owner:** Vaidika Rai — Python/Flask  
**Status:** Updated from the integrated development branch `work/trace-df-auth-and-ux`. This remains an integration contract, not a generated OpenAPI specification.

## 1. Runtime facts

- Flask application factory at the repository root; API prefix `/api`.
- SQLite persistence; authenticated routes use `Authorization: Bearer TOKEN`.
- Roles: `admin`, `investigator`, `reviewer`.
- Password login: `POST /api/auth/login`; identity: `GET /api/me`; logout/revoke current token: `POST /api/auth/logout`.
- Passwords are Argon2id-hashed; bearer tokens are stored as SHA-256 hashes and expire.
- Admins provision users through the Flask CLI and manage case membership.
- Non-admin access to case-scoped resources is membership checked. A missing or inaccessible resource is returned as not found to avoid disclosing case existence.
- Case IDs and evidence IDs are server generated. Server-side timestamps, hashes, processing results and custody events are authoritative.

## 2. Implemented route inventory

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/health` | Public health check |
| POST | `/api/auth/login` | Password login; issues expiring bearer token |
| POST | `/api/auth/logout` | Revoke current bearer token |
| GET | `/api/me` | Return authenticated username and role |
| POST / GET | `/api/cases` | Create and list permitted cases |
| GET / PATCH | `/api/cases/{case_id}` | Read or update case title/description |
| PATCH | `/api/cases/{case_id}/status` | Enforce case lifecycle transitions |
| GET | `/api/cases/{case_id}/manifest` | Evidence manifest and digest |
| GET | `/api/cases/{case_id}/activity` | Case activity/custody records |
| GET / POST | `/api/cases/{case_id}/members` | List or admin-assign case members |
| DELETE | `/api/cases/{case_id}/members/{username}` | Admin removes membership |
| POST | `/api/evidence/upload` | Multipart evidence upload; server calculates SHA-256 |
| GET | `/api/evidence` | List permitted evidence; optional case filter |
| GET | `/api/evidence/{evidence_id}` | Read evidence metadata |
| POST | `/api/evidence/{evidence_id}/verify` | Re-hash stored original and record result |
| GET | `/api/evidence/{evidence_id}/custody` | Evidence custody history |
| POST / GET | `/api/processing` | Start supported processing / list runs |
| GET | `/api/processing/{run_id}` | Read processing run |
| GET | `/api/artifacts?run_id=...` | Read artifacts for a processing run |
| GET | `/api/artifacts?evidence_id=...` | Read latest completed artifacts for evidence |
| GET | `/api/timeline?case_id=...` | Timeline from completed processing artifacts |
| GET | `/api/correlation?case_id=...` | Exact cross-evidence indicator matches |
| GET | `/api/graph?case_id=...` | Evidence/indicator relationship projection |
| GET | `/api/custody/verify` | Verify hash-linked custody sequence |
| GET | `/api/agents/catalogue` | List deterministic read-only analyst-assist tasks |
| POST | `/api/agents/run` | Run and persist a case-scoped analyst-assist task |
| GET | `/api/agents/tasks?case_id=...` | List task history |
| GET | `/api/agents/tasks/{task_id}` | Read task result |
| GET / POST | `/api/historical-cases` | Search/list or create curated historical references |
| GET | `/api/cases/{case_id}/historical-candidates` | Lexical historical-context candidates; never auto-links |
| GET / POST | `/api/cases/{case_id}/historical-links` | List or investigator-link historical context |
| POST | `/api/cases/{case_id}/historical-links/{historical_id}/review` | Review a historical-context link |
| GET | `/api/cases/{case_id}/historical-graph` | Separate contextual graph projection |
| GET / POST | `/api/cases/{case_id}/findings` | List/create source-linked finding drafts |
| POST | `/api/findings/{finding_id}/submit` | Submit a finding for review |
| POST | `/api/findings/{finding_id}/review` | Reviewer/admin decision |
| GET / POST | `/api/cases/{case_id}/reports` | List or generate persisted report snapshots |
| GET | `/api/reports/{report_id}` | Read persisted report |
| GET | `/api/reports/{report_id}/export.md` | Markdown export |
| GET | `/api/reports/{report_id}/export.json` | JSON export |
| GET | `/api/reports/{report_id}/export.pdf` | PDF export |
| GET | `/api/reports/{report_id}/export.docx` | DOCX export |

## 3. Lifecycle and evidence rules

Case statuses are `open`, `in_progress`, `under_review`, `closed`, and `archived`. Allowed transitions are enforced by the backend: open → in_progress; in_progress → under_review; under_review → in_progress or closed; closed → archived. Closed/archived cases are read-only for metadata updates.

Evidence upload is multipart form data with `case_id` and `file`. The backend calculates the acquisition SHA-256 and stores the original in quarantine. A later verification re-hashes the stored original. The browser must never label a file verified based on a client-side digest.

Processing re-verifies evidence integrity before reading it. It is synchronous in the current build. Supported adapters are bounded: UTF-8 text indicator/timestamp extraction (IPv4, validated IPv6, URL, email, MD5, SHA-1 and SHA-256); classic PCAP Ethernet IPv4/IPv6 base headers with VLAN tags, TCP/UDP metadata and bounded DNS question extraction; ZIP central-directory metadata without member extraction; and SQLite schema metadata through an immutable read-only connection without reading table rows. PCAPNG, EWF/disk images, memory images, IPv6 extension/fragment handling, packet reassembly, TCP stream reconstruction, payload decoding and archive recursion are not claimed as implemented. Unsupported content must remain explicitly unsupported.

## 4. Analyst-assist and historical context boundaries

The five persisted analyst-assist workflows are deterministic and read-only: evidence inventory, artifact review, timeline review, correlation review and historical review. They are not LLM agents. They do not alter evidence, create findings or approve decisions. Outputs are leads with limitations and require human review.

Historical retrieval uses lexical overlap, not semantic RAG/GraphRAG. Candidate retrieval never creates a link automatically. Historical-context graph edges are explicitly labelled as contextual references and are not active-case evidence.

## 5. Findings and reports

Finding creation requires at least one evidence source and a rationale; optional artifact references must belong to the same evidence and case. A finding moves from draft to submitted and can receive a reviewer/admin decision of accepted, rejected or needs_revision. Review actor and note are persisted.

Report generation snapshots persisted case metadata, the evidence register and accepted findings. Exports are Markdown, JSON, PDF and DOCX. Every export is an unsigned draft and explicitly disclaims certification/admissibility. These are not digitally signed expert reports.

## 6. Frontend integration rules

- Use server IDs, statuses, timestamps, hashes and response DTOs as source of truth.
- Keep demo mode visibly separate; never blend synthetic demo fixtures with API records.
- Surface loading, empty, error, forbidden and unsupported-content states.
- Preserve evidence/artifact provenance and parser limitations in every relevant view.
- Keep bearer tokens in session memory; do not hardcode tokens or commit secrets.
- Remote API connections require HTTPS; HTTP is allowed only for localhost development.

## 7. Remaining backend engineering work

The current branch is a development build, not a production forensic deployment. Remaining work includes transaction/concurrency guarantees across workers, robust upload rollback and cleanup, database migrations, secure deployment and secrets management, encryption and backup/restore, parser isolation and resource controls, background processing jobs, richer structured forensic adapters, an actual OpenAPI specification, comprehensive permission/error-path coverage, operational monitoring and a formal security review.

Use synthetic training evidence only until that review is completed.


## 8. Current implementation reconciliation — 22 December 2026

This section supplements the endpoint inventory and corrects the earlier processing statement in §3: processing is **not only synchronous**. The compatibility `POST /api/processing` endpoint runs synchronously; the connected application uses the durable queue flow `POST /api/processing/enqueue` (202), `GET /api/processing/jobs/{job_id}`, the separate worker, and persisted processing-run/artifact read endpoints. Worker recovery requeues interrupted jobs. Do not infer that the synchronous compatibility endpoint is the recommended path for large evidence.

The connected workflow also includes case-member assignment/removal, server-side case pagination/search/status/sort, finding draft/revision/submission/reviewer decision, report snapshot creation/read and Markdown/JSON/PDF/DOCX export. The actual endpoint handlers and response DTOs remain the implementation source of truth; this document is an API contract draft, not a generated OpenAPI specification.

The latest integrated branch acceptance on 22 December 2026 was CI run 50487945019 for commit `77b1f3af1bbafd04313eec6c0334ce9ea2ee9d08`: 113 backend tests passed; frontend typecheck and production build passed; 23 Playwright scenarios passed, including live Flask investigator/reviewer acceptance; documentation validation passed.

**Remaining release gates:** user-facing large-result pagination for findings/reports/graph/timeline; independent review of route/DTO parity and permission/error paths; manual screen-reader/zoom/reflow/contrast review; independent security and deployment rehearsal. This draft is not a substitute for a generated and validated OpenAPI document. Use synthetic training evidence only until operational and security sign-offs are complete.
