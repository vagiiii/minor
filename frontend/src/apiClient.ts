import type { CaseRecord, CaseStatus, EvidenceRecord } from "./models";

export interface TraceDfApiOptions {
  baseUrl: string;
  token: string;
  timeoutMs?: number;
}

export interface ApiCaseDto {
  case_id: string;
  title: string;
  description?: string;
  created_by?: string;
  created_at?: string;
  updated_at?: string;
  status: string;
  evidence_count?: number;
}

export interface ApiEvidenceDto {
  evidence_id: string;
  case_id: string;
  original_name: string;
  size: number;
  sha256?: string | null;
  sha1?: string | null;
  md5?: string | null;
  mime?: string;
  classification?: string;
  status?: string;
  added_by?: string;
  added_at?: string;
  metadata?: Record<string, unknown>;
  processing_job?: { job_id: string; status: "queued"; profile: "full" };
}

export interface ApiVerificationDto {
  evidence_id: string;
  expected_sha256: string | null;
  actual_sha256: string | null;
  match: boolean;
  status: "verified" | "tampered" | "missing";
  checked_at: string;
}

export interface ApiManifestDto {
  case_id: string;
  generated_at: string;
  evidence: Array<{
    evidence_id: string;
    original_name: string;
    size: number;
    sha256: string;
    added_at: string;
  }>;
  manifest_sha256: string;
}

export interface ApiProcessingRunDto {
  run_id: string;
  evidence_id: string;
  profile: "identify" | "indicators" | "full";
  tool_version: string;
  config_hash: string;
  status: "running" | "completed" | "unsupported_content" | "failed";
  started_at: string;
  finished_at: string | null;
  started_by: string;
  config: Record<string, unknown>;
  limitations: string[];
  artifact_count?: number;
  artifact_counts?: Record<string, number>;
  error?: string | null;
}

export interface ApiProcessingJobDto {
  job_id: string;
  evidence_id: string;
  profile: "identify" | "indicators" | "full";
  status: "queued" | "running" | "completed" | "failed";
  created_at: string;
  started_at: string | null;
  finished_at: string | null;
  attempts: number;
  run_id: string | null;
  error: string | null;
}

export interface ApiArtifactDto {
  id: number;
  run_id: string;
  evidence_id: string;
  type: string;
  value: string;
  line_no: number | null;
  ts: string | null;
  data: Record<string, unknown>;
}

export class TraceDfApiError extends Error {
  readonly status: number;
  readonly details: unknown;

  constructor(message: string, status: number, details?: unknown) {
    super(message);
    this.name = "TraceDfApiError";
    this.status = status;
    this.details = details;
  }
}

function normaliseBaseUrl(value: string): string {
  const candidate = value.trim().replace(/\/+$/, "");
  if (!candidate) throw new Error("Enter the Flask API base URL.");
  const parsed = new URL(candidate);
  if (parsed.protocol !== "https:" && parsed.hostname !== "localhost" && parsed.hostname !== "127.0.0.1") {
    throw new Error("Use HTTPS for remote API connections. HTTP is allowed only for localhost development.");
  }
  return candidate;
}

function mapStatus(value: string): CaseStatus {
  switch (value) {
    case "in_progress": return "Processing";
    case "under_review": return "Review";
    case "closed":
    case "archived": return "Closed";
    case "open":
    default: return "Active";
  }
}

function mapCase(dto: ApiCaseDto): CaseRecord {
  return {
    id: dto.case_id,
    name: dto.title,
    category: dto.description?.trim() || "Digital investigation",
    owner: dto.created_by || "Identity not returned by API",
    evidence: Number.isSafeInteger(dto.evidence_count) ? Math.max(0, dto.evidence_count ?? 0) : 0,
    status: mapStatus(dto.status),
    updatedAt: dto.updated_at || dto.created_at || "Date unavailable",
    source: "api",
  };
}

function mapEvidence(dto: ApiEvidenceDto): EvidenceRecord {
  const metadata = dto.metadata ?? {};
  const mime = typeof dto.mime === "string" ? dto.mime : "";
  const typeLabel = typeof metadata.type_label === "string" ? metadata.type_label : mime || "File";
  const sizeValue = typeof dto.size === "number" && Number.isFinite(dto.size) ? dto.size : 0;
  return {
    id: dto.evidence_id,
    caseId: dto.case_id,
    name: dto.original_name,
    type: typeLabel,
    size: formatBytes(sizeValue),
    status: dto.status || "Acquired",
    source: "Flask evidence API",
    collectedBy: dto.added_by || "Identity not returned by API",
    acquiredAt: dto.added_at || "Date unavailable",
    notes: typeof dto.classification === "string" ? dto.classification : "",
    fileName: dto.original_name,
    sha256: typeof dto.sha256 === "string" ? dto.sha256 : null,
    sha1: typeof dto.sha1 === "string" ? dto.sha1 : null,
    md5: typeof dto.md5 === "string" ? dto.md5 : null,
    origin: "api",
  };
}

function formatBytes(value: number): string {
  if (value < 1024) return value + " B";
  if (value < 1024 * 1024) return (value / 1024).toFixed(1) + " KB";
  if (value < 1024 * 1024 * 1024) return (value / (1024 * 1024)).toFixed(1) + " MB";
  return (value / (1024 * 1024 * 1024)).toFixed(2) + " GB";
}

export class TraceDfApi {
  readonly baseUrl: string;
  private readonly token: string;
  private readonly timeoutMs: number;

  constructor(options: TraceDfApiOptions) {
    this.baseUrl = normaliseBaseUrl(options.baseUrl);
    if (!options.token.trim()) throw new Error("Enter the API bearer token.");
    this.token = options.token.trim();
    this.timeoutMs = options.timeoutMs ?? 15000;
  }

  private async request<T>(path: string, init: RequestInit = {}): Promise<T> {
    const controller = new AbortController();
    const timeout = window.setTimeout(() => controller.abort(), this.timeoutMs);
    try {
      const response = await fetch(this.baseUrl + path, {
        ...init,
        signal: controller.signal,
        headers: {
          Authorization: "Bearer " + this.token,
          ...(init.body instanceof FormData ? {} : { "Content-Type": "application/json" }),
          ...init.headers,
        },
      });
      const raw = await response.text();
      let payload: unknown = null;
      if (raw) {
        try { payload = JSON.parse(raw) as unknown; }
        catch { payload = raw; }
      }
      if (!response.ok) {
        const message = payload && typeof payload === "object" && "error" in payload
          ? String((payload as { error: unknown }).error)
          : "The API request failed (" + response.status + ").";
        throw new TraceDfApiError(message, response.status, payload);
      }
      return payload as T;
    } catch (error) {
      if (error instanceof TraceDfApiError) throw error;
      if (error instanceof DOMException && error.name === "AbortError") {
        throw new Error("The API request timed out. Check that the Flask server is running.");
      }
      if (error instanceof TypeError) {
        throw new Error("Could not reach the Flask API. Check its URL, CORS settings and server status.");
      }
      throw error;
    } finally {
      window.clearTimeout(timeout);
    }
  }

  async health(): Promise<{ status: string }> {
    return this.request("/api/health");
  }

  async currentIdentity(): Promise<{ username: string; role: "admin" | "investigator" | "reviewer" }> {
    return this.request("/api/me");
  }

  async listCases(): Promise<CaseRecord[]> {
    const payload = await this.request<unknown>("/api/cases");
    if (!Array.isArray(payload)) throw new Error("The API returned an unexpected case-list response.");
    return payload.map((item) => mapCase(item as ApiCaseDto));
  }

  async listCasesPage(input: { page: number; perPage: number; query: string; status: string; sort: "updated" | "name" | "evidence" }): Promise<{
    items: CaseRecord[];
    pagination: { page: number; per_page: number; total: number; pages: number; has_previous: boolean; has_next: boolean };
  }> {
    const params = new URLSearchParams({
      page: String(input.page),
      per_page: String(input.perPage),
      q: input.query,
      sort: input.sort,
    });
    if (input.status) params.set("status", input.status);
    const payload = await this.request<{
      items: ApiCaseDto[];
      pagination: { page: number; per_page: number; total: number; pages: number; has_previous: boolean; has_next: boolean };
    }>("/api/cases?" + params.toString());
    if (!payload || !Array.isArray(payload.items) || !payload.pagination) {
      throw new Error("The API returned an unexpected paginated case-list response.");
    }
    return { items: payload.items.map(mapCase), pagination: payload.pagination };
  }

  async listCaseMembers(caseId: string): Promise<{ case_id: string; items: Array<{ username: string; assigned_by: string; assigned_at: string }> }> {
    return this.request("/api/cases/" + encodeURIComponent(caseId) + "/members");
  }

  async assignCaseMember(caseId: string, username: string): Promise<{ case_id: string; username: string; assigned_by: string; assigned_at: string }> {
    return this.request("/api/cases/" + encodeURIComponent(caseId) + "/members", {
      method: "POST",
      body: JSON.stringify({ username }),
    });
  }

  async removeCaseMember(caseId: string, username: string): Promise<{ case_id: string; username: string; removed: boolean }> {
    return this.request("/api/cases/" + encodeURIComponent(caseId) + "/members/" + encodeURIComponent(username), {
      method: "DELETE",
    });
  }

  async changeCaseStatus(caseId: string, status: "in_progress" | "under_review" | "closed" | "archived", acknowledged = false): Promise<CaseRecord> {
    const payload = await this.request<ApiCaseDto>("/api/cases/" + encodeURIComponent(caseId) + "/status", {
      method: "PATCH",
      body: JSON.stringify({ status, acknowledged }),
    });
    return mapCase(payload);
  }

  async createCase(title: string, description = ""): Promise<CaseRecord> {
    const payload = await this.request<ApiCaseDto>("/api/cases", {
      method: "POST",
      body: JSON.stringify({ title, description }),
    });
    return mapCase(payload);
  }

  async deleteCase(caseId: string): Promise<{ case_id: string; deleted: boolean; records_retained: boolean }> {
    return this.request("/api/cases/" + encodeURIComponent(caseId), { method: "DELETE" });
  }

  async updateCase(caseId: string, input: { title?: string; description?: string }): Promise<CaseRecord> {
    const payload = await this.request<ApiCaseDto>("/api/cases/" + encodeURIComponent(caseId), {
      method: "PATCH",
      body: JSON.stringify(input),
    });
    return mapCase(payload);
  }

  async listEvidence(caseId?: string): Promise<EvidenceRecord[]> {
    const query = caseId ? "?case_id=" + encodeURIComponent(caseId) : "";
    const payload = await this.request<unknown>("/api/evidence" + query);
    if (!Array.isArray(payload)) throw new Error("The API returned an unexpected evidence-list response.");
    return payload.map((item) => mapEvidence(item as ApiEvidenceDto));
  }

  async uploadEvidence(caseId: string, file: File, classification = "unclassified"): Promise<EvidenceRecord & { processing_job?: ApiEvidenceDto["processing_job"] }> {
    const body = new FormData();
    body.set("case_id", caseId);
    body.set("classification", classification);
    body.set("file", file, file.name);
    const payload = await this.request<ApiEvidenceDto>("/api/evidence/upload", { method: "POST", body });
    return { ...mapEvidence(payload), processing_job: payload.processing_job };
  }

  async deleteEvidence(evidenceId: string): Promise<{ evidence_id: string; deleted: boolean; withdrawn: boolean; original_retained: boolean; custody_retained: boolean }> {
    return this.request("/api/evidence/" + encodeURIComponent(evidenceId), { method: "DELETE" });
  }

  async verifyEvidence(evidenceId: string): Promise<ApiVerificationDto> {
    return this.request("/api/evidence/" + encodeURIComponent(evidenceId) + "/verify", { method: "POST" });
  }

  async verifyComparisonCopy(evidenceId: string, file: File): Promise<{
    evidence_id: string; comparison_filename: string; comparison_size: number;
    expected: Record<string, string | null>; actual: Record<string, string>;
    compared_algorithms: string[]; mismatched_algorithms: string[];
    match: boolean; status: "MATCH" | "MISMATCH"; checked_at: string;
    comparison_copy_stored: false;
  }> {
    const body = new FormData();
    body.set("file", file, file.name);
    return this.request("/api/evidence/" + encodeURIComponent(evidenceId) + "/verify-copy", {
      method: "POST", body,
    });
  }

  async getCaseManifest(caseId: string): Promise<ApiManifestDto> {
    return this.request("/api/cases/" + encodeURIComponent(caseId) + "/manifest");
  }

  async getCaseActivity(caseId: string): Promise<unknown[]> {
    return this.request("/api/cases/" + encodeURIComponent(caseId) + "/activity");
  }

  async getTimeline(caseId: string, page = 1, perPage = 100): Promise<unknown> {
    return this.request("/api/timeline?case_id=" + encodeURIComponent(caseId) + "&page=" + page + "&per_page=" + perPage);
  }

  async getTimelineAnalysis(caseId: string): Promise<unknown> {
    return this.request("/api/timeline/analysis?case_id=" + encodeURIComponent(caseId));
  }

  async getCorrelation(caseId: string): Promise<unknown> {
    return this.request("/api/correlation?case_id=" + encodeURIComponent(caseId));
  }

  async getGraph(caseId: string): Promise<unknown> {
    return this.request("/api/graph?case_id=" + encodeURIComponent(caseId));
  }

  async enqueueProcessing(evidenceId: string, profile: "identify" | "indicators" | "full" = "full"): Promise<ApiProcessingJobDto> {
    return this.request("/api/processing/enqueue", {
      method: "POST", body: JSON.stringify({ evidence_id: evidenceId, profile }),
    });
  }

  async getProcessingJob(jobId: string): Promise<ApiProcessingJobDto> {
    return this.request("/api/processing/jobs/" + encodeURIComponent(jobId));
  }

  async listProcessingRuns(evidenceId?: string): Promise<ApiProcessingRunDto[]> {
    const query = evidenceId ? "?evidence_id=" + encodeURIComponent(evidenceId) : "";
    const payload = await this.request<unknown>("/api/processing" + query);
    if (!Array.isArray(payload)) throw new Error("The API returned an unexpected processing-run response.");
    return payload as ApiProcessingRunDto[];
  }

  async runProcessing(evidenceId: string, profile: "identify" | "indicators" | "full" = "full"): Promise<ApiProcessingRunDto> {
    return this.request("/api/processing", { method: "POST", body: JSON.stringify({ evidence_id: evidenceId, profile }) });
  }

  async listArtifacts(runId: string): Promise<ApiArtifactDto[]> {
    const payload = await this.request<unknown>("/api/artifacts?run_id=" + encodeURIComponent(runId));
    if (!Array.isArray(payload)) throw new Error("The API returned an unexpected artifact-list response.");
    return payload as ApiArtifactDto[];
  }

  async getEvidenceCustody(evidenceId: string): Promise<unknown[]> {
    return this.request("/api/evidence/" + encodeURIComponent(evidenceId) + "/custody");
  }

  async verifyCustodyChain(): Promise<{ valid: boolean; events_checked: number; first_invalid_event_id: number | null }> {
    return this.request("/api/custody/verify");
  }

  async renderCaseStoryAudio(caseIds: string[], text: string, sources: Array<Record<string, unknown>> = [], historicalCaseIds: number[] = []): Promise<Blob> {
    const response = await fetch(this.baseUrl + "/api/case-stories/audio", {
      method: "POST",
      headers: { Authorization: "Bearer " + this.token, "Content-Type": "application/json" },
      body: JSON.stringify({ case_ids: caseIds, text, sources, historical_case_ids: historicalCaseIds }),
      signal: AbortSignal.timeout(this.timeoutMs),
    });
    if (!response.ok) {
      let message = "Narration export failed.";
      try { const payload = await response.json() as {error?:string}; message = payload.error || message; } catch { /* non-JSON error */ }
      throw new TraceDfApiError(message, response.status);
    }
    return response.blob();
  }

  async createCaseStory(caseIds: string[], historicalCaseIds: number[] = []): Promise<{
    story_type: string; generation_method: string;
    cases: Array<{case_id:string;title:string;chapters:Array<{chapter_id:string;title:string;narration_text:string;sources:Array<Record<string,unknown>>;limitations:string[]}>;evidence_count:number;completed_run_count:number}>;
    historical_chapters: Array<{chapter_id:string;title:string;narration_text:string;sources:Array<Record<string,unknown>>;limitations:string[]}>;
    narration_supported_by_client: boolean; narration_note: string; limitations: string[];
  }> {
    return this.request("/api/case-stories", {
      method: "POST", body: JSON.stringify({case_ids: caseIds, historical_case_ids: historicalCaseIds}),
    });
  }

  async runHistoricalGraphRag(caseId: string, question: string, includeActiveCaseContext: boolean): Promise<{
    retrieval_method: string; embedding_model: string; retrieved_cases: Array<Record<string, unknown>>;
    graph: {nodes: Array<Record<string, unknown>>; edges: Array<Record<string, unknown>>};
    synthesis: Record<string, unknown> | null; limitations: string[];
  }> {
    return this.request("/api/cases/" + encodeURIComponent(caseId) + "/historical-graphrag", {
      method: "POST", body: JSON.stringify({question, include_active_case_context: includeActiveCaseContext}),
    });
  }

  async getHistoricalCase(referenceId: number): Promise<unknown> {
    return this.request("/api/historical-cases/" + referenceId);
  }

  async listHistoricalCases(query = ""): Promise<{ count: number; items: unknown[] }> {
    const suffix = query ? "?q=" + encodeURIComponent(query) : "";
    return this.request("/api/historical-cases" + suffix);
  }

  async getHistoricalCandidates(caseId: string): Promise<unknown> {
    return this.request("/api/cases/" + encodeURIComponent(caseId) + "/historical-candidates");
  }

  async linkHistoricalCase(caseId: string, historicalCaseId: number, rationale: string, relevance = "contextual"): Promise<unknown> {
    return this.request("/api/cases/" + encodeURIComponent(caseId) + "/historical-links", {
      method: "POST",
      body: JSON.stringify({ historical_case_id: historicalCaseId, rationale, relevance }),
    });
  }

  async reviewHistoricalLink(caseId: string, historicalCaseId: number, decision: "accepted" | "rejected", note = ""): Promise<unknown> {
    return this.request("/api/cases/" + encodeURIComponent(caseId) + "/historical-links/" + historicalCaseId + "/review", {
      method: "POST",
      body: JSON.stringify({ decision, note }),
    });
  }

  async getHistoricalGraph(caseId: string): Promise<unknown> {
    return this.request("/api/cases/" + encodeURIComponent(caseId) + "/historical-graph");
  }

  async listFindings(caseId: string, page = 1, perPage = 25): Promise<{ case_id: string; items: unknown[]; pagination: { page: number; per_page: number; total: number; pages: number; has_previous: boolean; has_next: boolean } }> {
    return this.request("/api/cases/" + encodeURIComponent(caseId) + "/findings?page=" + page + "&per_page=" + perPage);
  }

  async createFinding(caseId: string, input: { title: string; statement: string; confidence?: string; limitations?: string[]; sources: Array<{ evidence_id: string; artifact_id?: number; rationale: string }> }): Promise<unknown> {
    return this.request("/api/cases/" + encodeURIComponent(caseId) + "/findings", { method: "POST", body: JSON.stringify(input) });
  }

  async reviseFinding(findingId: string, input: {title:string;statement:string;confidence:string;limitations:string[];sources:Array<{evidence_id:string;rationale:string;artifact_id?:number}>}): Promise<unknown> {
    return this.request("/api/findings/" + encodeURIComponent(findingId), { method: "PATCH", body: JSON.stringify(input) });
  }

  async submitFinding(findingId: string): Promise<unknown> {
    return this.request("/api/findings/" + encodeURIComponent(findingId) + "/submit", { method: "POST" });
  }

  async reviewFinding(findingId: string, decision: "accepted" | "rejected" | "needs_revision", note = ""): Promise<unknown> {
    return this.request("/api/findings/" + encodeURIComponent(findingId) + "/review", {
      method: "POST", body: JSON.stringify({ decision, note }),
    });
  }


  async runAgent(caseId: string, agentId: "evidence_inventory" | "artifact_review" | "timeline_review" | "correlation_review" | "historical_review", objective: string): Promise<unknown> {
    return this.request("/api/agents/run", { method: "POST", body: JSON.stringify({ case_id: caseId, agent_id: agentId, objective }) });
  }

  async runLLMSynthesis(caseId: string, objective: string): Promise<unknown> {
    return this.request("/api/agents/run-llm", {
      method: "POST", body: JSON.stringify({ case_id: caseId, objective }),
    });
  }

  async listAgentTasks(caseId: string): Promise<{ items: unknown[] }> {
    return this.request("/api/agents/tasks?case_id=" + encodeURIComponent(caseId));
  }

  async listReports(caseId: string, page = 1, perPage = 25): Promise<{ case_id: string; items: unknown[]; pagination: { page: number; per_page: number; total: number; pages: number; has_previous: boolean; has_next: boolean } }> {
    return this.request("/api/cases/" + encodeURIComponent(caseId) + "/reports?page=" + page + "&per_page=" + perPage);
  }


  async exportReport(reportId: string, format: "md" | "json" | "pdf" | "docx"): Promise<Blob> {
    const controller = new AbortController();
    const timeout = window.setTimeout(() => controller.abort(), this.timeoutMs);
    try {
      const response = await fetch(this.baseUrl + "/api/reports/" + encodeURIComponent(reportId) + "/export." + format, {
        headers: { Authorization: "Bearer " + this.token },
        signal: controller.signal,
      });
      if (!response.ok) {
        const payload = await response.json().catch(() => ({})) as { error?: string };
        throw new TraceDfApiError(payload.error || "Report export failed (" + response.status + ").", response.status, payload);
      }
      return await response.blob();
    } catch (error) {
      if (error instanceof TraceDfApiError) throw error;
      if (error instanceof DOMException && error.name === "AbortError") throw new Error("The report export timed out.");
      if (error instanceof TypeError) throw new Error("Could not reach the Flask API.");
      throw error;
    } finally {
      window.clearTimeout(timeout);
    }
  }

  async exportReportMarkdown(reportId: string): Promise<string> {
    return this.request<string>("/api/reports/" + encodeURIComponent(reportId) + "/export.md");
  }

  async createReport(caseId: string, title: string): Promise<unknown> {
    return this.request("/api/cases/" + encodeURIComponent(caseId) + "/reports", { method: "POST", body: JSON.stringify({ title }) });
  }
}

export async function loginWithPassword(baseUrl: string, username: string, password: string): Promise<TraceDfApi> {
  const candidate = baseUrl.trim().replace(/\/+$/, "");
  if (!candidate) throw new Error("The API URL is not configured.");
  const parsed = new URL(candidate);
  if (parsed.protocol !== "https:" && parsed.hostname !== "localhost" && parsed.hostname !== "127.0.0.1") {
    throw new Error("Use HTTPS for remote API connections.");
  }
  const response = await fetch(candidate + "/api/auth/login", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ username, password }),
  });
  const payload = await response.json().catch(() => ({})) as { access_token?: string; error?: string };
  if (!response.ok || !payload.access_token) throw new Error(payload.error || "Invalid username or password.");
  return new TraceDfApi({ baseUrl: candidate, token: payload.access_token });
}

export function configuredApiBaseUrl(): string {
  const configured = (import.meta as ImportMeta & { env?: { VITE_TRACE_DF_API_URL?: string } }).env?.VITE_TRACE_DF_API_URL;
  return typeof configured === "string" && configured.trim() ? configured.trim() : "http://localhost:5000";
}
