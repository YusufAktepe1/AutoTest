import { useState } from "react";
import { api } from "../api";
import { StatusBadge } from "../components/Badge";
import { formatDate, formatDuration } from "../format";
import { navigate, usePolling } from "../hooks";
import type { RunMeta } from "../types";

export default function RunListPage() {
  const [runs, setRuns] = useState<RunMeta[] | null>(null);
  const [active, setActive] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  usePolling(
    async () => {
      try {
        const r = await api.runs();
        setRuns(r.runs);
        setActive(r.active);
        setError(null);
      } catch (e) {
        setError((e as Error).message);
      }
    },
    2000,
    active !== null,
  );

  return (
    <section className="panel">
      <div className="panel-head">
        <h2>Çalıştırma geçmişi</h2>
        <span className="muted">{runs?.length ?? 0} kayıt</span>
      </div>
      {error && <p className="error" role="alert">{error}</p>}
      {runs && runs.length === 0 && (
        <p className="muted">
          Henüz çalıştırma yok. <a href="#/">İlk çalıştırmayı başlat</a>
        </p>
      )}
      {runs && runs.length > 0 && (
        <table className="table clickable">
          <thead>
            <tr>
              <th>Durum</th>
              <th>Tür</th>
              <th>Başlangıç</th>
              <th>Sonuç</th>
              <th>Tarayıcı</th>
              <th>Hedef</th>
              <th>Süre</th>
            </tr>
          </thead>
          <tbody>
            {runs.map((r) => (
              <tr key={r.id} onClick={() => navigate(`/runs/${r.id}`)}>
                <td><StatusBadge status={r.status} /></td>
                <td>{r.kind === "site" ? "Site kontrolü" : r.kind === "scenario" ? `Senaryo: ${r.scenario_name ?? ""}` : "Test paketi"}</td>
                <td><a href={`#/runs/${r.id}`}>{formatDate(r.started_at)}</a></td>
                <td>
                  {r.summary.total !== undefined ? (
                    <span className="counts">
                      <span className="ok">{r.summary.passed ?? 0} ✓</span>
                      {(r.summary.warning ?? 0) > 0 && <span className="warn">{r.summary.warning} !</span>}
                      {(r.summary.failed ?? 0) + (r.summary.error ?? 0) > 0 && (
                        <span className="bad">{(r.summary.failed ?? 0) + (r.summary.error ?? 0)} ✗</span>
                      )}
                      <span className="muted">/ {r.summary.total}</span>
                    </span>
                  ) : "—"}
                </td>
                <td>{r.browser}</td>
                <td className="muted truncate">{r.target_url ?? "demo"}</td>
                <td>{formatDuration(r.started_at, r.finished_at)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </section>
  );
}
