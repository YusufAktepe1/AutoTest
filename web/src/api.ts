import type {
  Browser, CheckDef, RunDetail, RunMeta, RunRequest, Scenario, ScenarioAction, Schedule, ScheduleRequest,
  SiteRunRequest, TestItem,
} from "./types";

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(path, {
    headers: { "Content-Type": "application/json" },
    ...init,
  });
  if (res.status === 204) return undefined as T;
  if (!res.ok) {
    let message = `${res.status} ${res.statusText}`;
    try {
      const body = await res.json();
      if (typeof body.detail === "string") message = body.detail;
      else if (Array.isArray(body.detail)) message = body.detail.map((d: { msg: string }) => d.msg.replace(/^Value error, /, "")).join(" ");
    } catch {
      /* gövde JSON değil */
    }
    throw new Error(message);
  }
  return res.json() as Promise<T>;
}

export const api = {
  tests: (refresh = false) =>
    request<{ tests: TestItem[] }>(`/api/tests${refresh ? "?refresh=true" : ""}`).then((r) => r.tests),
  runs: () => request<{ runs: RunMeta[]; active: string | null }>("/api/runs"),
  run: (id: string) => request<RunDetail>(`/api/runs/${encodeURIComponent(id)}`),
  start: (body: RunRequest) => request<RunMeta>("/api/runs", { method: "POST", body: JSON.stringify(body) }),
  checks: () => request<{ checks: CheckDef[] }>("/api/checks").then((r) => r.checks),
  startSite: (body: SiteRunRequest) =>
    request<RunMeta>("/api/site-runs", { method: "POST", body: JSON.stringify(body) }),
  schedules: () => request<{ schedules: Schedule[]; weekdays: Record<string, string> }>("/api/schedules"),
  createSchedule: (body: ScheduleRequest) =>
    request<Schedule>("/api/schedules", { method: "POST", body: JSON.stringify(body) }),
  deleteSchedule: (id: string) => request<void>(`/api/schedules/${id}`, { method: "DELETE" }),
  runSchedule: (id: string) => request<RunMeta>(`/api/schedules/${id}/run`, { method: "POST" }),
  scenarioActions: () => request<{ actions: ScenarioAction[]; keys: string[]; max_steps: number }>("/api/scenario-actions"),
  scenarios: () => request<{ scenarios: Scenario[] }>("/api/scenarios").then((r) => r.scenarios),
  saveScenario: (s: Scenario) =>
    s.id
      ? request<Scenario>(`/api/scenarios/${s.id}`, { method: "PUT", body: JSON.stringify(s) })
      : request<Scenario>("/api/scenarios", { method: "POST", body: JSON.stringify(s) }),
  deleteScenario: (id: string) => request<void>(`/api/scenarios/${id}`, { method: "DELETE" }),
  runScenario: (id: string, browser: Browser, headed: boolean) =>
    request<RunMeta>(`/api/scenarios/${id}/run`, { method: "POST", body: JSON.stringify({ browser, headed }) }),
};

export const fileUrl = (runId: string, path: string) =>
  `/runs/${encodeURIComponent(runId)}/${path.split("/").map(encodeURIComponent).join("/")}`;
