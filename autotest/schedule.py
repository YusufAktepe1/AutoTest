"""Zamanlanmış site kontrolleri (Windows Görev Zamanlayıcı ile; ücretsiz, ek program gerekmez).

Kullanıcı arayüzde "Zamanla" dediğinde:
  1. Ayarlar `schedules/<id>.json` dosyasına yazılır,
  2. Görevin çalıştıracağı küçük bir `schedules/<id>.bat` dosyası oluşturulur,
  3. `schtasks` ile "AutoTest\\<ad>" adlı bir Windows görevi kaydedilir.

Görev zamanı gelince `python -m autotest.schedule run <id>` çalışır; sonuç arayüzdeki Geçmiş'te
diğer çalıştırmalar gibi görünür ve bir önceki kontrolle otomatik karşılaştırılır. Görev yalnızca
bilgisayar açık ve kullanıcı oturumu açıkken çalışır.

Komut satırı:
    python -m autotest.schedule list
    python -m autotest.schedule run <id>
"""
from __future__ import annotations

import json
import os
import re
import secrets
import subprocess
import sys
from datetime import datetime
from pathlib import Path

from autotest.fsutil import atomic_write_text

TASK_FOLDER = "AutoTest"
WEEKDAYS = {"MON": "Pazartesi", "TUE": "Salı", "WED": "Çarşamba", "THU": "Perşembe", "FRI": "Cuma",
            "SAT": "Cumartesi", "SUN": "Pazar"}
FREQUENCIES = {"daily": "Her gün", "weekly": "Her hafta"}
ID_RE = re.compile(r"^[0-9a-f]{12}$")
TIME_RE = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")


class SchedulerUnavailable(Exception):
    """Görev zamanlayıcı bu sistemde yok ya da görev kaydedilemedi."""


def describe(s: dict) -> str:
    if s["frequency"] == "weekly":
        return f"Her {WEEKDAYS[s['weekday']]} {s['time']}"
    return f"Her gün {s['time']}"


def task_name(s: dict) -> str:
    return f"{TASK_FOLDER}\\{s['id']}"


def _schtasks(args: list[str]) -> subprocess.CompletedProcess:
    """schtasks.exe'yi kabuk kullanmadan çağırır. Testlerde bu fonksiyon taklit edilir."""
    if os.name != "nt":
        raise SchedulerUnavailable("Zamanlanmış kontroller şimdilik yalnızca Windows'ta destekleniyor.")
    return subprocess.run(["schtasks", *args], capture_output=True, text=True, errors="replace", timeout=30)


class ScheduleStore:
    def __init__(self, directory: Path, root: Path):
        self.dir = directory
        self.root = root
        self.dir.mkdir(parents=True, exist_ok=True)

    def _path(self, sid: str, ext: str = "json") -> Path:
        if not ID_RE.match(sid):
            raise KeyError(sid)
        return self.dir / f"{sid}.{ext}"

    def list(self) -> list[dict]:
        out = []
        for p in sorted(self.dir.glob("*.json")):
            try:
                s = json.loads(p.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            out.append({**s, "description": describe(s)})
        return sorted(out, key=lambda s: s.get("created_at", ""), reverse=True)

    def get(self, sid: str) -> dict:
        path = self._path(sid)
        if not path.exists():
            raise KeyError(sid)
        return json.loads(path.read_text(encoding="utf-8"))

    def create(self, settings: dict) -> dict:
        """Ayarları kaydeder ve Windows görevini oluşturur. Görev oluşturulamazsa hiçbir şey kalmaz."""
        if settings["frequency"] not in FREQUENCIES:
            raise ValueError("Sıklık \"daily\" ya da \"weekly\" olmalı.")
        if not TIME_RE.match(settings["time"]):
            raise ValueError("Saat SS:DD biçiminde olmalı (ör. 09:00).")
        if settings["frequency"] == "weekly" and settings.get("weekday") not in WEEKDAYS:
            raise ValueError("Haftalık kontrol için bir gün seçin.")
        s = {"id": secrets.token_hex(6), **settings, "created_at": datetime.now().isoformat(timespec="seconds")}
        bat = self._path(s["id"], "bat")
        log = self._path(s["id"], "log")
        # Görev, proje klasöründe ve sunucuyla aynı Python ile çalışır; çıktısı .log dosyasına eklenir.
        bat.write_text(
            "@echo off\r\nchcp 65001 >nul\r\n"
            f"cd /d \"{self.root}\"\r\n"
            f"\"{sys.executable}\" -m autotest.schedule run {s['id']} >> \"{log}\" 2>&1\r\n",
            encoding="utf-8",
        )
        atomic_write_text(self._path(s["id"]), json.dumps(s, ensure_ascii=False, indent=2))
        args = ["/Create", "/F", "/TN", task_name(s), "/TR", f"\"{bat}\"", "/ST", s["time"]]
        args += ["/SC", "WEEKLY", "/D", s["weekday"]] if s["frequency"] == "weekly" else ["/SC", "DAILY"]
        try:
            proc = _schtasks(args)
            if proc.returncode != 0:
                raise SchedulerUnavailable((proc.stderr or proc.stdout).strip() or "Görev oluşturulamadı.")
        except (SchedulerUnavailable, OSError, subprocess.TimeoutExpired) as exc:
            self._remove_files(s["id"])
            raise SchedulerUnavailable(str(exc)) from exc
        return {**s, "description": describe(s)}

    def delete(self, sid: str) -> None:
        s = self.get(sid)
        try:
            proc = _schtasks(["/Delete", "/F", "/TN", task_name(s)])
            # Görev zaten elle silinmişse dosyaları yine de temizle.
            if proc.returncode != 0 and "cannot find" not in (proc.stderr + proc.stdout).lower() \
                    and "bulunamıyor" not in (proc.stderr + proc.stdout).lower():
                raise SchedulerUnavailable((proc.stderr or proc.stdout).strip() or "Görev silinemedi.")
        except SchedulerUnavailable:
            raise
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise SchedulerUnavailable(str(exc)) from exc
        self._remove_files(sid)

    def _remove_files(self, sid: str) -> None:
        for ext in ("json", "bat"):
            p = self._path(sid, ext)
            if p.exists():
                p.unlink()

    def record_run(self, sid: str, run_id: str) -> None:
        s = self.get(sid)
        s["last_run_id"] = run_id
        s["last_run_at"] = datetime.now().isoformat(timespec="seconds")
        atomic_write_text(self._path(sid), json.dumps(s, ensure_ascii=False, indent=2))


def run_now(store: ScheduleStore, manager, sid: str, wait: bool = True) -> dict:
    """Zamanlanmış bir kontrolü hemen çalıştırır (görev zamanlayıcı da bunu çağırır)."""
    s = store.get(sid)
    meta = manager.start_checks(s["url"], s["checks"], s.get("params", {}), s.get("browser", "chromium"), False,
                                s.get("max_pages", 1), wait=wait, pdf=s.get("pdf", False))
    store.record_run(sid, meta["id"])
    return meta


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    from autotest.runs import PROJECT_ROOT, AlreadyRunning, RunManager  # noqa: PLC0415

    store = ScheduleStore(PROJECT_ROOT / "schedules", PROJECT_ROOT)
    args = sys.argv[1:]
    if args[:1] == ["list"]:
        for s in store.list():
            print(f"{s['id']}  {s['name']}  ({s['description']})  {s['url']}")
        return 0
    if len(args) == 2 and args[0] == "run":
        print(f"[{datetime.now():%Y-%m-%d %H:%M}] Zamanlanmış kontrol başlıyor: {args[1]}")
        try:
            meta = run_now(store, RunManager(PROJECT_ROOT / "runs", mark_interrupted=False), args[1])
        except KeyError:
            print("Zamanlanmış kontrol bulunamadı.", file=sys.stderr)
            return 2
        except AlreadyRunning:
            print("Başka bir çalıştırma sürüyor; bu sefer atlandı.", file=sys.stderr)
            return 1
        print(f"Bitti: {meta['id']} ({meta['status']})")
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main())
