export type Browser = "chromium" | "firefox" | "webkit";
export type RunStatus = "running" | "passed" | "failed" | "interrupted";
export type Outcome = "passed" | "failed" | "error" | "skipped";

export interface TestItem {
  id: string;
  module: string;
  name: string;
}

export interface RunSummary {
  total?: number;
  passed?: number;
  failed?: number;
  error?: number;
  skipped?: number;
}

export interface RunMeta {
  id: string;
  status: RunStatus;
  browser: Browser;
  target_url: string | null;
  headed: boolean;
  tests: string[];
  started_at: string;
  finished_at: string | null;
  exit_code: number | null;
  summary: RunSummary;
}

export interface TestResult {
  nodeid: string;
  name: string;
  module: string;
  outcome: Outcome;
  duration: number;
  error: string;
  screenshot: string;
  url: string;
}

export interface RunDetail extends RunMeta {
  results: TestResult[];
  log: string;
}

export interface RunRequest {
  tests: string[];
  browser: Browser;
  target_url: string | null;
  headed: boolean;
}
