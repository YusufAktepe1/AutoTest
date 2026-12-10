import { useEffect, useState } from "react";
import { api } from "../api";
import { formatDate } from "../format";
import { navigate, usePolling } from "../hooks";
import type { Browser, Scenario, ScenarioAction, ScenarioStep } from "../types";

const EMPTY: Scenario = { name: "", start_url: "", steps: [{ action: "click", target: "", value: "" }] };

/** Demo uygulamanın giriş akışı: düzenleyiciyi tanımak için hazır bir örnek. */
const EXAMPLE: Scenario = {
  name: "Örnek: demo sitede giriş ve çıkış",
  start_url: "http://127.0.0.1:8765/",
  steps: [
    { action: "fill", target: "E-posta", value: "demo@autotest.test" },
    { action: "fill", target: "Parola", value: "Demo-Parola-123", secret: true },
    { action: "click", target: "Giriş", value: "" },
    { action: "expect_url", target: "", value: "/dashboard" },
    { action: "expect_text", target: "", value: "Hoş geldin" },
    { action: "click", target: "Çıkış", value: "" },
    { action: "expect_visible", target: "Giriş", value: "" },
  ],
};

function StepEditor({ step, index, total, actions, keys, onChange, onMove, onRemove }: {
  step: ScenarioStep; index: number; total: number; actions: ScenarioAction[]; keys: string[];
  onChange: (s: ScenarioStep) => void; onMove: (dir: -1 | 1) => void; onRemove: () => void;
}) {
  const def = actions.find((a) => a.id === step.action) ?? actions[0];
  return (
    <li className="step">
      <span className="step-no">{index + 1}</span>
      <div className="step-fields">
        <select aria-label={`${index + 1}. adımın işlemi`} value={step.action}
          onChange={(e) => onChange({ action: e.target.value, target: step.target, value: "", secret: false })}>
          {actions.map((a) => <option key={a.id} value={a.id}>{a.label}</option>)}
        </select>
        {def?.target && (
          <input type="text" aria-label={def.target} placeholder={def.target} value={step.target} maxLength={300}
            onChange={(e) => onChange({ ...step, target: e.target.value })} />
        )}
        {def?.value && (step.action === "press" ? (
          <select aria-label={def.value} value={step.value} onChange={(e) => onChange({ ...step, value: e.target.value })}>
            <option value="">Tuş seçin</option>
            {keys.map((k) => <option key={k} value={k}>{k}</option>)}
          </select>
        ) : (
          <input type={step.secret ? "password" : step.action === "wait" ? "number" : "text"}
            min={step.action === "wait" ? 0.5 : undefined} max={step.action === "wait" ? 10 : undefined}
            step={step.action === "wait" ? 0.5 : undefined}
            aria-label={def.value} placeholder={def.value} value={step.value} maxLength={1000}
            autoComplete="off" onChange={(e) => onChange({ ...step, value: e.target.value })} />
        ))}
        {step.action === "fill" && (
          <label className="check small secret">
            <input type="checkbox" checked={!!step.secret} onChange={(e) => onChange({ ...step, secret: e.target.checked })} />
            Gizli (raporda ••• görünsün)
          </label>
        )}
        <span className="muted small hint">{def?.hint}</span>
      </div>
      <div className="step-tools">
        <button className="ghost" aria-label="Yukarı taşı" disabled={index === 0} onClick={() => onMove(-1)}>↑</button>
        <button className="ghost" aria-label="Aşağı taşı" disabled={index === total - 1} onClick={() => onMove(1)}>↓</button>
        <button className="ghost danger" aria-label="Adımı sil" disabled={total === 1} onClick={onRemove}>✕</button>
      </div>
    </li>
  );
}

export default function ScenarioPage() {
  const [list, setList] = useState<Scenario[]>([]);
  const [actions, setActions] = useState<ScenarioAction[]>([]);
  const [keys, setKeys] = useState<string[]>([]);
  const [maxSteps, setMaxSteps] = useState(50);
  const [draft, setDraft] = useState<Scenario>(EMPTY);
  const [dirty, setDirty] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [browser, setBrowser] = useState<Browser>("chromium");
  const [headed, setHeaded] = useState(false);
  const [allowed, setAllowed] = useState(false);
  const [activeRun, setActiveRun] = useState<string | null>(null);

  const reload = () => api.scenarios().then(setList).catch((e: Error) => setError(e.message));
  useEffect(() => {
    void reload();
    api.scenarioActions()
      .then((r) => { setActions(r.actions); setKeys(r.keys); setMaxSteps(r.max_steps); })
      .catch((e: Error) => setError(e.message));
  }, []);
  usePolling(async () => setActiveRun((await api.runs()).active), 3000, true);

  const edit = (next: Scenario) => { setDraft(next); setDirty(true); setNotice(null); };
  const setStep = (i: number, s: ScenarioStep) => edit({ ...draft, steps: draft.steps.map((x, j) => (j === i ? s : x)) });
  const move = (i: number, dir: -1 | 1) => {
    const steps = [...draft.steps];
    [steps[i], steps[i + dir]] = [steps[i + dir], steps[i]];
    edit({ ...draft, steps });
  };
  const open = (s: Scenario) => {
    if (dirty && !window.confirm("Kaydedilmemiş değişiklikler kaybolacak. Devam edilsin mi?")) return;
    setDraft(structuredClone(s)); setDirty(false); setError(null); setNotice(null);
  };

  const save = async (): Promise<Scenario | null> => {
    setBusy(true); setError(null);
    try {
      const saved = await api.saveScenario(draft);
      setDraft(saved); setDirty(false); setNotice("Kaydedildi.");
      await reload();
      return saved;
    } catch (e) {
      setError((e as Error).message);
      return null;
    } finally {
      setBusy(false);
    }
  };

  const run = async () => {
    const saved = dirty || !draft.id ? await save() : draft;
    if (!saved?.id) return;
    setBusy(true);
    try {
      const r = await api.runScenario(saved.id, browser, headed);
      navigate(`/runs/${r.id}`);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  const remove = async () => {
    if (!draft.id || !window.confirm(`"${draft.name}" senaryosu silinsin mi? Bu işlem geri alınamaz.`)) return;
    try {
      await api.deleteScenario(draft.id);
      setDraft(EMPTY); setDirty(false); setNotice("Senaryo silindi.");
      await reload();
    } catch (e) {
      setError((e as Error).message);
    }
  };

  let blocker = "";
  if (!draft.name.trim()) blocker = "Senaryoya bir ad verin.";
  else if (!/^https?:\/\/[^\s/]+/i.test(draft.start_url.trim())) blocker = "Başlangıç adresi http:// veya https:// ile başlamalı.";
  const runBlocker = blocker || (!allowed ? "Çalıştırmak için izin kutusunu işaretleyin." : "");

  return (
    <div className="scenario-layout">
      <aside className="panel scenario-list">
        <div className="panel-head">
          <h2>Senaryolar</h2>
          <button className="ghost" onClick={() => open(EMPTY)}>+ Yeni</button>
        </div>
        {list.length === 0 && <p className="muted small">Henüz kayıtlı senaryo yok.</p>}
        <ul>
          {list.map((s) => (
            <li key={s.id}>
              <button className={s.id === draft.id ? "list-item active" : "list-item"} onClick={() => open(s)}>
                <strong>{s.name}</strong>
                <span className="muted small">{s.steps.length} adım · {s.updated_at ? formatDate(s.updated_at) : ""}</span>
              </button>
            </li>
          ))}
        </ul>
        <button className="ghost full" onClick={() => open(EXAMPLE)}>Örnek senaryoyu aç</button>
        <p className="muted small">Örnek, demo siteye giriş yapıp çıkar. Denemek için önce Demo-Site.bat'ı çalıştırın.</p>
      </aside>

      <section className="panel">
        <div className="panel-head">
          <h2>{draft.id ? "Senaryoyu düzenle" : "Yeni senaryo"}{dirty && <span className="muted small"> · kaydedilmedi</span>}</h2>
          {draft.id && <button className="ghost danger" onClick={() => void remove()}>Sil</button>}
        </div>
        <div className="form-grid">
          <label className="field">
            Senaryo adı
            <input type="text" maxLength={100} placeholder="ör. Sepete ürün ekleme" value={draft.name}
              onChange={(e) => edit({ ...draft, name: e.target.value })} />
          </label>
          <label className="field">
            Başlangıç adresi
            <input type="url" placeholder="https://ornek.com" value={draft.start_url}
              onChange={(e) => edit({ ...draft, start_url: e.target.value })} />
          </label>
        </div>

        <h3 className="steps-title">Adımlar</h3>
        <p className="muted small">
          Öğeleri ekranda gördüğünüz yazıyla tarif edin: düğme yazısı, alanın etiketi ya da içindeki ipucu yazısı.
          Bulunamazsa CSS seçici de yazabilirsiniz (ör. <code>#arama</code>). Her adımdan sonra ekran görüntüsü alınır;
          bir adım başarısız olursa kalanlar çalıştırılmaz.
        </p>
        <ol className="steps">
          {draft.steps.map((s, i) => (
            <StepEditor key={i} step={s} index={i} total={draft.steps.length} actions={actions} keys={keys}
              onChange={(x) => setStep(i, x)} onMove={(d) => move(i, d)}
              onRemove={() => edit({ ...draft, steps: draft.steps.filter((_, j) => j !== i) })} />
          ))}
        </ol>
        <button className="ghost" disabled={draft.steps.length >= maxSteps}
          onClick={() => edit({ ...draft, steps: [...draft.steps, { action: "click", target: "", value: "" }] })}>
          + Adım ekle
        </button>
        <p className="notice small">
          Gerçek parolalarınızı kaydetmeyin: senaryolar bu bilgisayarda düz metin olarak saklanır. Test için ayrı bir
          hesap kullanın ve parola adımını "Gizli" olarak işaretleyin.
        </p>
      </section>

      <aside className="panel sticky">
        <h2>Çalıştır</h2>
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
        {activeRun && <p className="notice">Bir çalıştırma sürüyor. <a href={`#/runs/${activeRun}`}>Takip et</a></p>}
        {error && <p className="error" role="alert">{error}</p>}
        {notice && <p className="success-note">{notice}</p>}
        <button className="ghost" disabled={busy || !!blocker || !dirty} onClick={() => void save()}>Kaydet</button>
        <button className="primary" disabled={busy || !!runBlocker || !!activeRun || actions.length === 0}
          onClick={() => void run()}>
          {busy ? "Lütfen bekleyin…" : "Kaydet ve çalıştır"}
        </button>
        {runBlocker && <p className="muted small hint">{runBlocker}</p>}
      </aside>
    </div>
  );
}
