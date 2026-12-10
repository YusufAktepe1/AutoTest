import { useEffect, useState } from "react";
import { api } from "../api";
import { formatDate } from "../format";
import { navigate } from "../hooks";
import type { Schedule, SiteRunRequest } from "../types";

/** Seçili ayarlarla düzenli (günlük/haftalık) kontrol kurar; Windows Görev Zamanlayıcı kullanır. */
export default function SchedulePanel({ request, blocker, activeRun }: {
  request: SiteRunRequest | null; blocker: string; activeRun: string | null;
}) {
  const [list, setList] = useState<Schedule[]>([]);
  const [weekdays, setWeekdays] = useState<Record<string, string>>({});
  const [name, setName] = useState("");
  const [frequency, setFrequency] = useState<"daily" | "weekly">("daily");
  const [time, setTime] = useState("09:00");
  const [weekday, setWeekday] = useState("MON");
  const [pdf, setPdf] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const reload = () =>
    api.schedules().then((r) => { setList(r.schedules); setWeekdays(r.weekdays); }).catch((e: Error) => setError(e.message));
  useEffect(() => { void reload(); }, []);

  const create = async () => {
    if (!request) return;
    setBusy(true); setError(null);
    try {
      await api.createSchedule({ ...request, name: name.trim() || request.url, frequency, time, weekday, pdf });
      setName("");
      await reload();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  const act = async (fn: () => Promise<unknown>) => {
    setError(null);
    try { await fn(); } catch (e) { setError((e as Error).message); }
  };

  return (
    <details className="schedule" open={list.length > 0}>
      <summary><strong>Düzenli kontrol</strong> {list.length > 0 && <span className="muted small">({list.length})</span>}</summary>
      <p className="muted small hint">
        Seçili kontroller, bilgisayar açıkken belirlediğiniz saatte Windows Görev Zamanlayıcı ile kendiliğinden
        çalışır. Sonuçlar Geçmiş'te görünür ve bir öncekiyle karşılaştırılır.
      </p>
      <label className="field">
        Ad
        <input type="text" maxLength={80} placeholder="ör. Sabah kontrolü" value={name} onChange={(e) => setName(e.target.value)} />
      </label>
      <div className="schedule-row">
        <select aria-label="Sıklık" value={frequency} onChange={(e) => setFrequency(e.target.value as "daily" | "weekly")}>
          <option value="daily">Her gün</option>
          <option value="weekly">Her hafta</option>
        </select>
        {frequency === "weekly" && (
          <select aria-label="Gün" value={weekday} onChange={(e) => setWeekday(e.target.value)}>
            {Object.entries(weekdays).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
          </select>
        )}
        <input aria-label="Saat" type="time" value={time} onChange={(e) => setTime(e.target.value)} />
      </div>
      <label className="check">
        <input type="checkbox" checked={pdf} onChange={(e) => setPdf(e.target.checked)} />
        PDF raporu da oluştur
      </label>
      {error && <p className="error" role="alert">{error}</p>}
      <button className="ghost full" disabled={!request || !!blocker || busy || !/^\d\d:\d\d$/.test(time)}
        onClick={() => void create()}>
        {busy ? "Kaydediliyor…" : "Zamanla"}
      </button>

      {list.length > 0 && (
        <ul className="schedule-list">
          {list.map((s) => (
            <li key={s.id}>
              <div>
                <strong>{s.name}</strong>
                <span className="muted small block">{s.description} · {s.checks.length} kontrol · {s.url}</span>
                {s.last_run_id && s.last_run_at && (
                  <a className="small" href={`#/runs/${s.last_run_id}`}>Son çalışma: {formatDate(s.last_run_at)}</a>
                )}
              </div>
              <div className="step-tools">
                <button className="ghost" title="Şimdi çalıştır" aria-label={`${s.name}: şimdi çalıştır`}
                  disabled={!!activeRun}
                  onClick={() => void act(async () => navigate(`/runs/${(await api.runSchedule(s.id)).id}`))}>▶</button>
                <button className="ghost danger" title="Zamanlamayı sil" aria-label={`${s.name}: zamanlamayı sil`}
                  onClick={() => window.confirm(`"${s.name}" zamanlaması ve Windows görevi silinsin mi?`)
                    && void act(async () => { await api.deleteSchedule(s.id); await reload(); })}>✕</button>
              </div>
            </li>
          ))}
        </ul>
      )}
    </details>
  );
}
