import { expect, test, type Page, type Route } from "@playwright/test";

const API_BASE = "http://localhost:5000";
const TEST_TOKEN = "e2e-only-fake-token-not-a-real-credential";
const TEST_CASE = {
  case_id: "CASE-001",
  title: "API Training Investigation",
  description: "Synthetic endpoint investigation for browser tests",
  created_by: "e2e-investigator",
  created_at: "2026-12-15T08:00:00Z",
  updated_at: "2026-12-15T08:00:00Z",
  status: "open",
  evidence_count: 0,
};
const TEST_EVIDENCE = {
  evidence_id: "EVD-001",
  case_id: "CASE-001",
  original_name: "synthetic-test-evidence.txt",
  size: 14,
  sha256: "a".repeat(64),
  mime: "text/plain",
  classification: "Log / structured data",
  status: "Acquired",
  added_by: "e2e-investigator",
  added_at: "2026-12-15T08:05:00Z",
  metadata: { type_label: "Synthetic text file" },
};
const CORS_HEADERS = {
  "access-control-allow-origin": "http://127.0.0.1:5173",
  "access-control-allow-headers": "Authorization, Content-Type",
  "access-control-allow-methods": "GET, POST, PATCH, DELETE, OPTIONS",
};

async function installApiMock(
  page: Page,
  respond: (path: string, method: string, route: Route) => Promise<{ status?: number; body: unknown; contentType?: string }>,
): Promise<string[]> {
  const authorizationHeaders: string[] = [];
  await page.route(API_BASE + "/**", async (route) => {
    const request = route.request();
    if (request.method() === "OPTIONS") {
      await route.fulfill({ status: 204, headers: CORS_HEADERS });
      return;
    }
    const authorization = request.headers().authorization;
    if (authorization) authorizationHeaders.push(authorization);
    const requestPath = new URL(request.url()).pathname;
    let result = requestPath === "/api/auth/login" && request.method() === "POST"
      ? { body: { access_token: TEST_TOKEN, token_type: "Bearer", expires_at: "2026-12-17T00:00:00Z" } }
      : requestPath === "/api/me" && request.method() === "GET"
        ? { body: { username: "e2e-investigator", role: "admin" } }
        : await respond(requestPath, request.method(), route);
    const requestUrl = new URL(request.url());
    if (requestPath === "/api/cases" && request.method() === "GET" && requestUrl.searchParams.has("page") && Array.isArray(result.body)) {
      const all = result.body as Array<Record<string, unknown>>;
      const page = Math.max(1, Number(requestUrl.searchParams.get("page")) || 1);
      const perPage = Math.max(1, Number(requestUrl.searchParams.get("per_page")) || 25);
      const query = (requestUrl.searchParams.get("q") || "").toLowerCase();
      const status = requestUrl.searchParams.get("status") || "";
      const sort = requestUrl.searchParams.get("sort") || "updated";
      let filtered = all.filter((item) =>
        (!query || [item.case_id, item.title, item.description, item.created_by].some((value) => String(value ?? "").toLowerCase().includes(query))) &&
        (!status || item.status === status)
      );
      if (sort === "name") filtered = filtered.sort((a, b) => String(a.title).localeCompare(String(b.title)));
      else if (sort === "evidence") filtered = filtered.sort((a, b) => Number(b.evidence_count ?? 0) - Number(a.evidence_count ?? 0));
      else filtered = filtered.sort((a, b) => String(b.updated_at ?? "").localeCompare(String(a.updated_at ?? "")) || String(b.case_id).localeCompare(String(a.case_id)));
      const pages = Math.ceil(filtered.length / perPage);
      result = { ...result, body: {
        items: filtered.slice((page - 1) * perPage, page * perPage),
        pagination: { page, per_page: perPage, total: filtered.length, pages, has_previous: page > 1, has_next: page < pages },
        filters: { q: query, status: status || null, sort },
      } };
    }
    await route.fulfill({
      status: result.status ?? 200,
      contentType: result.contentType ?? "application/json",
      headers: CORS_HEADERS,
      body: typeof result.body === "string" ? result.body : JSON.stringify(result.body),
    });
  });
  return authorizationHeaders;
}

async function enterConnectedMode(page: Page) {
  await page.goto("/");
  await page.route(API_BASE + "/api/auth/login", async (route) => {
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        access_token: TEST_TOKEN,
        token_type: "Bearer",
        expires_at: "2026-12-17T00:00:00Z",
      }),
    });
  });
  await page.getByLabel("Investigator ID").fill("e2e-investigator");
  await page.getByLabel("Password").fill("synthetic-e2e-password");
  await page.getByRole("button", { name: /Sign in securely/ }).click();
}

test("exposes labeled login controls, a primary heading and an announced authentication error", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("main")).toBeVisible();
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  await expect(page.getByLabel("Investigator ID")).toHaveAttribute("autocomplete", "username");
  await expect(page.getByLabel("Password")).toHaveAttribute("autocomplete", "current-password");
  await page.getByLabel("Investigator ID").fill("synthetic-investigator");
  await page.getByLabel("Password").fill("incorrect-synthetic-password");
  await page.getByRole("button", { name: /Sign in securely/ }).click();
  await expect(page.getByRole("alert")).toBeVisible();
});

test("provides a visible skip link and moves keyboard focus to main content", async ({ page }) => {
  await installApiMock(page, async (path, method) => {
    if (path === "/api/health" && method === "GET") return { body: { status: "ok" } };
    if (path === "/api/cases" && method === "GET") return { body: [TEST_CASE] };
    if (path === "/api/evidence" && method === "GET") return { body: [TEST_EVIDENCE] };
    return { status: 404, body: { error: "Unmocked API route: " + method + " " + path } };
  });
  await enterConnectedMode(page);
  // Login removes the focused submit button; explicitly clear the stale focus
  // before starting the keyboard-only navigation assertion.
  await page.evaluate(() => {
    (document.activeElement as HTMLElement | null)?.blur();
    window.scrollTo(0, 0);
  });
  await page.keyboard.press("Tab");
  const skipLink = page.getByRole("link", { name: "Skip to main content" });
  await expect(skipLink).toBeFocused();
  await expect(skipLink).toBeVisible();
  await page.keyboard.press("Enter");
  await expect(page.locator("#main-content")).toBeFocused();
  await expect(page.getByRole("main")).toBeVisible();
});

test("protects deep links and requires investigator credentials without exposing demo access", async ({ page }) => {
  let unexpectedApiRequests = 0;
  await page.route(API_BASE + "/**", async (route) => {
    unexpectedApiRequests += 1;
    await route.fulfill({
      status: 500,
      contentType: "application/json",
      headers: CORS_HEADERS,
      body: JSON.stringify({ error: "No API request is expected before sign-in." }),
    });
  });
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.goto("/cases/TRC-2026-001/evidence");

  await expect(page.getByRole("heading", { name: "Welcome back." })).toBeVisible();
  await expect(page.getByLabel("Investigator ID")).toBeVisible();
  await expect(page.getByLabel("Password")).toBeVisible();
  await expect(page.getByRole("button", { name: /Sign in securely/ })).toBeDisabled();
  await expect(page.getByRole("button", { name: /Enter demo workspace/i })).toHaveCount(0);
  await expect(page.getByRole("button", { name: /Vaidika Rai/ })).toHaveCount(0);
  expect(await page.evaluate(() => window.matchMedia("(prefers-reduced-motion: reduce)").matches)).toBe(true);
  expect(unexpectedApiRequests).toBe(0);
});
test("uses the shared case register to upload synthetic evidence and display the server verification result", async ({ page }) => {
  let uploadedEvidence: typeof TEST_EVIDENCE | null = null;
  let verifyCalls = 0;
  const authorizationHeaders = await installApiMock(page, async (path, method) => {
    if (path === "/api/health" && method === "GET") return { body: { status: "ok" } };
    if (path === "/api/cases" && method === "GET") return { body: [TEST_CASE] };
    if (path === "/api/evidence" && method === "GET") return { body: uploadedEvidence ? [uploadedEvidence] : [] };
    if (path === "/api/cases/CASE-001/activity" && method === "GET") return { body: [] };
    if (path === "/api/evidence/upload" && method === "POST") {
      uploadedEvidence = {
        ...TEST_EVIDENCE,
        processing_job: { job_id: "JOB-EVD-001", status: "queued", profile: "full" },
      };
      return { status: 201, body: uploadedEvidence };
    }
    if (path === "/api/processing/enqueue" && method === "POST") {
      return { status: 202, body: {
        job_id: "JOB-EVD-001", evidence_id: "EVD-001", status: "queued",
        profile: "full", attempts: 0, run_id: null, error: null,
      } };
    }
    if (path === "/api/processing/jobs/JOB-EVD-001" && method === "GET") {
      return { body: {
        job_id: "JOB-EVD-001", evidence_id: "EVD-001", status: "queued",
        profile: "full", attempts: 0, run_id: null, error: null,
      } };
    }
    if (path === "/api/evidence/EVD-001/verify" && method === "POST") {
      verifyCalls += 1;
      return {
        body: {
          evidence_id: "EVD-001",
          expected_sha256: TEST_EVIDENCE.sha256,
          actual_sha256: TEST_EVIDENCE.sha256,
          match: true,
          status: "verified",
          checked_at: "2026-12-15T08:10:00Z",
        },
      };
    }
    return { status: 404, body: { error: "Unmocked API route: " + method + " " + path } };
  });

  await page.goto("/");
  await enterConnectedMode(page);
  await expect(page.getByText("CONNECTED API", { exact: true })).toBeVisible();

  const storage = await page.evaluate(() => ({
    localStorageLength: window.localStorage.length,
    sessionStorageLength: window.sessionStorage.length,
  }));
  expect(storage.localStorageLength).toBe(0);
  expect(storage.sessionStorageLength).toBe(0);

  await page.getByRole("button", { name: "Cases log" }).click();
  await expect(page.getByRole("heading", { name: /Cases log/ })).toBeVisible();
  await page.getByRole("button", { name: /Open API Training Investigation, case CASE-001/ }).click();
  await expect(page).toHaveURL(/\/cases\/CASE-001\/overview$/);

  const caseNavigation = page.getByRole("navigation", { name: "Case workspace sections" });
  await caseNavigation.getByRole("button", { name: "Evidence" }).click();
  await expect(page).toHaveURL(/\/cases\/CASE-001\/evidence$/);
  await page.getByRole("button", { name: "Upload evidence" }).click();
  await page.locator("#evidence-api-file").setInputFiles({
    name: "synthetic-test-evidence.txt",
    mimeType: "text/plain",
    buffer: Buffer.from("SYNTHETIC TEST"),
  });
  await page.getByRole("button", { name: "Upload to Flask" }).click();

  await expect(page.getByText(/Evidence EVD-001 was preserved and automatically queued for full forensic examination/)).toBeVisible();
  await expect(page.getByText("synthetic-test-evidence.txt")).toBeVisible();
  await page.getByRole("button", { name: "Verify integrity" }).click();
  await expect(page.getByText(/LAST CHECK: VERIFIED/)).toBeVisible();
  expect(verifyCalls).toBeGreaterThanOrEqual(1);
  expect(authorizationHeaders.length).toBeGreaterThan(0);
  expect(authorizationHeaders.every((value) => value === "Bearer " + TEST_TOKEN)).toBe(true);

  await page.getByRole("button", { name: "Open investigator profile", exact: true }).click();
  await expect(page.getByRole("heading", { name: /e2e-investigator/ })).toBeVisible();
  await page.getByRole("button", { name: "Sign out of TRACE-DF" }).click();
  await expect(page.getByRole("heading", { name: "Welcome back." })).toBeVisible();
});

test("keeps the investigator on the login page when password authentication is rejected", async ({ page }) => {
  await page.route(API_BASE + "/api/auth/login", async (route) => {
    await route.fulfill({ status: 401, contentType: "application/json", body: JSON.stringify({ error: "Invalid username or password" }) });
  });

  await page.goto("/");
  await page.getByLabel("Investigator ID").fill("unknown-investigator");
  await page.getByLabel("Password").fill("incorrect-password");
  await page.getByRole("button", { name: /Sign in securely/ }).click();

  await expect(page.getByRole("alert")).toContainText("Invalid username or password");
  await expect(page.getByRole("heading", { name: "Welcome back." })).toBeVisible();
  await expect(page.getByRole("button", { name: /Sign in securely/ })).toBeVisible();
});

test("runs a supported processing profile and inspects its source-linked artifacts", async ({ page }) => {
  let hasRun = false;
  let processingCalls = 0;
  let artifactCalls = 0;
  const run = {
    run_id: "RUN-001",
    evidence_id: "EVD-001",
    profile: "indicators",
    tool_version: "trace-df-test-parser/1.0",
    config_hash: "b".repeat(64),
    status: "completed",
    started_at: "2026-12-16T08:00:00Z",
    finished_at: "2026-12-16T08:00:01Z",
    started_by: "e2e-investigator",
    config: { profile: "indicators", assume_timezone: "UTC" },
    limitations: [],
    artifact_count: 1,
  };
  const artifact = {
    id: 1,
    run_id: "RUN-001",
    evidence_id: "EVD-001",
    type: "indicator",
    value: "198.51.100.25",
    line_no: 1,
    ts: null,
    data: { indicator_type: "ipv4", source_line: 1 },
  };
  const authorizationHeaders = await installApiMock(page, async (path, method, route) => {
    if (path === "/api/health" && method === "GET") return { body: { status: "ok" } };
    if (path === "/api/cases" && method === "GET") return { body: [TEST_CASE] };
    if (path === "/api/evidence" && method === "GET") return { body: [TEST_EVIDENCE] };
    if (path === "/api/cases/CASE-001/activity" && method === "GET") return { body: [] };
    if (path === "/api/processing" && method === "GET") return { body: hasRun ? [run] : [] };
    if (path === "/api/processing/enqueue" && method === "POST") {
      processingCalls += 1;
      const body = route.request().postDataJSON() as { evidence_id?: string; profile?: string };
      expect(body).toEqual({ evidence_id: "EVD-001", profile: "indicators" });
      hasRun = true;
      return { status: 202, body: {
        job_id: "JOB-E2E-001", evidence_id: "EVD-001", profile: "indicators",
        status: "queued", created_at: "2026-12-16T08:00:00Z",
      } };
    }
    if (path.startsWith("/api/processing/jobs/") && method === "GET") {
      hasRun = true;
      return { body: {
        job_id: "JOB-E2E-001", evidence_id: "EVD-001", profile: "indicators",
        status: "completed", created_at: "2026-12-16T08:00:00Z",
        started_at: "2026-12-16T08:00:00Z", finished_at: "2026-12-16T08:00:01Z",
        attempts: 1, run_id: "RUN-001", error: null,
      } };
    }
    if (path === "/api/artifacts" && method === "GET") {
      artifactCalls += 1;
      return { body: hasRun ? [artifact] : [] };
    }
    return { status: 404, body: { error: "Unmocked API route: " + method + " " + path } };
  });

  await page.goto("/");
  await enterConnectedMode(page);
  await page.getByRole("button", { name: "Cases log" }).click();
  await page.getByRole("button", { name: /Open API Training Investigation, case CASE-001/ }).click();
  await page.getByRole("navigation", { name: "Case workspace sections" })
    .getByRole("button", { name: "Forensic analysis" }).click();

  await expect(page.getByLabel("Evidence to process")).toHaveValue("EVD-001");
  await page.getByLabel("Processing profile").selectOption("indicators");
  await page.getByRole("button", { name: "Run forensic processing" }).click();

  await expect(page.getByText("RUN-001", { exact: true }).first()).toBeVisible();
  await expect(page.getByText("completed", { exact: true }).first()).toBeVisible();
  await expect(page.getByText("198.51.100.25")).toBeVisible();
  await expect(page.getByText("indicator", { exact: true })).toBeVisible();
  expect(processingCalls).toBe(1);
  expect(artifactCalls).toBeGreaterThan(0);
  expect(authorizationHeaders.length).toBeGreaterThan(0);
  expect(authorizationHeaders.every((value) => value === "Bearer " + TEST_TOKEN)).toBe(true);
});


test("creates a server case and advances its persisted lifecycle from the case register", async ({ page }) => {
  let cases = [{ ...TEST_CASE }];
  let createCalls = 0;
  let statusCalls = 0;
  const authorizationHeaders = await installApiMock(page, async (path, method, route) => {
    if (path === "/api/health" && method === "GET") return { body: { status: "ok" } };
    if (path === "/api/cases" && method === "GET") return { body: cases };
    if (path === "/api/evidence" && method === "GET") return { body: [] };
    if (path === "/api/cases" && method === "POST") {
      createCalls += 1;
      const body = route.request().postDataJSON() as { title: string; description: string };
      expect(body.title).toBe("Operation Vertical Slice");
      const created = {
        case_id: "CASE-002", title: body.title, description: body.description,
        created_by: "e2e-investigator", created_at: "2026-12-16T09:00:00Z",
        updated_at: "2026-12-16T09:00:00Z", status: "open", evidence_count: 0,
      };
      cases = [...cases, created];
      return { status: 201, body: created };
    }
    if (path === "/api/cases/CASE-002/status" && method === "PATCH") {
      statusCalls += 1;
      expect(route.request().postDataJSON()).toEqual({ status: "in_progress", acknowledged: false });
      cases = cases.map((item) => item.case_id === "CASE-002" ? { ...item, status: "in_progress" } : item);
      return { body: cases.find((item) => item.case_id === "CASE-002") };
    }
    return { status: 404, body: { error: "Unmocked API route: " + method + " " + path } };
  });

  await page.goto("/");
  await enterConnectedMode(page);
  await page.getByRole("button", { name: "Cases log" }).click();
  await page.getByRole("button", { name: "New case" }).click();
  await page.getByLabel("Case title").fill("Operation Vertical Slice");
  await page.getByLabel("Investigation category").selectOption({ label: "Endpoint investigation" });
  await page.getByRole("button", { name: "Create on server" }).click();
  await expect(page).toHaveURL(/\/cases\/CASE-002\/overview$/);
  await expect(page.getByRole("heading", { name: "Operation Vertical Slice." })).toBeVisible();

  await page.getByRole("button", { name: "Cases log" }).click();
  await expect(page.getByRole("button", { name: /Open Operation Vertical Slice, case CASE-002/ })).toBeVisible();
  await page.getByRole("button", { name: "Move Operation Vertical Slice to In progress" }).click();
  await expect(page.locator(".cases-directory-row").filter({ hasText: "Operation Vertical Slice" }).getByText("Processing", { exact: true })).toBeVisible();
  expect(createCalls).toBe(1);
  expect(statusCalls).toBe(1);
  expect(authorizationHeaders.length).toBeGreaterThan(0);
  expect(authorizationHeaders.every((value) => value === "Bearer " + TEST_TOKEN)).toBe(true);
});


test("creates, submits and reviews an evidence-linked finding before generating and exporting its report", async ({ page }) => {
  let finding: Record<string, unknown> | null = null;
  let report: Record<string, unknown> | null = null;
  const auth = await installApiMock(page, async (path, method, route) => {
    if (path === "/api/health" && method === "GET") return { body: { status: "ok" } };
    if (path === "/api/cases" && method === "GET") return { body: [TEST_CASE] };
    if (path === "/api/evidence" && method === "GET") return { body: [TEST_EVIDENCE] };
    if (path === "/api/cases/CASE-001/activity" && method === "GET") return { body: [] };
    if (path === "/api/cases/CASE-001/findings" && method === "GET") {
      return { body: { case_id: "CASE-001", items: finding ? [finding] : [], pagination: { page: 1, per_page: 25, total: finding ? 1 : 0, pages: 1, has_previous: false, has_next: false } } };
    }
    if (path === "/api/cases/CASE-001/findings" && method === "POST") {
      const body = route.request().postDataJSON() as { title: string; statement: string; sources: Array<{ evidence_id: string; rationale: string }> };
      expect(body.sources[0].evidence_id).toBe("EVD-001");
      finding = {
        finding_id: "FND-0001", case_id: "CASE-001", title: body.title, statement: body.statement,
        status: "draft", confidence: "moderate", sources: body.sources, reviews: [],
      };
      return { status: 201, body: finding };
    }
    if (path === "/api/findings/FND-0001/submit" && method === "POST") {
      finding = { ...finding!, status: "submitted" };
      return { body: finding };
    }
    if (path === "/api/findings/FND-0001/review" && method === "POST") {
      const body = route.request().postDataJSON() as { decision: string; note: string };
      expect(body.decision).toBe("accepted");
      finding = { ...finding!, status: "accepted", reviews: [{ decision: "accepted", reviewer: "e2e-reviewer", note: body.note }] };
      return { body: finding };
    }
    if (path === "/api/cases/CASE-001/reports" && method === "GET") {
      return { body: { case_id: "CASE-001", items: report ? [report] : [], pagination: { page: 1, per_page: 25, total: report ? 1 : 0, pages: 1, has_previous: false, has_next: false } } };
    }
    if (path === "/api/cases/CASE-001/reports" && method === "POST") {
      report = {
        report_id: "RPT-0001", case_id: "CASE-001", title: "Synthetic investigation report",
        status: "generated", version: 1, created_by: "e2e-investigator",
        created_at: "2026-12-16T10:00:00Z",
        content: { case: TEST_CASE, evidence_register: [TEST_EVIDENCE], reviewed_findings: [finding] },
      };
      return { status: 201, body: report };
    }
    if (path === "/api/reports/RPT-0001/export.md" && method === "GET") {
      return {
        body: "# Synthetic investigation report\\n",
        contentType: "text/markdown; charset=utf-8",
      };
    }
    return { status: 404, body: { error: "Unmocked API route: " + method + " " + path } };
  });

  await page.goto("/");
  await enterConnectedMode(page);
  await page.getByRole("button", { name: "Findings", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Findings review." })).toBeVisible();
  await page.getByLabel("Title", { exact: true }).fill("Suspicious network indicator");
  await page.getByLabel("Statement", { exact: true }).fill("A synthetic IP indicator appears in the acquired log.");
  await page.getByLabel("Source rationale").fill("Line 1 of the synthetic acquired log contains the indicator.");
  await page.getByRole("button", { name: "Save finding draft" }).click();
  await expect(page.getByText("FND-0001 · DRAFT")).toBeVisible();
  await page.getByRole("button", { name: "Submit for review" }).click();
  await expect(page.getByText("FND-0001 · SUBMITTED")).toBeVisible();
  await page.getByRole("button", { name: "Accept" }).click();
  await expect(page.getByText("FND-0001 · ACCEPTED")).toBeVisible();

  await page.getByRole("button", { name: "Reports", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Reports and documentation." })).toBeVisible();
  await page.getByLabel("Report title").fill("Synthetic investigation report");
  await page.getByRole("button", { name: "Generate report snapshot" }).click();
  await expect(page.getByText("RPT-0001 · version 1 · generated")).toBeVisible();
  const downloadPromise = page.waitForEvent("download");
  await page.getByRole("button", { name: "Export Markdown" }).click();
  const download = await downloadPromise;
  expect(download.suggestedFilename()).toBe("RPT-0001.md");
  expect(auth.length).toBeGreaterThan(0);
  expect(auth.every((value) => value === "Bearer " + TEST_TOKEN)).toBe(true);
});


test("allows an administrator to assign and remove an investigator from a case", async ({ page }) => {
  let assignment: { case_id: string; username: string } | null = null;
  let members: Array<{ username: string; assigned_by: string; assigned_at: string }> = [];
  let removed = false;
  const authorizationHeaders = await installApiMock(page, async (path, method, route) => {
    if (path === "/api/health" && method === "GET") return { body: { status: "ok" } };
    if (path === "/api/cases" && method === "GET") return { body: [TEST_CASE] };
    if (path === "/api/evidence" && method === "GET") return { body: [] };
    if (path === "/api/cases/CASE-001/activity" && method === "GET") return { body: [] };
    if (path === "/api/cases/CASE-001/members" && method === "GET") return { body: { case_id: "CASE-001", items: members } };
    if (path === "/api/cases/CASE-001/members" && method === "POST") {
      assignment = route.request().postDataJSON() as { case_id: string; username: string };
      const member = { username: assignment.username, assigned_by: "e2e-investigator", assigned_at: "2026-12-17T08:00:00Z" };
      members = [member];
      return { status: 201, body: { case_id: "CASE-001", ...member } };
    }
    if (path === "/api/cases/CASE-001/members/vaidika-investigator" && method === "DELETE") {
      members = [];
      removed = true;
      return { body: { case_id: "CASE-001", username: "vaidika-investigator", removed: true } };
    }
    return { status: 404, body: { error: "Unmocked API route: " + method + " " + path } };
  });

  await page.goto("/");
  await enterConnectedMode(page);
  await page.getByRole("button", { name: "Cases log" }).click();
  await page.getByRole("button", { name: "Assign investigator to API Training Investigation" }).click();
  await page.getByLabel("Investigator username").fill("vaidika-investigator");
  await page.getByRole("button", { name: "Assign", exact: true }).click();

  await expect.poll(() => assignment?.username).toBe("vaidika-investigator");
  await expect(page.getByText("vaidika-investigator", { exact: false })).toBeVisible();
  await page.getByRole("button", { name: "Remove vaidika-investigator" }).click();
  await expect.poll(() => removed).toBe(true);
  await expect(page.getByText("No investigators assigned yet.")).toBeVisible();
  expect(authorizationHeaders.length).toBeGreaterThan(0);
  expect(authorizationHeaders.every((header) => header === "Bearer " + TEST_TOKEN)).toBe(true);
});


test("paginates the connected case register on the server and applies search filters", async ({ page }) => {
  const manyCases = Array.from({ length: 26 }, (_, index) => ({
    ...TEST_CASE,
    case_id: "CASE-" + String(index + 1).padStart(3, "0"),
    title: "Synthetic paginated case " + String(index + 1).padStart(3, "0"),
    description: index === 0 ? "Unique pagination search marker" : "Synthetic fixture",
    updated_at: "2026-12-17T08:00:00Z",
  }));
  await installApiMock(page, async (path, method) => {
    if (path === "/api/health" && method === "GET") return { body: { status: "ok" } };
    if (path === "/api/cases" && method === "GET") return { body: manyCases };
    if (path === "/api/evidence" && method === "GET") return { body: [] };
    return { status: 404, body: { error: "Unmocked API route: " + method + " " + path } };
  });

  await page.goto("/");
  await enterConnectedMode(page);
  await page.getByRole("button", { name: "Cases log" }).click();

  await expect(page.getByText("DISPLAYING 1–25 OF 26")).toBeVisible();
  await expect(page.getByRole("button", { name: "Open Synthetic paginated case 026, case CASE-026" })).toBeVisible();
  await page.getByRole("button", { name: "Next" }).click();
  await expect(page.getByText("DISPLAYING 26–26 OF 26")).toBeVisible();
  await expect(page.getByRole("button", { name: "Open Synthetic paginated case 001, case CASE-001" })).toBeVisible();

  await page.getByLabel("Search cases").fill("Unique pagination search marker");
  await expect(page.getByText("DISPLAYING 1–1 OF 1")).toBeVisible();
  await expect(page.getByRole("button", { name: "Open Synthetic paginated case 001, case CASE-001" })).toBeVisible();
});


test("keeps case closure out of the case directory and inside the readiness-gated workspace", async ({ page }) => {
  await installApiMock(page, async (path, method) => {
    if (path === "/api/health" && method === "GET") return { body: { status: "ok" } };
    if (path === "/api/cases" && method === "GET") return { body: [{ ...TEST_CASE, status: "under_review" }] };
    if (path === "/api/evidence" && method === "GET") return { body: [] };
    return { status: 404, body: { error: "Unmocked API route: " + method + " " + path } };
  });
  await page.goto("/");
  await enterConnectedMode(page);
  await page.getByRole("button", { name: "Cases log" }).click();
  await expect(page.getByRole("button", { name: /Open API Training Investigation, case CASE-001/ })).toBeVisible();
  await expect(page.getByRole("button", { name: "Move API Training Investigation to Closed" })).toHaveCount(0);
});

test("renders the connected intelligence graph from persisted API nodes and edges", async ({ page }) => {
  let graphCalls = 0;
  await installApiMock(page, async (path, method) => {
    if (path === "/api/health" && method === "GET") return { body: { status: "ok" } };
    if (path === "/api/cases" && method === "GET") return { body: [TEST_CASE] };
    if (path === "/api/evidence" && method === "GET") return { body: [TEST_EVIDENCE] };
    if (path === "/api/cases/CASE-001/activity" && method === "GET") return { body: [] };
    if (path === "/api/graph" && method === "GET") {
      graphCalls += 1;
      return { body: {
        case_id: "CASE-001",
        nodes: [
          { id: "EVD-001", type: "evidence", label: "synthetic-test-evidence.txt" },
          { id: "IND:ipv4:198.51.100.25", type: "indicator", indicator_type: "ipv4", label: "198.51.100.25", shared: true },
        ],
        edges: [{ source: "EVD-001", target: "IND:ipv4:198.51.100.25", relation: "contains", run_id: "RUN-001", count: 1 }],
        note: "Only indicators shared by 2+ evidence items are drawn.",
      } };
    }
    return { status: 404, body: { error: "Unmocked API route: " + method + " " + path } };
  });
  await page.goto("/");
  await enterConnectedMode(page);
  await page.getByRole("button", { name: "Cases log" }).click();
  await page.getByRole("button", { name: /Open API Training Investigation, case CASE-001/ }).click();
  await page.getByRole("navigation", { name: "Case workspace sections" }).getByRole("button", { name: "Intelligence graph" }).click();
  await expect(page.getByText("2 / 2 API NODES")).toBeVisible();
  await expect(page.getByRole("button", { name: /synthetic-test-evidence\.txt/ })).toBeVisible();
  await expect(page.getByRole("button", { name: /198\.51\.100\.25/ })).toBeVisible();
  await expect(page.getByText(/Persisted processing artifacts; exact indicator matches only/)).toBeVisible();
  expect(graphCalls).toBeGreaterThanOrEqual(1);
});

test("renders parsed timeline events with evidence digest, run and timestamp assumptions", async ({ page }) => {
  let timelineCalls = 0;
  await installApiMock(page, async (path, method) => {
    if (path === "/api/health" && method === "GET") return { body: { status: "ok" } };
    if (path === "/api/cases" && method === "GET") return { body: [TEST_CASE] };
    if (path === "/api/evidence" && method === "GET") return { body: [TEST_EVIDENCE] };
    if (path === "/api/cases/CASE-001/activity" && method === "GET") return { body: [] };
    if (path === "/api/timeline" && method === "GET") {
      timelineCalls += 1;
      return { body: {
        case_id: "CASE-001", timezone: "UTC", count: 1,
        pagination: { page: 1, per_page: 100, total: 1, pages: 1, has_previous: false, has_next: false },
        events: [{
          timestamp: "2026-12-16T08:15:30.000000Z",
          description: "Synthetic authentication event",
          evidence_ref: "EVD-001",
          source_file: "synthetic-test-evidence.txt",
          line_no: 17,
          run_id: "RUN-001",
          evidence_sha256: TEST_EVIDENCE.sha256,
          assumptions: { timezone_assumed: true, year_assumed: false },
          format: "iso8601",
        }],
      } };
    }
    return { status: 404, body: { error: "Unmocked API route: " + method + " " + path } };
  });
  await page.goto("/");
  await enterConnectedMode(page);
  await page.getByRole("button", { name: "Cases log" }).click();
  await page.getByRole("button", { name: /Open API Training Investigation, case CASE-001/ }).click();
  await page.getByRole("navigation", { name: "Case workspace sections" }).getByRole("button", { name: "Timeline" }).click();
  await expect(page.getByText("1 / 1 PARSED EVENTS")).toBeVisible();
  await expect(page.getByRole("button", { name: /Synthetic authentication event/ })).toBeVisible();
  await expect(page.getByText(TEST_EVIDENCE.sha256)).toBeVisible();
  await expect(page.getByText("RUN-001")).toBeVisible();
  await expect(page.getByText("17", { exact: true })).toBeVisible();
  await expect(page.getByText('{"timezone_assumed":true,"year_assumed":false}')).toBeVisible();
  await expect(page.getByText(/Parser-derived UTC chronology/)).toBeVisible();
  expect(timelineCalls).toBeGreaterThanOrEqual(1);
});


test("renders per-evidence custody events and administrator hash-chain verification", async ({ page }) => {
  let custodyCalls = 0;
  let verifyCalls = 0;
  await installApiMock(page, async (path, method) => {
    if (path === "/api/health" && method === "GET") return { body: { status: "ok" } };
    if (path === "/api/cases" && method === "GET") return { body: [TEST_CASE] };
    if (path === "/api/evidence" && method === "GET") return { body: [TEST_EVIDENCE] };
    if (path === "/api/cases/CASE-001/activity" && method === "GET") return { body: [] };
    if (path === "/api/evidence/EVD-001/custody" && method === "GET") {
      custodyCalls += 1;
      return { body: [{
        id: 12, case_id: "CASE-001", evidence_id: "EVD-001",
        action: "acquired", actor: "e2e-investigator",
        details: { original_name: "synthetic-test-evidence.txt", sha256: TEST_EVIDENCE.sha256 },
        ts: "2026-12-15T08:05:00Z",
        prev_hash: "0".repeat(64), event_hash: "b".repeat(64),
      }] };
    }
    if (path === "/api/custody/verify" && method === "GET") {
      verifyCalls += 1;
      return { body: { valid: true, events_checked: 12, first_invalid_event_id: null } };
    }
    return { status: 404, body: { error: "Unmocked API route: " + method + " " + path } };
  });
  await page.goto("/");
  await enterConnectedMode(page);
  await page.getByRole("button", { name: "Cases log" }).click();
  await page.getByRole("button", { name: /Open API Training Investigation, case CASE-001/ }).click();
  await page.getByRole("navigation", { name: "Case workspace sections" }).getByRole("button", { name: "Chain of custody" }).click();
  await expect(page.getByText("Custody hash chain verified")).toBeVisible();
  await expect(page.getByText("12 events checked; no broken link detected.")).toBeVisible();
  await expect(page.getByText("acquired", { exact: false }).first()).toBeVisible();
  await expect(page.getByText("e2e-investigator", { exact: true }).first()).toBeVisible();
  await page.getByText("Inspect hashes and event details").click();
  await expect(page.getByText("b".repeat(64))).toBeVisible();
  await expect(page.getByText(/Read-only custody history/)).toBeVisible();
  expect(custodyCalls).toBeGreaterThanOrEqual(1);
  expect(verifyCalls).toBeGreaterThanOrEqual(1);
});


test("requires persisted evidence, accepted findings, report and acknowledgement before case closure", async ({ page }) => {
  let statusTransition: unknown = null;
  await installApiMock(page, async (path, method, route) => {
    if (path === "/api/health" && method === "GET") return { body: { status: "ok" } };
    if (path === "/api/cases" && method === "GET") return { body: [{ ...TEST_CASE, status: "under_review", evidence_count: 1 }] };
    if (path === "/api/evidence" && method === "GET") return { body: [TEST_EVIDENCE] };
    if (path === "/api/cases/CASE-001/activity" && method === "GET") return { body: [] };
    if (path === "/api/cases/CASE-001/findings" && method === "GET") return { body: {
      case_id: "CASE-001",
      items: [{ finding_id: "FND-001", title: "Reviewed indicator", statement: "A synthetic indicator is present.", status: "accepted", confidence: "moderate", sources: [{ evidence_id: "EVD-001", rationale: "Verified against source." }]}], pagination: { page: 1, per_page: 25, total: 1, pages: 1, has_previous: false, has_next: false },
    } };
    if (path === "/api/cases/CASE-001/reports" && method === "GET") return { body: {
      case_id: "CASE-001",
      items: [{ report_id: "RPT-001", title: "Investigation report", version: 1, created_at: "2026-12-16T10:00:00Z" }],
      pagination: { page: 1, per_page: 25, total: 1, pages: 1, has_previous: false, has_next: false },
    } };
    if (path === "/api/cases/CASE-001/status" && method === "PATCH") {
      statusTransition = route.request().postDataJSON();
      return { body: { ...TEST_CASE, status: "closed", evidence_count: 1 } };
    }
    return { status: 404, body: { error: "Unmocked API route: " + method + " " + path } };
  });
  await page.goto("/");
  await enterConnectedMode(page);
  await page.getByRole("button", { name: "Cases log" }).click();
  await page.getByRole("button", { name: /Open API Training Investigation, case CASE-001/ }).click();
  await expect(page.getByRole("heading", { name: "Closure readiness" })).toBeVisible();
  await expect(page.getByText("At least one evidence item is registered")).toBeVisible();
  await expect(page.getByText("Every finding has an accepted reviewer decision")).toBeVisible();
  await expect(page.getByText("A server-generated report snapshot exists")).toBeVisible();
  const closeButton = page.getByRole("button", { name: "Close case" });
  await expect(closeButton).toBeDisabled();
  await page.getByRole("checkbox", { name: /I have reviewed the source evidence/ }).check();
  await expect(closeButton).toBeEnabled();
  await closeButton.click();
  await expect(page.getByText(/backend accepted the case-closure transition/i)).toBeVisible();
  expect(statusTransition).toEqual({ status: "closed", acknowledged: true });
});


test("submits evidence-scoped agent tasks and reloads persisted task results", async ({ page }) => {
  let agentRuns = 0;
  let taskReads = 0;
  await installApiMock(page, async (path, method, route) => {
    if (path === "/api/health" && method === "GET") return { body: { status: "ok" } };
    if (path === "/api/cases" && method === "GET") return { body: [TEST_CASE] };
    if (path === "/api/evidence" && method === "GET") return { body: [TEST_EVIDENCE] };
    if (path === "/api/cases/CASE-001/activity" && method === "GET") return { body: [] };
    if (path === "/api/agents/tasks" && method === "GET") {
      taskReads += 1;
      return { body: { items: agentRuns ? [{
        task_id: "TASK-001", case_id: "CASE-001", agent_id: "evidence_inventory",
        status: "completed", objective: "Inventory registered evidence",
        created_at: "2026-12-17T08:00:00Z", completed_at: "2026-12-17T08:00:02Z",
        result: { summary: "One evidence item indexed", evidence_refs: ["EVD-001"] },
        provenance: { source: "synthetic-e2e", review_required: true },
      }] : [] } };
    }
    if (path === "/api/agents/run" && method === "POST") {
      agentRuns += 1;
      expect(route.request().postDataJSON()).toEqual({
        case_id: "CASE-001",
        agent_id: "evidence_inventory",
        objective: "Inventory registered evidence",
      });
      return { body: { task_id: "TASK-001", status: "queued" } };
    }
    return { status: 404, body: { error: "Unmocked API route: " + method + " " + path } };
  });
  await page.goto("/");
  await enterConnectedMode(page);
  await page.getByRole("button", { name: "Cases log" }).click();
  await page.getByRole("button", { name: /Open API Training Investigation, case CASE-001/ }).click();
  await page.getByRole("navigation", { name: "Case workspace sections" }).getByRole("button", { name: "AI operations" }).click();
  await page.getByRole("combobox", { name: "Agent task" }).selectOption("evidence_inventory");
  await page.getByRole("textbox", { name: "Task objective" }).fill("Inventory registered evidence");
  await page.getByRole("button", { name: "Run agent task" }).click();
  await expect(page.getByText(/Agent request submitted/)).toBeVisible();
  await expect(page.getByText(/evidence_inventory · completed/)).toBeVisible();
  await page.getByText("Inspect persisted task result and provenance").click();
  await expect(page.getByText(/One evidence item indexed/)).toBeVisible();
  await expect(page.getByText(/review_required/)).toBeVisible();
  expect(agentRuns).toBe(1);
  expect(taskReads).toBeGreaterThanOrEqual(2);
});


test("maps real cited agent observations into artifact-linked finding drafts", async ({ page }) => {
  let submittedSources: Array<{evidence_id:string;artifact_id?:number;rationale:string}> = [];
  await installApiMock(page, async (path, method, route) => {
    if (path === "/api/health" && method === "GET") return { body: { status: "ok" } };
    if (path === "/api/cases" && method === "GET") return { body: [TEST_CASE] };
    if (path === "/api/evidence" && method === "GET") return { body: [TEST_EVIDENCE] };
    if (path === "/api/cases/CASE-001/activity" && method === "GET") return { body: [] };
    if (path === "/api/agents/tasks" && method === "GET") return { body: { items: [{
      task_id: "TASK-SUGGESTION-001", agent_id: "llm_synthesis", status: "completed",
      objective: "Review cited synthetic evidence",
      result: { observations: [{
        claim: "A synthetic marker was recorded in the acquired source.",
        classification: "observation",
        source_refs: ["EVD-001", "17"],
        artifact_id: 17,
        confidence: "moderate",
        requires_human_review: true,
      }] },
      provenance: { source: "synthetic-e2e" },
    }] } };
    if (path === "/api/cases/CASE-001/findings" && method === "GET") return { body: { case_id: "CASE-001", items: [], pagination: { page: 1, per_page: 25, total: 0, pages: 1, has_previous: false, has_next: false } } };
    if (path === "/api/cases/CASE-001/findings" && method === "POST") {
      const body = route.request().postDataJSON() as {sources:Array<{evidence_id:string;artifact_id?:number;rationale:string}>};
      submittedSources = body.sources;
      return {status:201,body:{finding_id:"FND-AGENT-001",case_id:"CASE-001",title:"Agent observation",statement:"A synthetic marker was recorded in the acquired source.",status:"draft",confidence:"moderate",sources:body.sources,reviews:[]}};
    }
    return { status: 404, body: { error: "Unmocked API route: " + method + " " + path } };
  });
  await page.goto("/");
  await enterConnectedMode(page);
  await page.getByRole("button", { name: "Cases log" }).click();
  await page.getByRole("button", { name: /Open API Training Investigation, case CASE-001/ }).click();
  await page.getByRole("navigation", { name: "Case workspace sections" }).getByRole("button", { name: "AI operations" }).click();
  await page.getByRole("button", { name: "Prepare source-linked finding draft" }).click();
  await expect(page.getByRole("heading", { name: "Investigator findings" })).toBeVisible();
  await expect(page.getByRole("textbox", { name: "Statement" })).toHaveValue("A synthetic marker was recorded in the acquired source.");
  await expect(page.getByRole("combobox", { name: "Source evidence" })).toHaveValue("EVD-001");
  await expect(page.getByRole("textbox", { name: "Source rationale" })).toHaveValue(/TASK-SUGGESTION-001/);
  await page.getByRole("button", { name: "Save source-linked finding draft" }).click();
  await expect(page.getByText("Source-linked finding draft saved and reloaded from the backend. It has not been approved.")).toBeVisible();
  expect(submittedSources).toHaveLength(1);
  expect(submittedSources[0].evidence_id).toBe("EVD-001");
  expect(submittedSources[0].artifact_id).toBe(17);
  expect(submittedSources[0].rationale).toContain("TASK-SUGGESTION-001");
});


test("keeps the evidence acquisition dialog keyboard-contained and restores focus when dismissed", async ({ page }) => {
  await installApiMock(page, async (path, method) => {
    if (path === "/api/health" && method === "GET") return { body: { status: "ok" } };
    if (path === "/api/cases" && method === "GET") return { body: [TEST_CASE] };
    if (path === "/api/evidence" && method === "GET") return { body: [] };
    if (path === "/api/cases/CASE-001/activity" && method === "GET") return { body: [] };
    return { status: 404, body: { error: "Unmocked API route: " + method + " " + path } };
  });
  await page.goto("/");
  await enterConnectedMode(page);
  await page.getByRole("button", { name: "Cases log" }).click();
  await page.getByRole("button", { name: /Open API Training Investigation, case CASE-001/ }).click();
  await page.getByRole("navigation", { name: "Case workspace sections" }).getByRole("button", { name: "Evidence" }).click();

  const opener = page.getByRole("button", { name: "Upload evidence" });
  await opener.click();
  const dialog = page.getByRole("dialog", { name: "Upload evidence" });
  await expect(dialog).toBeVisible();
  const close = dialog.getByRole("button", { name: "Close" });
  await expect(close).toBeFocused();

  await page.keyboard.press("Tab");
  await expect(dialog.getByLabel("Evidence classification")).toBeFocused();
  await page.keyboard.press("Shift+Tab");
  await expect(close).toBeFocused();
  await page.keyboard.press("Escape");
  await expect(dialog).toBeHidden();
  await expect(opener).toBeFocused();
});


test("keeps the authenticated investigator workspace usable at mobile, tablet and desktop widths with keyboard-accessible navigation", async ({ page }) => {
  await installApiMock(page, async (path, method) => {
    if (path === "/api/health" && method === "GET") return { body: { status: "ok" } };
    if (path === "/api/cases" && method === "GET") return { body: [TEST_CASE] };
    if (path === "/api/evidence" && method === "GET") return { body: [] };
    if (path === "/api/cases/CASE-001/activity" && method === "GET") return { body: [] };
    return { status: 404, body: { error: "Unmocked API route: " + method + " " + path } };
  });
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/");
  await enterConnectedMode(page);
  await expect(page.getByRole("main")).toBeVisible();

  for (const viewport of [
    { width: 390, height: 844 },
    { width: 768, height: 1024 },
    { width: 1280, height: 900 },
  ]) {
    await page.setViewportSize(viewport);
    await expect.poll(() => page.evaluate(() => ({
      viewport: document.documentElement.clientWidth,
      document: document.documentElement.scrollWidth,
      body: document.body.scrollWidth,
    }))).toMatchObject({
      viewport: viewport.width,
      document: viewport.width,
      body: viewport.width,
    });
  }

  await page.setViewportSize({ width: 390, height: 844 });
  await expect(page.getByRole("main")).toBeVisible();
  const openNavigation = page.getByRole("button", { name: "Open navigation" });
  await expect(openNavigation).toBeVisible();
  await openNavigation.focus();
  await page.keyboard.press("Enter");
  const navigation = page.getByRole("navigation", { name: "Main navigation" });
  await expect(navigation).toBeVisible();
  const closeNavigation = page.locator("#main-sidebar").getByRole("button", { name: "Close navigation" });
  await expect(closeNavigation).toBeVisible();
  await closeNavigation.focus();
  await page.keyboard.press("Enter");
  await expect(navigation).toBeHidden();
  await expect(openNavigation).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(closeNavigation).toBeFocused();
  await page.keyboard.press("Escape");
  await expect(navigation).toBeHidden();
  await expect(openNavigation).toBeFocused();
});


test("supports reduced-motion, forced-colors and 200 percent zoom without layout overflow", async ({ page }) => {
  await page.emulateMedia({ reducedMotion: "reduce", forcedColors: "active" });
  await installApiMock(page, async (path, method) => {
    if (path === "/api/health" && method === "GET") return { body: { status: "ok" } };
    if (path === "/api/cases" && method === "GET") return { body: [TEST_CASE] };
    if (path === "/api/evidence" && method === "GET") return { body: [TEST_EVIDENCE] };
    return { status: 404, body: { error: "Unmocked API route: " + method + " " + path } };
  });
  await enterConnectedMode(page);
  await expect(page.getByRole("main")).toBeVisible();
  await page.setViewportSize({ width: 1280, height: 900 });
  await page.evaluate(() => { document.documentElement.style.zoom = "2"; });
  await expect.poll(() => page.evaluate(() => ({
    viewport: window.innerWidth,
    document: document.documentElement.scrollWidth,
  }))).toMatchObject({ viewport: 1280 });
  await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth))
    .toBeLessThanOrEqual(1280);
  const focusable = page.locator("button:visible, a:visible, input:visible").first();
  await focusable.focus();
  await expect(focusable).toBeFocused();
  await expect(focusable).toHaveCSS("outline-style", "solid");
});

test("shows source-linked timeline conflict analysis and normalized cross-evidence correlations", async ({ page }) => {
  let timelineAnalysisCalls = 0;
  let correlationCalls = 0;
  await installApiMock(page, async (path, method) => {
    if (path === "/api/health" && method === "GET") return { body: { status: "ok" } };
    if (path === "/api/cases" && method === "GET") return { body: [TEST_CASE] };
    if (path === "/api/evidence" && method === "GET") return { body: [TEST_EVIDENCE] };
    if (path === "/api/cases/CASE-001/activity" && method === "GET") return { body: [] };
    if (path === "/api/timeline" && method === "GET") return { body: {
      case_id: "CASE-001", timezone: "UTC", count: 1,
      pagination: { page: 1, per_page: 100, total: 1, pages: 1, has_previous: false, has_next: false },
      events: [{
        timestamp: "2026-12-16T08:15:30.000000Z", description: "Synthetic authentication event",
        evidence_ref: "EVD-001", source_file: "synthetic-test-evidence.txt", line_no: 17,
        run_id: "RUN-001", evidence_sha256: TEST_EVIDENCE.sha256,
        assumptions: { timezone_assumed: true }, format: "iso8601",
      }],
    } };
    if (path === "/api/timeline/analysis" && method === "GET") {
      timelineAnalysisCalls += 1;
      return { body: {
        case_id: "CASE-001", event_count: 2, assumption_count: 1,
        timestamp_collisions: [{
          event_id: "TIME-ABC123", timestamp: "2026-12-16T08:15:30Z",
          status: "requires_review", evidence_refs: ["EVD-001", "EVD-002"],
          occurrences: [
            { evidence_id: "EVD-001", source_file: "source-a.log", description: "login accepted", run_id: "RUN-001", evidence_sha256: TEST_EVIDENCE.sha256, line_no: 17 },
            { evidence_id: "EVD-002", source_file: "source-b.log", description: "service stopped", run_id: "RUN-002", evidence_sha256: "b".repeat(64), line_no: 29 },
          ],
          limitations: ["Different descriptions at the same timestamp are a review lead, not proof."],
        }],
        limitations: ["Only latest completed runs from active evidence are considered."],
      } };
    }
    if (path === "/api/graph" && method === "GET") return { body: {
      case_id: "CASE-001", nodes: [
        { id: "EVD-001", type: "evidence", label: "source-a.log" },
        { id: "IND:ipv6:2001:db8::1", type: "indicator", indicator_type: "ipv6", label: "2001:db8::1", shared: true },
      ], edges: [{ source: "EVD-001", target: "IND:ipv6:2001:db8::1", relation: "contains", run_id: "RUN-001", count: 1 }],
    } };
    if (path === "/api/correlation" && method === "GET") {
      correlationCalls += 1;
      return { body: { case_id: "CASE-001", count: 1, findings: [{
        finding_id: "CORR-1234", type: "cross_evidence_indicator",
        description: "ipv6 '2001:db8::1' appears in 2 evidence items",
        evidence_refs: ["EVD-001", "EVD-002"],
        method: "validated_normalized_indicator_match", confidence: null, status: "requires_review",
        limitations: ["A shared indicator does not prove attribution or a relationship."],
        details: { indicator_type: "ipv6", normalized_value: "2001:db8::1",
          original_values: ["2001:0db8:0:0:0:0:0:1", "2001:db8::1"],
          occurrences: [{ evidence_id: "EVD-001", run_id: "RUN-001", original_value: "2001:0db8:0:0:0:0:0:1" }, { evidence_id: "EVD-002", run_id: "RUN-002", original_value: "2001:db8::1" }] },
      }] } };
    }
    return { status: 404, body: { error: "Unmocked API route: " + method + " " + path } };
  });
  await page.goto("/");
  await enterConnectedMode(page);
  await page.getByRole("button", { name: "Cases log" }).click();
  await page.getByRole("button", { name: /Open API Training Investigation, case CASE-001/ }).click();

  await page.getByRole("navigation", { name: "Case workspace sections" }).getByRole("button", { name: "Timeline" }).click();
  await expect(page.getByRole("heading", { name: "Timestamp conflict review" })).toBeVisible();
  await expect(page.getByText("TIME-ABC123")).toBeVisible();
  await expect(page.getByText(/source-a.log/)).toBeVisible();
  await expect(page.getByText(/RUN-002/)).toBeVisible();
  await page.getByText("Review limitations").click();
  await expect(page.getByText(/not proof/)).toBeVisible();

  await page.getByRole("navigation", { name: "Case workspace sections" }).getByRole("button", { name: "Intelligence graph" }).click();
  await expect(page.getByRole("heading", { name: "Cross-evidence correlations" })).toBeVisible();
  await expect(page.getByText("ipv6: 2001:db8::1")).toBeVisible();
  await expect(page.getByText(/EVD-001 · EVD-002/)).toBeVisible();
  await expect(page.getByText(/Original observations:/)).toBeVisible();
  expect(timelineAnalysisCalls).toBeGreaterThanOrEqual(1);
  expect(correlationCalls).toBeGreaterThanOrEqual(1);
});


test("paginates persisted findings through the connected workspace", async ({ page }) => {
  const allFindings = Array.from({ length: 26 }, (_, index) => ({
    finding_id: "FND-" + String(index + 1).padStart(4, "0"),
    title: "Synthetic finding " + (index + 1),
    statement: "A synthetic observation used only to verify finding pagination.",
    status: "accepted",
    confidence: "undetermined",
    sources: [{ evidence_id: "EVD-001", rationale: "Synthetic test fixture." }],
  }));
  const requestedPages: number[] = [];
  await installApiMock(page, async (path, method, route) => {
    if (path === "/api/health" && method === "GET") return { body: { status: "ok" } };
    if (path === "/api/cases" && method === "GET") return { body: [TEST_CASE] };
    if (path === "/api/evidence" && method === "GET") return { body: [TEST_EVIDENCE] };
    if (path === "/api/cases/CASE-001/activity" && method === "GET") return { body: [] };
    if (path === "/api/cases/CASE-001/findings" && method === "GET") {
      const url = new URL(route.request().url());
      const pageNumber = Number(url.searchParams.get("page") || "1");
      const perPage = Number(url.searchParams.get("per_page") || "25");
      requestedPages.push(pageNumber);
      const start = (pageNumber - 1) * perPage;
      return { body: {
        case_id: "CASE-001",
        items: allFindings.slice(start, start + perPage),
        pagination: { page: pageNumber, per_page: perPage, total: allFindings.length, pages: 2, has_previous: pageNumber > 1, has_next: pageNumber < 2 },
      } };
    }
    return { status: 404, body: { error: "Unmocked API route: " + method + " " + path } };
  });
  await page.goto("/");
  await enterConnectedMode(page);
  await page.getByRole("button", { name: "Cases log" }).click();
  await page.getByRole("button", { name: /Open API Training Investigation, case CASE-001/ }).click();
  await page.getByRole("navigation", { name: "Case workspace sections" }).getByRole("button", { name: "Findings" }).click();

  await expect(page.getByText("Showing page 1 of 2 · 26 findings")).toBeVisible();
  await expect(page.getByText("Synthetic finding 1", { exact: true })).toBeVisible();
  await expect(page.getByText("Synthetic finding 26", { exact: true })).toHaveCount(0);
  await page.getByRole("button", { name: "Next findings" }).click();
  await expect(page.getByText("Showing page 2 of 2 · 26 findings")).toBeVisible();
  await expect(page.getByText("Synthetic finding 26", { exact: true })).toBeVisible();
  await expect(page.getByRole("button", { name: "Next findings" })).toBeDisabled();
  expect(requestedPages).toContain(2);
});
