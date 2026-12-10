import { useEffect, useRef, useState } from "react";
import { api, fileUrl } from "../api";
import { OutcomeBadge, StatusBadge } from "../components/Badge";
import SiteReport from "../components/SiteReport";
import { OUTCOME_LABEL, formatDate, formatDuration } from "../format";
import { usePolling } from "../hooks";
import type { Outcome, RunDetail, TestResult } from "../types";

const ORDER: Record<Outcome, number> = { failed: 0, error: 1, warning: 2, skipped: 3, passed: 4 };

function Lightbox({ src, onClose }: { src: string; onClose: () => void }) {
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);
  return (
    <div className="lightbox" onClick={onClose} role="dialog" aria-label="Ekran görüntüsü">
      <img src={src} alt="Ekran görüntüsü" />
    </div>
  );
}

function ResultRow({ runId, r, onImage }: { runId: string; r: TestResult; onImage: (src: string) => void }) {
  const open = r.outcome === "failed" || r.outcome === "error" || r.outcome === "warning";
  return (
    <tr>
      <td><OutcomeBadge outcome={r.outcome} /></td>
      <td>
        <div>{r.name}</div>
        <div className="muted small">{r.module}</div>
        {r.extra?.summary && <div className={`result-summary ${r.outcome}`}>{r.extra.summary}</div>}
        {r.error && (
          <details open={open}>
            <summary>Ayrıntı</summary>
            <pre className={r.outcome === "warning" || r.outcome === "passed" ? "detail-pre" : "error-pre"}>{r.error}</pre>
          </details>
        )}
      </td>
      <td>{r.duration.toFixed(2)} sn</td>
      <td>
        {r.screenshot ? (
          <button className="thumb-btn" onClick={() => onImage(fileUrl(runId, r.screenshot))}>
            <img className="thumb" loading="lazy" src={fileUrl(runId, r.screenshot)} alt={`${r.name} ekran görüntüsü`} />
          </button>
        ) : "—"}
      </td>
    </tr>
  );
}

export default function RunDetailPage({ runId }: { runId: string }) {
  const [run, setRun] = useState<RunDetail | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [filter, setFilter] = useState<Outcome | "all">("all");
  const [image, setImage] = useState<string | null>(null);
  const logRef = useRef<HTMLPreElement>(null);

  usePolling(
    async () => {
      try {
        setRun(await api.run(runId));
        setError(null);
      } catch (e) {
        setError((e as Error).message);
      }
    },
    1000,
    run === null || run.status === "running",
    [runId],
  );

  useEffect(() => {
    if (run?.status === "running" && logRef.current) logRef.current.scrollTop = logRef.current.scrollHeight;
  }, [run?.log, run?.status]);

  if (error && !run) return <p className="error" role="alert">{error}</p>;
  if (!run) return <p className="muted">Yükleniyor…</p>;

  const s = run.summary;
  const counts: Record<Outcome, number> = { passed: 0, warning: 0, failed: 0, error: 0, skipped: 0 };
  run.results.forEach((r) => counts[r.outcome]++);
  const results = [...run.results]
    .filter((r) => filter === "all" || r.outcome === filter)
    // senaryo adımları kendi sırasıyla, diğerleri sorunlar önce
    .sort((a, b) => (run.kind === "scenario" ? 0 : ORDER[a.outcome] - ORDER[b.outcome]));
  const done = run.status !== "running";
  const total = s.total ?? run.results.length;
  const site = run.kind === "site";
  const scenario = run.kind === "scenario";
  const unit = site ? "Kontrol" : scenario ? "Adım" : "Test";

  return (
    <>
      <section className="panel">
        <div className="panel-head">
          <h2>{site ? "Site kontrolü" : scenario ? `Senaryo: ${run.scenario_name}` : "Test çalıştırması"} <code>{run.id}</code></h2>
          <StatusBadge status={run.status} />
        </div>
        <dl className="meta">
          <div><dt>Başlangıç</dt><dd>{formatDate(run.started_at)}</dd></div>
          <div><dt>Süre</dt><dd>{formatDuration(run.started_at, run.finished_at)}</dd></div>
          <div><dt>Tarayıcı</dt><dd>{run.browser}{run.headed ? " (görünür)" : ""}</dd></div>
          <div><dt>Hedef</dt><dd className="truncate-wide">
            {run.target_url ? <a href={run.target_url} target="_blank" rel="noreferrer">{run.target_url}</a> : "demo uygulama"}
          </dd></div>
          <div><dt>Kapsam</dt><dd>
            {site
              ? `${run.checks?.length ?? 0} kontrol${(run.max_pages ?? 1) > 1 ? `, en fazla ${run.max_pages} sayfa` : ""}`
              : scenario ? <a href="#/scenarios">Senaryoyu düzenle</a>
              : run.tests.length ? `${run.tests.length} seçili test` : "Tüm testler"}
          </dd></div>
        </dl>
        {!site && <div className="cards">
          <div className="card"><b>{total}</b><span>{done ? "Toplam" : "Tamamlanan"}</span></div>
          <div className="card ok"><b>{counts.passed}</b><span>Başarılı</span></div>
          {(site || counts.warning > 0) && <div className="card warn"><b>{counts.warning}</b><span>Uyarı</span></div>}
          <div className="card bad"><b>{counts.failed + counts.error}</b><span>Başarısız</span></div>
          <div className="card"><b>{counts.skipped}</b><span>Atlandı</span></div>
          <div className="card"><b>{total ? `%${Math.round((counts.passed / total) * 100)}` : "—"}</b><span>Başarı oranı</span></div>
        </div>}
        {site && !done && (
          <p className="muted">{run.results.length} / {run.checks?.length ?? "?"} kontrol tamamlandı…</p>
        )}
        {done && run.results.length > 0 && (
          <div className="report-links">
            <a className="button-link" href={fileUrl(run.id, "index.html")} target="_blank" rel="noreferrer">
              HTML raporu aç ↗
            </a>
            <a className="button-link" href={`/api/runs/${encodeURIComponent(run.id)}/pdf`} download>
              PDF indir ⤓
            </a>
          </div>
        )}
      </section>

      {site && run.results.length > 0 && (
        <SiteReport runId={run.id} results={run.results} done={done} onImage={setImage} comparison={run.comparison} />
      )}

      {!site && run.results.length > 0 && (
        <section className="panel">
          <div className="filters">
            {(["all", "failed", "error", "warning", "passed", "skipped"] as const)
              .filter((k) => k === "all" || counts[k] > 0)
              .map((k) => (
                <button key={k} className={filter === k ? "chip active" : "chip"} onClick={() => setFilter(k)}>
                  {k === "all" ? `Tümü (${run.results.length})` : `${OUTCOME_LABEL[k]} (${counts[k]})`}
                </button>
              ))}
          </div>
          <table className="table results">
            <thead>
              <tr><th>Durum</th><th>{unit}</th><th>Süre</th><th>Ekran görüntüsü</th></tr>
            </thead>
            <tbody>
              {results.map((r) => <ResultRow key={r.nodeid} runId={run.id} r={r} onImage={setImage} />)}
            </tbody>
          </table>
        </section>
      )}

      {done && run.results.length === 0 && (
        <p className="error">Sonuç üretilmedi. Ayrıntı için aşağıdaki çıktıya bakın.</p>
      )}

      <section className="panel">
        <details open={!done || run.results.length === 0}>
          <summary><strong>Konsol çıktısı</strong></summary>
          <pre className="log" ref={logRef}>{run.log || "…"}</pre>
        </details>
      </section>

      {image && <Lightbox src={image} onClose={() => setImage(null)} />}
    </>
  );
}
