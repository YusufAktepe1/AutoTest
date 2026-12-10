import { useState } from "react";
import { fileUrl } from "../api";
import { groupBy } from "../format";
import type { Finding, FindingLevel, TestResult } from "../types";

/** Puanı sade bir yargıya çevirir; raporun en üstünde gösterilir. */
export function verdict(score: number): { label: string; text: string; tone: "good" | "fair" | "poor" } {
  if (score >= 90) return { label: "Çok iyi", text: "Site genel olarak sağlıklı. Aşağıdaki küçük önerilere göz atabilirsiniz.", tone: "good" };
  if (score >= 70) return { label: "İyi", text: "Temel noktalar yerinde, ancak düzeltilmesi faydalı olacak birkaç konu var.", tone: "fair" };
  if (score >= 50) return { label: "Orta", text: "Ziyaretçileri ve arama sıralamasını etkileyen sorunlar var. Önce kırmızı işaretli olanları düzeltin.", tone: "fair" };
  return { label: "Zayıf", text: "Önemli sorunlar var. Aşağıdaki \"Önce bunları düzeltin\" listesinden başlayın.", tone: "poor" };
}

export function averageScore(results: TestResult[]): number | null {
  const scores = results.map((r) => r.extra?.score).filter((s): s is number => typeof s === "number");
  return scores.length ? Math.round(scores.reduce((a, b) => a + b, 0) / scores.length) : null;
}

const LEVEL: Record<FindingLevel, { icon: string; label: string }> = {
  error: { icon: "✗", label: "Sorun" },
  warning: { icon: "!", label: "Öneri" },
  info: { icon: "i", label: "Bilgi" },
  ok: { icon: "✓", label: "İyi" },
};

/** Aynı türden bulguları (aynı başlık + açıklama) tek maddede toplar; ayrıntılar alt alta listelenir. */
export function groupFindings(findings: Finding[]): (Finding & { count: number })[] {
  const groups = new Map<string, Finding & { count: number; details: string[] }>();
  for (const f of findings) {
    const key = [f.level, f.title, f.why, f.fix].join("\u0000");
    const g = groups.get(key);
    if (g) {
      g.count++;
      if (f.detail) g.details.push(f.detail);
    } else {
      groups.set(key, { ...f, count: 1, details: f.detail ? [f.detail] : [] });
    }
  }
  return [...groups.values()].map(({ details, ...g }) => ({ ...g, detail: details.join("\n") }));
}

function scoreTone(score: number) {
  return score >= 90 ? "good" : score >= 50 ? "fair" : "poor";
}

function ScoreRing({ score, size = 120 }: { score: number; size?: number }) {
  const r = size / 2 - 8;
  const c = 2 * Math.PI * r;
  return (
    <svg className={`ring ${scoreTone(score)}`} width={size} height={size} viewBox={`0 0 ${size} ${size}`}
      role="img" aria-label={`Genel puan ${score} / 100`}>
      <circle className="ring-bg" cx={size / 2} cy={size / 2} r={r} />
      <circle className="ring-fg" cx={size / 2} cy={size / 2} r={r} strokeDasharray={c}
        strokeDashoffset={c * (1 - score / 100)} transform={`rotate(-90 ${size / 2} ${size / 2})`} />
      <text x="50%" y="50%" dominantBaseline="central" textAnchor="middle">{score}</text>
    </svg>
  );
}

function FindingItem({ f }: { f: Finding & { count?: number } }) {
  const explain = f.why || f.fix;
  return (
    <li className={`finding f-${f.level}`}>
      <span className="finding-icon" aria-label={LEVEL[f.level].label}>{LEVEL[f.level].icon}</span>
      <div className="finding-body">
        <div className="finding-title">
          {f.title}{f.count && f.count > 1 ? <span className="count"> ({f.count} tane)</span> : null}
        </div>
        {f.detail && <div className="finding-detail">{f.detail}</div>}
        {explain && (
          <div className="finding-explain">
            {f.why && <p><b>Neden önemli?</b> {f.why}</p>}
            {f.fix && <p><b>Nasıl düzeltilir?</b> <span className="fix">{f.fix}</span></p>}
          </div>
        )}
      </div>
    </li>
  );
}

function CheckCard({ runId, r, onImage }: { runId: string; r: TestResult; onImage: (src: string) => void }) {
  const findings = r.extra?.findings ?? [];
  const grouped = groupFindings(findings);
  const problems = grouped.filter((f) => f.level === "error" || f.level === "warning");
  const infos = grouped.filter((f) => f.level === "info");
  const oks = grouped.filter((f) => f.level === "ok");
  const [showOk, setShowOk] = useState(false);
  const score = r.extra?.score;

  return (
    <article className={`check-card c-${r.outcome}`} id={`kontrol-${r.extra?.check_id}`}>
      <header className="check-head">
        <div>
          <h3>{r.name}</h3>
          <p className="check-summary">{r.extra?.summary}</p>
        </div>
        {typeof score === "number"
          ? <div className={`score-pill ${scoreTone(score)}`} title="Bu kontrolün puanı">{score}<small>/100</small></div>
          : <div className="score-pill skip">{r.outcome === "skipped" ? "Atlandı" : "—"}</div>}
      </header>
      {r.extra?.description && <p className="check-desc">{r.extra.description}</p>}

      {problems.length > 0 && <ul className="findings">{problems.map((f, i) => <FindingItem key={`p${i}`} f={f} />)}</ul>}
      {infos.length > 0 && <ul className="findings">{infos.map((f, i) => <FindingItem key={`i${i}`} f={f} />)}</ul>}
      {oks.length > 0 && (
        <div className="ok-block">
          <button className="link-btn" onClick={() => setShowOk(!showOk)} aria-expanded={showOk}>
            ✓ {oks.length} nokta doğru {showOk ? "▴" : "▾"}
          </button>
          {showOk && <ul className="findings">{oks.map((f, i) => <FindingItem key={`o${i}`} f={f} />)}</ul>}
        </div>
      )}
      {!findings.length && r.error && <pre className="detail-pre">{r.error}</pre>}

      {r.screenshot && (
        <button className="thumb-btn shot" onClick={() => onImage(fileUrl(runId, r.screenshot))}>
          <img className="thumb" loading="lazy" src={fileUrl(runId, r.screenshot)} alt={`${r.name} ekran görüntüsü`} />
          <span className="muted small">Ekran görüntüsünü büyüt</span>
        </button>
      )}
    </article>
  );
}

export default function SiteReport({ runId, results, done, onImage }: {
  runId: string; results: TestResult[]; done: boolean; onImage: (src: string) => void;
}) {
  const [category, setCategory] = useState<string>("all");
  const overall = averageScore(results);
  const all = results.flatMap((r) => groupFindings(r.extra?.findings ?? []).map((f) => ({ f, r })));
  const errors = all.filter((x) => x.f.level === "error");
  const warnings = all.filter((x) => x.f.level === "warning");
  const oks = all.filter((x) => x.f.level === "ok");
  const categories = groupBy(results, (r) => r.module);
  const shown = results
    .filter((r) => category === "all" || r.module === category)
    .sort((a, b) => (a.extra?.score ?? 101) - (b.extra?.score ?? 101));
  const v = overall !== null ? verdict(overall) : null;

  return (
    <>
      <section className="panel overview">
        {overall !== null && v ? (
          <div className="overview-main">
            <ScoreRing score={overall} />
            <div>
              <div className={`verdict ${v.tone}`}>{v.label}</div>
              <p className="verdict-text">{done ? v.text : "Kontroller sürüyor; puan her kontrol bittikçe güncellenir."}</p>
              <div className="tally">
                <span className="t-err">✗ {errors.length} sorun türü</span>
                <span className="t-warn">! {warnings.length} öneri</span>
                <span className="t-ok">✓ {oks.length} doğru</span>
              </div>
            </div>
          </div>
        ) : <p className="muted">Puan hesaplanacak sonuç yok.</p>}

        {categories.size > 1 && (
          <div className="cat-scores">
            {[...categories].map(([cat, rs]) => {
              const s = averageScore(rs);
              return (
                <button key={cat} className={`cat-score ${category === cat ? "active" : ""}`}
                  onClick={() => setCategory(category === cat ? "all" : cat)}>
                  <span>{cat}</span>
                  {s !== null ? <b className={scoreTone(s)}>{s}</b> : <b className="skip">—</b>}
                  <span className="bar"><span className={scoreTone(s ?? 0)} style={{ width: `${s ?? 0}%` }} /></span>
                </button>
              );
            })}
          </div>
        )}
        <p className="muted small">
          Puan nasıl hesaplanıyor? Her kontrol 100 puanla başlar; her sorun 30, her öneri 10 puan düşürür.
          Genel puan, kontrollerin ortalamasıdır.
        </p>
      </section>

      {errors.length > 0 && (
        <section className="panel">
          <h2>Önce bunları düzeltin</h2>
          <ol className="priority">
            {errors.slice(0, 8).map(({ f, r }, i) => (
              <li key={i}>
                <a href={`#kontrol-${r.extra?.check_id}`} onClick={(e) => {
                  e.preventDefault();
                  setCategory("all");
                  setTimeout(() => document.getElementById(`kontrol-${r.extra?.check_id}`)?.scrollIntoView({ behavior: "smooth" }));
                }}>{f.title}{f.count > 1 ? ` (${f.count})` : ""}</a>
                <span className="muted small"> — {r.name}</span>
              </li>
            ))}
          </ol>
          {errors.length > 8 && <p className="muted small">… ve {errors.length - 8} sorun daha (aşağıda).</p>}
        </section>
      )}

      <div className="filters">
        <button className={category === "all" ? "chip active" : "chip"} onClick={() => setCategory("all")}>
          Tüm kontroller ({results.length})
        </button>
        {[...categories.keys()].map((c) => (
          <button key={c} className={category === c ? "chip active" : "chip"} onClick={() => setCategory(c)}>
            {c} ({categories.get(c)!.length})
          </button>
        ))}
      </div>
      <div className="check-list">
        {shown.map((r) => <CheckCard key={r.nodeid} runId={runId} r={r} onImage={onImage} />)}
      </div>
    </>
  );
}
