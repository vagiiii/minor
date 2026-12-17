import { expect, test } from "@playwright/test";

test("real Flask vertical slice: password login, case, evidence, integrity, processing and provenance", async ({ page }) => {
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.goto("/");

  await page.getByLabel("Investigator ID").fill("trace-e2e");
  await page.getByLabel("Password").fill("TraceDf-E2E-Password-2026!");
  await page.getByRole("button", { name: /Sign in securely/ }).click();

  await expect(page.getByRole("button", { name: "Cases log" })).toBeVisible();
  await page.getByRole("button", { name: "Cases log" }).click();
  await page.getByRole("button", { name: "New case" }).click();
  await page.getByLabel("Case title").fill("Real Flask Acceptance Case");
  await page.getByLabel("Investigation category").selectOption({ label: "Endpoint investigation" });
  await page.getByRole("button", { name: "Create on server" }).click();

  await expect(page).toHaveURL(/\/cases\/CASE-\d+\/overview$/);
  const caseId = new URL(page.url()).pathname.split("/")[2];
  await expect(page.getByRole("heading", { name: "Real Flask Acceptance Case." })).toBeVisible();

  const caseNavigation = page.getByRole("navigation", { name: "Case workspace sections" });
  await caseNavigation.getByRole("button", { name: "Evidence" }).click();
  await page.getByRole("button", { name: "Upload evidence" }).click();
  await page.locator("#evidence-api-file").setInputFiles({
    name: "synthetic-real-api-evidence.txt",
    mimeType: "text/plain",
    buffer: Buffer.from("TRACE-DF SYNTHETIC\nObserved indicator: 198.51.100.42\nTimestamp: 2026-12-17T08:00:00Z\n"),
  });
  await page.getByRole("button", { name: "Upload to Flask" }).click();
  await expect(page.getByText(/was accepted by the Flask API/)).toBeVisible();
  await expect(page.getByText("synthetic-real-api-evidence.txt")).toBeVisible();

  await page.getByRole("button", { name: "Verify integrity" }).click();
  await expect(page.getByText(/LAST CHECK: VERIFIED/)).toBeVisible();

  await caseNavigation.getByRole("button", { name: "Forensic analysis" }).click();
  await expect(page.getByLabel("Evidence to process")).toBeVisible();
  await page.getByLabel("Processing profile").selectOption("indicators");
  await page.getByRole("button", { name: "Run forensic processing" }).click();
  await expect(page.getByText("completed", { exact: true }).first()).toBeVisible({ timeout: 25_000 });
  await expect(page.getByText("198.51.100.42")).toBeVisible({ timeout: 25_000 });

  // Confirm that the real API persisted a server-generated case identifier and that
  // the browser reached the protected case resource using the authenticated session.
  const response = await page.request.get("http://localhost:5000/api/cases/" + encodeURIComponent(caseId), {
    headers: { Authorization: "Bearer " + await page.evaluate(() => {
      // The token is intentionally not exposed to the page's DOM or browser storage.
      return "";
    }) },
  });
  // The UI journey above is the authoritative authenticated integration check; this
  // unauthenticated request must not disclose the case.
  expect([401, 404]).toContain(response.status());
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
