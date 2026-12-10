import type { CheckDef, RunDetail, RunMeta, RunRequest, SiteRunRequest, TestItem } from "./types";

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(path, {
    headers: { "Content-Type": "application/json" },
    ...init,
  });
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
};

export const fileUrl = (runId: string, path: string) =>
  `/runs/${encodeURIComponent(runId)}/${path.split("/").map(encodeURIComponent).join("/")}`;
