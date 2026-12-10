export type Browser = "chromium" | "firefox" | "webkit";
export type RunStatus = "running" | "passed" | "failed" | "interrupted";
export type Outcome = "passed" | "warning" | "failed" | "error" | "skipped";
export type RunKind = "tests" | "site" | "scenario";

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
  max_pages?: number;
  scenario_id?: string;
  scenario_name?: string;
}

export interface ScenarioStep {
  action: string;
  target: string;
  value: string;
  secret?: boolean;
}

export interface Scenario {
  id?: string;
  name: string;
  start_url: string;
  steps: ScenarioStep[];
  updated_at?: string;
}

export interface ScenarioAction {
  id: string;
  label: string;
  target: string | null;
  value: string | null;
  hint: string;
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
  page?: string;
  marker?: number;
}

export interface MarkedShot {
  page: string;
  path: string;
}

export interface CheckExtra {
  summary?: string;
  check_id?: string;
  score?: number | null;
  description?: string;
  findings?: Finding[];
  pages_checked?: number;
  marked?: MarkedShot[];
  pages?: PageSummary[];
}

export interface PageSummary {
  url: string;
  path: string;
  status: number;
  score: number | null;
  errors: number;
  warnings: number;
  error: string;
}

export interface RunDetail extends RunMeta {
  results: TestResult[];
  log: string;
  comparison?: Comparison | null;
}

export interface ComparedProblem {
  check_id: string;
  check: string;
  level: FindingLevel;
  title: string;
  page: string;
  detail: string;
}

/** Aynı adrese yapılmış bir önceki site kontrolüyle karşılaştırma. */
export interface Comparison {
  previous_id: string;
  previous_started_at: string;
  compared_checks: number;
  score_before: number | null;
  score_after: number | null;
  fixed_count: number;
  new_count: number;
  still_count?: number;
  fixed: ComparedProblem[];
  new: ComparedProblem[];
  checks: { check_id: string; name: string; before: number; after: number }[];
  visual?: VisualDiff | null;
}

export interface VisualDiff {
  before: string;
  after: string;
  diff: string;
  changed_pct: number;
  significant: boolean;
  size_before: [number, number];
  size_after: [number, number];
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
  max_pages?: number;
}

export interface ScheduleRequest extends SiteRunRequest {
  name: string;
  frequency: "daily" | "weekly";
  time: string;
  weekday: string;
  pdf: boolean;
}

export interface Schedule extends ScheduleRequest {
  id: string;
  description: string;
  created_at: string;
  last_run_id?: string;
  last_run_at?: string;
}
