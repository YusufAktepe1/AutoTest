import { useEffect, useMemo, useState } from "react";
import { api } from "../api";
import { groupBy } from "../format";
import { navigate, usePolling } from "../hooks";
import SchedulePanel from "../components/SchedulePanel";
import type { Browser, CheckDef } from "../types";

const LAST_URL_KEY = "autotest:lastUrl";

export default function SiteCheckPage() {
  const [checks, setChecks] = useState<CheckDef[] | null>(null);
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [params, setParams] = useState<Record<string, Record<string, string>>>({});
  const [url, setUrl] = useState(() => localStorage.getItem(LAST_URL_KEY) ?? "");
  const [allowed, setAllowed] = useState(false);
  const [browser, setBrowser] = useState<Browser>("chromium");
  const [headed, setHeaded] = useState(false);
  const [maxPages, setMaxPages] = useState(1);
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [activeRun, setActiveRun] = useState<string | null>(null);

  useEffect(() => {
    api.checks()
      .then((list) => {
        setChecks(list);
        // Parametre isteyen kontroller (ör. metin arama) başta seçili gelmez
        setSelected(new Set(list.filter((c) => !c.params.some((p) => p.required)).map((c) => c.id)));
      })
      .catch((e: Error) => setError(e.message));
  }, []);
  usePolling(async () => setActiveRun((await api.runs()).active), 3000, true);

  const groups = useMemo(() => groupBy(checks ?? [], (c) => c.category), [checks]);

  const toggle = (id: string, on: boolean) =>
    setSelected((prev) => {
      const next = new Set(prev);
      if (on) next.add(id);
      else next.delete(id);
      return next;
    });

  const setParam = (checkId: string, name: string, value: string) =>
    setParams((prev) => ({ ...prev, [checkId]: { ...prev[checkId], [name]: value } }));

  // Seçili ve zorunlu parametresi boş kalan kontroller
  const missing = (checks ?? []).filter(
    (c) => selected.has(c.id) && c.params.some((p) => p.required && !params[c.id]?.[p.name]?.trim()),
  );
  const urlValid = /^https?:\/\/[^\s/]+/i.test(url.trim());

  const start = async () => {
    if (!checks) return;
    setSubmitting(true);
    setError(null);
    try {
      const ids = checks.filter((c) => selected.has(c.id)).map((c) => c.id);
      const sentParams = Object.fromEntries(Object.entries(params).filter(([id]) => selected.has(id)));
      const run = await api.startSite({ url: url.trim(), checks: ids, params: sentParams, browser, headed, max_pages: maxPages });
      localStorage.setItem(LAST_URL_KEY, url.trim());
      navigate(`/runs/${run.id}`);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setSubmitting(false);
    }
  };

  let blocker = "";
  if (!urlValid) blocker = "Adres http:// veya https:// ile başlamalı.";
  else if (selected.size === 0) blocker = "En az bir kontrol seçin.";
  else if (missing.length) blocker = `"${missing[0].title}" için gerekli alanı doldurun.`;
  else if (!allowed) blocker = "Devam etmek için izin kutusunu işaretleyin.";

  return (
    <div className="grid-2">
      <section className="panel">
        <label className="field url-field">
          Kontrol edilecek adres
          <input
            type="url"
            placeholder="https://ornek.com"
            value={url}
            onChange={(e) => setUrl(e.target.value)}
            autoFocus
          />
        </label>

        <div className="panel-head">
          <h2>Kontroller</h2>
          <div className="toolbar compact">
            <span className="muted" data-testid="selected-count">{selected.size} / {checks?.length ?? 0} seçili</span>
            <button className="ghost" onClick={() => setSelected(new Set((checks ?? []).map((c) => c.id)))}>Tümünü seç</button>
            <button className="ghost" onClick={() => setSelected(new Set())}>Temizle</button>
          </div>
        </div>

        {!checks && !error && <p className="muted">Kontroller yükleniyor…</p>}

        <div className="check-list">
          {[...groups].map(([category, items]) => (
            <div key={category} className="check-group">
              <h3>{category}</h3>
              {items.map((c) => (
                <div key={c.id} className={selected.has(c.id) ? "check-card on" : "check-card"}>
                  <label className="check-title">
                    <input type="checkbox" checked={selected.has(c.id)} onChange={(e) => toggle(c.id, e.target.checked)} />
                    <span>
                      <strong>{c.title}</strong>
                      <span className="muted small block">{c.description}</span>
                    </span>
                  </label>
                  {selected.has(c.id) && c.params.map((p) => (
                    <label key={p.name} className="field param">
                      {p.label}{p.required && " *"}
                      <input
                        type="text"
                        placeholder={p.placeholder}
                        maxLength={p.max_length}
                        value={params[c.id]?.[p.name] ?? ""}
                        onChange={(e) => setParam(c.id, p.name, e.target.value)}
                      />
                    </label>
                  ))}
                </div>
              ))}
            </div>
          ))}
        </div>
      </section>

      <aside className="panel sticky">
        <h2>Ayarlar</h2>
        <label className="field">
          Kapsam
          <select value={maxPages} onChange={(e) => setMaxPages(Number(e.target.value))}>
            <option value={1}>Yalnızca bu sayfa</option>
            <option value={10}>Siteyi tara: en fazla 10 sayfa</option>
            <option value={25}>Siteyi tara: en fazla 25 sayfa</option>
            <option value={50}>Siteyi tara: en fazla 50 sayfa</option>
          </select>
        </label>
        {maxPages > 1 && (
          <p className="muted small hint">
            Sayfalar bağlantılardan ve site haritasından bulunur. Yalnızca aynı alan adındaki sayfalara gidilir,
            robots.txt'nin kapattığı sayfalar atlanır ve siteyi yormamak için sayfalar arasında beklenir.
            Sayfa başına birkaç saniye sürer.
          </p>
        )}
        <label className="field">
          Tarayıcı
          <select value={browser} onChange={(e) => setBrowser(e.target.value as Browser)}>
            <option value="chromium">Chromium</option>
            <option value="firefox">Firefox</option>
            <option value="webkit">WebKit</option>
          </select>
        </label>
        <label className="check">
          <input type="checkbox" checked={headed} onChange={(e) => setHeaded(e.target.checked)} />
          Tarayıcıyı görünür çalıştır
        </label>
        <label className="check consent">
          <input type="checkbox" checked={allowed} onChange={(e) => setAllowed(e.target.checked)} />
          <span>Bu site benim ya da test etme iznim var.</span>
        </label>

        {activeRun && (
          <p className="notice">
            Bir çalıştırma sürüyor. <a href={`#/runs/${activeRun}`}>Takip et</a>
          </p>
        )}
        {error && <p className="error" role="alert">{error}</p>}

        <button
          className="primary"
          onClick={() => void start()}
          disabled={!checks || !!blocker || submitting || !!activeRun}
        >
          {submitting ? "Başlatılıyor…" : maxPages > 1 ? `Siteyi tara (${selected.size} kontrol)` : `${selected.size} kontrolü çalıştır`}
        </button>
        {blocker && checks && <p className="muted small hint">{blocker}</p>}

        <SchedulePanel
          request={checks ? {
            url: url.trim(), browser, headed: false, max_pages: maxPages,
            checks: checks.filter((c) => selected.has(c.id)).map((c) => c.id),
            params: Object.fromEntries(Object.entries(params).filter(([id]) => selected.has(id))),
          } : null}
          blocker={blocker}
          activeRun={activeRun}
        />
      </aside>
    </div>
  );
}
