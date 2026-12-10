export type Browser = "chromium" | "firefox" | "webkit";
export type RunStatus = "running" | "passed" | "failed" | "interrupted";
export type Outcome = "passed" | "warning" | "failed" | "error" | "skipped";
export type RunKind = "tests" | "site";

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
  warning?: number;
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
  kind?: RunKind;
  checks?: string[];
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
  extra?: CheckExtra;
}

export type FindingLevel = "ok" | "info" | "warning" | "error";

/** Site kontrolünün tek bir bulgusu: ne bulundu, kanıtı, neden önemli, nasıl düzeltilir. */
export interface Finding {
  level: FindingLevel;
  title: string;
  detail: string;
  why: string;
  fix: string;
}

export interface CheckExtra {
  summary?: string;
  check_id?: string;
  score?: number | null;
  description?: string;
  findings?: Finding[];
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

export interface CheckParam {
  name: string;
  label: string;
  placeholder: string;
  required: boolean;
  max_length: number;
}

export interface CheckDef {
  id: string;
  title: string;
  category: string;
  description: string;
  params: CheckParam[];
}

export interface SiteRunRequest {
  url: string;
  checks: string[];
  params: Record<string, Record<string, string>>;
  browser: Browser;
  headed: boolean;
}
