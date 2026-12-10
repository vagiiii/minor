# TRACE-DF — API Contract Draft

**Purpose:** shared frontend/backend hand-off for Vagisha (React) and Vaidika (Java/Spring Boot).

**Status:** DRAFT. The paths and DTOs below are proposals for team review, not claims that APIs already exist. Vaidika owns the Spring Boot implementation and OpenAPI source; Vagisha owns the typed frontend client.

## 1. Contract rules

1. Prefix application endpoints with `/api/v1`.
2. Use JSON for normal request/response bodies and multipart upload for evidence bytes.
3. Use stable IDs (UUID recommended), not array indexes or display names.
4. Return timestamps in ISO 8601 with timezone/offset information.
5. Return explicit enum states; do not make the frontend infer state from free-form messages.
6. Validate every request on the backend. Frontend validation is usability support, not a security boundary.
7. Enforce case/evidence permissions on every backend operation.
8. Do not return evidence file bytes in ordinary list/detail JSON.
9. Use pagination for potentially large collections.
10. Document endpoints and schemas in OpenAPI and keep this draft synchronised after team approval.

## 2. Suggested response envelope

Success:

~~~json
{
  "data": {},
  "meta": {
    "requestId": "server-generated-request-id"
  }
}
~~~

Paginated success:

~~~json
{
  "data": [],
  "meta": {
    "page": 0,
    "size": 20,
    "totalElements": 0,
    "totalPages": 0,
    "requestId": "server-generated-request-id"
  }
}
~~~

Error:

~~~json
{
  "error": {
    "code": "VALIDATION_ERROR",
    "message": "A user-readable summary.",
    "fieldErrors": {
      "title": "Title is required."
    },
    "requestId": "server-generated-request-id"
  }
}
~~~

The final envelope may follow Spring Boot conventions, but it must be consistent and documented.

## 3. Initial resource model proposals

### Case
- `id`
- `caseNumber`
- `title`
- `description`
- `category`
- `status`
- `priority`
- `createdBy`
- `assignedTo`
- `createdAt`
- `updatedAt`
- `closedAt` (nullable)

### Evidence
- `id`
- `caseId`
- `displayName`
- `originalFileName`
- `mediaType`
- `sizeBytes`
- `sourceDescription`
- `evidenceType`
- `registeredBy`
- `registeredAt`
- `storageReference` (opaque; never expose internal storage paths)
- `hashAlgorithm`
- `hashValue`
- `integrityStatus`
- `recordType` (original or derived)

### Custody event
- `id`
- `caseId`
- `evidenceId`
- `eventType`
- `actorId`
- `occurredAt`
- `details`
- `requestId`

Custody history should be append-only from the application perspective. Correcting an event should create a correction/superseding event instead of silently overwriting history.

### Processing job
- `id`
- `caseId`
- `evidenceId` (nullable for case-wide tasks)
- `jobType`
- `status`
- `createdAt`
- `startedAt`
- `completedAt`
- `progress` (nullable; returned only if the service can measure it)
- `resultReferences`
- `warnings`
- `errorCode`
- `errorMessage`

### Agent task
- `id`
- `caseId`
- `agentType`
- `status`
- `inputReferences`
- `outputReferences`
- `createdAt`
- `startedAt`
- `completedAt`
- `modelOrVersion` (where appropriate)
- `warnings`
- `errorCode`

Agent outputs must retain evidence/artifact references and remain suggestions pending investigator review.

### Finding
- `id`
- `caseId`
- `title`
- `statement`
- `status`
- `supportingEvidenceIds`
- `supportingArtifactIds`
- `createdBy`
- `reviewedBy`
- `createdAt`
- `updatedAt`

### Timeline event and graph item
Every event, node, and relationship should retain stable IDs, source artifact/evidence references, timestamps where applicable, and an explicit confidence/verification status if the system assigns one.

## 4. Proposed endpoint inventory

| Capability | Proposed endpoint | Owner |
|---|---|---|
| Current session | `GET /api/v1/auth/session` | Vaidika |
| Sign in / sign out | `POST /api/v1/auth/login`, `POST /api/v1/auth/logout` | Vaidika |
| List/create cases | `GET /api/v1/cases`, `POST /api/v1/cases` | Vaidika |
| Case detail/update | `GET /api/v1/cases/{caseId}`, `PATCH /api/v1/cases/{caseId}` | Vaidika |
| Case close | `POST /api/v1/cases/{caseId}/close` | Vaidika |
| List/register evidence | `GET /api/v1/cases/{caseId}/evidence`, `POST /api/v1/cases/{caseId}/evidence` | Vaidika |
| Evidence upload | `POST /api/v1/cases/{caseId}/evidence/upload` (multipart; confirm exact contract) | Vaidika |
| Evidence detail | `GET /api/v1/evidence/{evidenceId}` | Vaidika |
| Integrity re-check | `POST /api/v1/evidence/{evidenceId}/integrity-checks` | Vaidika |
| Custody history | `GET /api/v1/evidence/{evidenceId}/custody-events` | Vaidika |
| Processing jobs | `GET /api/v1/cases/{caseId}/jobs`, `GET /api/v1/jobs/{jobId}` | Vaidika |
| Artifact explorer | `GET /api/v1/evidence/{evidenceId}/artifacts` | Vaidika |
| Agent tasks | `GET /api/v1/cases/{caseId}/agent-tasks`, `POST /api/v1/cases/{caseId}/agent-tasks` | Vaidika |
| Agent task detail | `GET /api/v1/agent-tasks/{taskId}` | Vaidika |
| Graph | `GET /api/v1/cases/{caseId}/graph` | Vaidika |
| Timeline | `GET /api/v1/cases/{caseId}/timeline` | Vaidika |
| Findings | `GET /api/v1/cases/{caseId}/findings`, `POST /api/v1/cases/{caseId}/findings` | Vaidika |
| Review finding | `POST /api/v1/findings/{findingId}/reviews` | Vaidika |
| Reports | `GET /api/v1/cases/{caseId}/reports`, `POST /api/v1/cases/{caseId}/reports` | Vaidika |
| Audit history | `GET /api/v1/cases/{caseId}/audit-events` | Vaidika |

All paths are provisional. The team must approve the actual names, methods, schemas, permissions, and status values before using them in code.

## 5. Status vocabulary to agree

Suggested processing job states:
- `QUEUED`
- `RUNNING`
- `COMPLETED`
- `FAILED`
- `CANCELLED`

Suggested integrity states:
- `NOT_CHECKED`
- `VERIFIED`
- `MISMATCH`
- `ERROR`

Suggested review states:
- `DRAFT`
- `PENDING_REVIEW`
- `ACCEPTED`
- `REJECTED`
- `NEEDS_REVISION`

These are proposals. Vaidika should confirm the enum set and document valid transitions.

## 6. Long-running job updates

Start with polling if the first backend version does not need streaming:
- frontend submits a task/upload/processing request;
- backend returns a job/task ID;
- frontend polls the documented job detail endpoint;
- backend returns the current explicit state and any measurable progress;
- frontend stops polling at a terminal state.

Add Server-Sent Events or WebSockets only when there is a concrete need and the team has agreed reconnection, authorisation, and event ordering behaviour.

## 7. Integration responsibilities

**Vaidika**
- Implement endpoints, domain validation, permissions, persistence, and OpenAPI.
- Supply synthetic fixtures and examples for success, validation error, forbidden, missing resource, and server error.
- Document file limits, allowed types, status transitions, and retry/cancel semantics.

**Vagisha**
- Generate or maintain TypeScript DTOs from the approved OpenAPI contract where practical.
- Implement a typed API client and central error mapping.
- Keep mock/demo fixtures separate from live service responses.
- Present backend states without inventing progress or verification outcomes.

**Both**
- Review changes to the contract before dependent frontend/backend changes are merged.
- Test at least one positive and one failure path per endpoint family.
