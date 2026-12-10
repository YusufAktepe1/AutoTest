import { useEffect, useMemo, useRef, useState } from "react";
import { api } from "../api";
import { groupBy } from "../format";
import { navigate, usePolling } from "../hooks";
import type { Browser, TestItem } from "../types";

function ModuleCheckbox({ checked, indeterminate, onChange, label }: {
  checked: boolean; indeterminate: boolean; onChange: () => void; label: string;
}) {
  const ref = useRef<HTMLInputElement>(null);
  useEffect(() => {
    if (ref.current) ref.current.indeterminate = indeterminate;
  }, [indeterminate]);
  return (
    <label className="module-label">
      <input ref={ref} type="checkbox" checked={checked} onChange={onChange} />
      <strong>{label}</strong>
    </label>
  );
}

export default function NewRunPage() {
  const [tests, setTests] = useState<TestItem[] | null>(null);
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [filter, setFilter] = useState("");
  const [browser, setBrowser] = useState<Browser>("chromium");
  const [targetUrl, setTargetUrl] = useState("");
  const [headed, setHeaded] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [activeRun, setActiveRun] = useState<string | null>(null);

  const load = async (refresh = false) => {
    setError(null);
    try {
      const list = await api.tests(refresh);
      setTests(list);
      setSelected(new Set(list.map((t) => t.id)));
    } catch (e) {
      setError((e as Error).message);
    }
  };
  useEffect(() => void load(), []);
  usePolling(async () => setActiveRun((await api.runs()).active), 3000, true);

  const visible = useMemo(() => {
    const lower = (s: string) => s.toLocaleLowerCase("tr-TR");
    const q = lower(filter.trim());
    return (tests ?? []).filter((t) => !q || lower(`${t.module} ${t.name}`).includes(q));
  }, [tests, filter]);
  const groups = useMemo(() => groupBy(visible, (t) => t.module), [visible]);

  const toggle = (ids: string[], on: boolean) =>
    setSelected((prev) => {
      const next = new Set(prev);
      ids.forEach((id) => (on ? next.add(id) : next.delete(id)));
      return next;
    });

  const start = async () => {
    if (!tests) return;
    setSubmitting(true);
    setError(null);
    try {
      const all = selected.size === tests.length;
      const run = await api.start({
        tests: all ? [] : tests.filter((t) => selected.has(t.id)).map((t) => t.id),
        browser,
        target_url: targetUrl.trim() || null,
        headed,
      });
      navigate(`/runs/${run.id}`);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="grid-2">
      <section className="panel">
        <div className="panel-head">
          <h2>Testler</h2>
          <span className="muted" data-testid="selected-count">
            {selected.size} / {tests?.length ?? 0} seçili
          </span>
        </div>
        <div className="toolbar">
          <input
            type="search"
            placeholder="Test ara…"
            value={filter}
            onChange={(e) => setFilter(e.target.value)}
            aria-label="Test ara"
          />
          <button className="ghost" onClick={() => toggle(visible.map((t) => t.id), true)}>Görünenleri seç</button>
          <button className="ghost" onClick={() => setSelected(new Set())}>Seçimi temizle</button>
          <button className="ghost" onClick={() => void load(true)} title="Test listesini yeniden oku">Yenile</button>
        </div>

        {!tests && !error && <p className="muted">Testler yükleniyor…</p>}
        {tests && visible.length === 0 && <p className="muted">Aramayla eşleşen test yok.</p>}

        <div className="test-tree">
          {[...groups].map(([module, items]) => {
            const ids = items.map((t) => t.id);
            const n = ids.filter((id) => selected.has(id)).length;
            return (
              <div key={module} className="module">
                <ModuleCheckbox
                  label={`${module} (${items.length})`}
                  checked={n === ids.length}
                  indeterminate={n > 0 && n < ids.length}
                  onChange={() => toggle(ids, n !== ids.length)}
                />
                <ul>
                  {items.map((t) => (
                    <li key={t.id}>
                      <label>
                        <input
                          type="checkbox"
                          checked={selected.has(t.id)}
                          onChange={(e) => toggle([t.id], e.target.checked)}
                        />
                        <code>{t.name}</code>
                      </label>
                    </li>
                  ))}
                </ul>
              </div>
            );
          })}
        </div>
      </section>

      <aside className="panel sticky">
        <h2>Ayarlar</h2>
        <label className="field">
          Tarayıcı
          <select value={browser} onChange={(e) => setBrowser(e.target.value as Browser)}>
            <option value="chromium">Chromium</option>
            <option value="firefox">Firefox</option>
            <option value="webkit">WebKit</option>
          </select>
        </label>
        <label className="field">
          Hedef adres
          <input
            type="url"
            placeholder="Boş bırakılırsa demo uygulama"
            value={targetUrl}
            onChange={(e) => setTargetUrl(e.target.value)}
          />
        </label>
        <label className="check">
          <input type="checkbox" checked={headed} onChange={(e) => setHeaded(e.target.checked)} />
          Tarayıcıyı görünür çalıştır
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
          disabled={!tests || selected.size === 0 || submitting || !!activeRun}
        >
          {submitting ? "Başlatılıyor…" : `${selected.size} testi çalıştır`}
        </button>
      </aside>
    </div>
  );
}
