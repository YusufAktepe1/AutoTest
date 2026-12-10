import type { Outcome, RunStatus } from "./types";

export const STATUS_LABEL: Record<RunStatus, string> = {
  running: "Çalışıyor",
  passed: "Başarılı",
  failed: "Başarısız",
  interrupted: "Yarıda kaldı",
};

export const OUTCOME_LABEL: Record<Outcome, string> = {
  passed: "Başarılı",
  warning: "Uyarı",
  failed: "Başarısız",
  error: "Hata",
  skipped: "Atlandı",
};

export function formatDate(iso: string): string {
  return new Date(iso).toLocaleString("tr-TR", { dateStyle: "short", timeStyle: "medium" });
}

export function formatDuration(startIso: string, endIso: string | null): string {
  const end = endIso ? new Date(endIso) : new Date();
  const sec = Math.max(0, Math.round((end.getTime() - new Date(startIso).getTime()) / 1000));
  return sec < 60 ? `${sec} sn` : `${Math.floor(sec / 60)} dk ${sec % 60} sn`;
}

export function groupBy<T>(items: T[], key: (t: T) => string): Map<string, T[]> {
  const map = new Map<string, T[]>();
  for (const item of items) {
    const k = key(item);
    map.set(k, [...(map.get(k) ?? []), item]);
  }
  return map;
}
