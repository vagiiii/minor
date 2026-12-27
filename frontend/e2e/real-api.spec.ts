import { expect, test } from "@playwright/test";

test("real Flask vertical slice: password login, case, evidence, integrity, processing and provenance", async ({ page }) => {
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.goto("/");

  await page.getByLabel("Investigator ID").fill("trace-e2e");
  await page.getByLabel("Password").fill("TraceDf-E2E-Password-2026!");
  await page.getByRole("button", { name: /Sign in securely/ }).click();

  await expect(page.getByRole("button", { name: "Cases log", exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Cases log", exact: true }).click();
  await page.getByRole("button", { name: "New case" }).click();
  await page.getByLabel("Case title").fill("Real Flask Acceptance Case");
  await page.getByLabel("Investigation category").selectOption({ label: "Endpoint investigation" });
  await page.getByRole("button", { name: "Create on server" }).click();

  await expect(page).toHaveURL(/\/cases\/CASE-\d+\/overview$/);
  const caseId = new URL(page.url()).pathname.split("/")[2];
  await expect(page.getByRole("heading", { name: /Real Flask Acceptance Case/ })).toBeVisible();

  const caseNavigation = page.getByRole("navigation", { name: "Case workspace sections" });
  await caseNavigation.getByRole("button", { name: "Evidence" }).click();
  await page.getByRole("button", { name: "Upload evidence" }).click();
  const evidenceBytes = Buffer.from("TRACE-DF SYNTHETIC\\nObserved indicator: 198.51.100.42\\nTimestamp: 2026-12-17T08:00:00Z\\n");
  await page.locator("#evidence-api-file").setInputFiles({
    name: "synthetic-real-api-evidence.txt",
    mimeType: "text/plain",
    buffer: evidenceBytes,
  });
  await page.getByRole("button", { name: "Upload to Flask" }).click();
  await expect(page.getByText(/was preserved and automatically queued for full forensic examination/)).toBeVisible();
  await expect(page.getByText("synthetic-real-api-evidence.txt")).toBeVisible();

  await page.getByRole("button", { name: "Verify integrity" }).click();
  await expect(page.getByText(/LAST CHECK: VERIFIED/)).toBeVisible();

  // The comparison-copy path is distinct from stored-original verification.
  // Identical bytes must match; changed bytes must mismatch without replacing
  // or retaining the acquired original.
  const comparisonInput = page.locator('label[aria-label^="Upload comparison copy for"] input[type="file"]');
  await expect(comparisonInput).toHaveCount(1);
  await comparisonInput.setInputFiles({
    name: "same-evidence-comparison.txt",
    mimeType: "text/plain",
    buffer: evidenceBytes,
  });
  await expect(page.getByText(/COMPARISON COPY: MATCH/)).toBeVisible();

  await comparisonInput.setInputFiles({
    name: "modified-evidence-comparison.txt",
    mimeType: "text/plain",
    buffer: Buffer.from("TRACE-DF MODIFIED COPY\\n"),
  });
  await expect(page.getByText(/COMPARISON COPY: MISMATCH/)).toBeVisible();

  await caseNavigation.getByRole("button", { name: "Forensic analysis" }).click();
  await expect(page.getByLabel("Evidence to process")).toBeVisible();
  await expect(page.getByText(/Automatic forensic processing completed/)).toBeVisible({ timeout: 180_000 });
  await expect(page.getByText("198.51.100.42", { exact: true })).toBeVisible({ timeout: 25_000 });

});

test("login form remains keyboard operable and responsive at mobile width", async ({ page }) => {
  await page.setViewportSize({ width: 360, height: 800 });
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "Welcome back." })).toBeVisible();

  await page.keyboard.press("Tab");
  await expect(page.getByLabel("Investigator ID")).toBeFocused();
  await page.keyboard.press("Tab");
  await expect(page.getByLabel("Password")).toBeFocused();
  // The submit button is intentionally disabled until credentials are entered.
  await page.getByLabel("Investigator ID").fill("synthetic-investigator");
  await page.getByLabel("Password").fill("synthetic-password-for-keyboard-check");
  await page.keyboard.press("Tab");
  await expect(page.getByRole("button", { name: /Sign in securely/ })).toBeFocused();

  const dimensions = await page.evaluate(() => ({
    viewport: document.documentElement.clientWidth,
    content: document.documentElement.scrollWidth,
  }));
  expect(dimensions.content).toBeLessThanOrEqual(dimensions.viewport);
  await expect(page.getByLabel("Investigator ID")).toHaveAccessibleName("Investigator ID");
  await expect(page.getByLabel("Password")).toHaveAccessibleName("Password");
});


test("real Flask reviewer acceptance: source-linked finding, review decision and report exports", async ({ request }) => {
  const api = "http://127.0.0.1:5000";
  const login = async (username: string, password: string) => {
    const response = await request.post(api + "/api/auth/login", { data: { username, password } });
    expect(response.status(), "password login for " + username).toBe(200);
    const payload = await response.json();
    expect(payload.access_token).toBeTruthy();
    return payload.access_token as string;
  };

  const investigatorToken = await login("trace-e2e-admin", "TraceDf-Admin-Password-2026!");
  const reviewerToken = await login("trace-e2e-reviewer", "TraceDf-Reviewer-Password-2026!");
  const investigatorHeaders = { Authorization: "Bearer " + investigatorToken };
  const reviewerHeaders = { Authorization: "Bearer " + reviewerToken };

  const createdCase = await request.post(api + "/api/cases", {
    headers: investigatorHeaders,
    data: { title: "Reviewer Integrated Acceptance", description: "Synthetic reviewer acceptance fixture." },
  });
  expect(createdCase.status()).toBe(201);
  const caseId = (await createdCase.json()).case_id as string;

  const deniedBeforeAssignment = await request.get(api + "/api/cases/" + caseId, {
    headers: reviewerHeaders,
  });
  expect(deniedBeforeAssignment.status()).toBe(404);

  const assigned = await request.post(api + "/api/cases/" + caseId + "/members", {
    headers: investigatorHeaders,
    data: { username: "trace-e2e-reviewer" },
  });
  expect(assigned.status()).toBe(201);

  const upload = await request.post(api + "/api/evidence/upload", {
    headers: investigatorHeaders,
    multipart: {
      case_id: caseId,
      file: {
        name: "reviewer-synthetic-evidence.txt",
        mimeType: "text/plain",
        buffer: Buffer.from("TRACE-DF SYNTHETIC REVIEW FIXTURE\\nIndicator: 198.51.100.23\\n"),
      },
    },
  });
  expect(upload.status()).toBe(201);
  const evidenceId = (await upload.json()).evidence_id as string;

  const finding = await request.post(api + "/api/cases/" + caseId + "/findings", {
    headers: investigatorHeaders,
    data: {
      title: "Synthetic indicator observation",
      statement: "The training fixture contains the reserved documentation address 198.51.100.23.",
      confidence: "moderate",
      limitations: ["Synthetic fixture only; no attribution is inferred."],
      sources: [{
        evidence_id: evidenceId,
        rationale: "Direct observation in the uploaded synthetic training fixture.",
      }],
    },
  });
  expect(finding.status()).toBe(201);
  const findingId = (await finding.json()).finding_id as string;

  const submitted = await request.post(api + "/api/findings/" + findingId + "/submit", {
    headers: investigatorHeaders,
  });
  expect(submitted.status()).toBe(200);

  const review = await request.post(api + "/api/findings/" + findingId + "/review", {
    headers: reviewerHeaders,
    data: {
      decision: "accepted",
      note: "Synthetic evidence source and stated limitation checked in integrated acceptance.",
    },
  });
  expect(review.status()).toBe(200);
  expect((await review.json()).status).toBe("accepted");

  const report = await request.post(api + "/api/cases/" + caseId + "/reports", {
    headers: investigatorHeaders,
    data: { title: "Synthetic reviewer acceptance report" },
  });
  expect(report.status()).toBe(201);
  const reportId = (await report.json()).report_id as string;

  for (const format of ["md", "json", "pdf", "docx"]) {
    const exported = await request.get(api + "/api/reports/" + reportId + "/export." + format, {
      headers: investigatorHeaders,
    });
    expect(exported.status(), "report export " + format).toBe(200);
    const body = await exported.body();
    expect(body.byteLength, "report export " + format + " must not be empty").toBeGreaterThan(0);
    const headers = exported.headers();
    expect(headers["content-disposition"]).toContain("attachment;");
    expect(headers["content-disposition"]).toContain(reportId + "." + format);
    expect(headers["x-content-type-options"]).toBe("nosniff");
    if (format === "md") {
      expect(headers["content-type"]).toContain("text/markdown");
      expect(body.toString("utf8")).toContain("Synthetic reviewer acceptance report");
      expect(body.toString("utf8")).toContain(evidenceId);
    } else if (format === "json") {
      expect(headers["content-type"]).toContain("application/json");
      const payload = JSON.parse(body.toString("utf8"));
      expect(payload.report_id).toBe(reportId);
      expect(payload.case_id).toBe(caseId);
    } else if (format === "pdf") {
      expect(headers["content-type"]).toContain("application/pdf");
      expect(body.subarray(0, 5).toString("ascii")).toBe("%PDF-");
    } else if (format === "docx") {
      expect(headers["content-type"]).toContain("application/vnd.openxmlformats-officedocument.wordprocessingml.document");
      expect(body.subarray(0, 2).toString("ascii")).toBe("PK");
    }
  }

  const reviewerReport = await request.get(api + "/api/reports/" + reportId, {
    headers: reviewerHeaders,
  });
  expect(reviewerReport.status()).toBe(200);
  const reviewerReportPayload = await reviewerReport.json();
  expect(reviewerReportPayload.report_id).toBe(reportId);
  expect(reviewerReportPayload.case_id).toBe(caseId);
});
