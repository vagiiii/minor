import { defineConfig } from "@playwright/test";

const isCI = Boolean(
  (globalThis as typeof globalThis & { process?: { env?: { CI?: string } } }).process?.env?.CI,
);

const webServers = [
  {
    command: "VITE_TRACE_DF_API_URL=http://localhost:5000 npm run dev -- --host 127.0.0.1 --port 5173 --strictPort",
    url: "http://127.0.0.1:5173",
    reuseExistingServer: !isCI,
    timeout: 120_000,
  },
  ...(isCI ? [{
    command: "cd .. && export PYTHONPATH=.. && export TRACEDF_DATA=$RUNNER_TEMP/trace-df-e2e-data && export TRACEDF_CORS_ORIGIN=http://127.0.0.1:5173 && python -c \"from minor import create_app; from minor.processing_worker import run_worker; run_worker(create_app(), poll_seconds=1)\" > $RUNNER_TEMP/trace-df-worker.log 2>&1 & worker_pid=$!; sleep 1; kill -0 $worker_pid || { cat $RUNNER_TEMP/trace-df-worker.log; exit 1; }; cd .. && export PYTHONPATH=.. && export TRACEDF_DATA=$RUNNER_TEMP/trace-df-e2e-data && export TRACEDF_CORS_ORIGIN=http://127.0.0.1:5173 && python -c \"from minor import create_app; app=create_app(); app.run(host='127.0.0.1', port=5000)\"",
    url: "http://127.0.0.1:5000/api/health",
    reuseExistingServer: false,
    timeout: 120_000,
  }] : []),
];

export default defineConfig({
  testDir: "./e2e",
  fullyParallel: false,
  forbidOnly: true,
  retries: isCI ? 1 : 0,
  workers: 1,
  reporter: "list",
  timeout: 45_000,
  expect: { timeout: 10_000 },
  outputDir: "test-results",
  use: {
    baseURL: "http://127.0.0.1:5173",
    browserName: "chromium",
    viewport: { width: 1440, height: 960 },
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
  },
  webServer: webServers,
});
