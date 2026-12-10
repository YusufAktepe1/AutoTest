"""Test çalıştırmalarını arka planda başlatan ve diskte saklayan yönetici.

Her çalıştırma `runs/<id>/` klasöründe tutulur:
    meta.json      durum, parametreler, zamanlar, çıkış kodu
    log.txt        pytest çıktısı
    results.json   AutoTest eklentisinin ürettiği sonuçlar
    index.html     HTML rapor
    screenshots/   ekran görüntüleri
"""
from __future__ import annotations

import json
import os
import re
import secrets
import subprocess
import sys
import threading
import time
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path

from autotest.fsutil import atomic_write_text

PROJECT_ROOT = Path(__file__).resolve().parent.parent
BROWSERS = ("chromium", "firefox", "webkit")
RUN_ID_RE = re.compile(r"^\d{8}-\d{6}-[0-9a-f]{4}$")


@dataclass
class RunMeta:
    id: str
    status: str  # running | passed | failed | interrupted
    browser: str
    target_url: str | None
    headed: bool
    tests: list[str]
    started_at: str
    finished_at: str | None = None
    exit_code: int | None = None
    summary: dict = field(default_factory=dict)
    kind: str = "tests"  # tests (pytest paketi) | site (kontrol kataloğu)
    checks: list[str] = field(default_factory=list)
    max_pages: int = 1  # site kontrolünde taranacak en fazla sayfa
    scenario_id: str = ""  # kodsuz senaryo çalıştırmasında senaryonun kimliği
    scenario_name: str = ""
    # Oluşturulma anı (saniyenin altına kadar). Kimlik saniye hassasiyetinde ve sonu rastgele olduğu için
    # aynı saniyede başlayan çalıştırmalar yalnızca kimlikle doğru sıralanamaz.
    created: float = 0.0


class AlreadyRunning(Exception):
    pass


def collect_tests(root: Path = PROJECT_ROOT) -> list[str]:
    """pytest --collect-only ile test kimliklerini (nodeid) döndürür."""
    proc = subprocess.run(
        [sys.executable, "-m", "pytest", "--collect-only", "-q", "-p", "no:cacheprovider", "tests"],
        cwd=root, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120,
    )
    ids = [line.strip() for line in proc.stdout.splitlines() if "::" in line and not line.startswith(" ")]
    if proc.returncode not in (0, 5) or (proc.returncode == 0 and not ids):
        raise RuntimeError(f"Testler listelenemedi:\n{proc.stdout[-2000:]}\n{proc.stderr[-2000:]}")
    # Windows yol ayracını yalnızca dosya kısmında düzelt; parametre kimliklerindeki "ş" gibi kaçışlar korunmalı.
    return [path.replace("\\", "/") + "::" + rest for path, rest in (i.split("::", 1) for i in ids)]


class RunManager:
    def __init__(self, runs_dir: Path, root: Path = PROJECT_ROOT, mark_interrupted: bool = True):
        self.runs_dir = runs_dir
        self.root = root
        self.runs_dir.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._active: str | None = None
        # Zamanlanmış görev gibi ikinci bir süreç, sunucunun süren çalıştırmalarını "yarıda kaldı" saymamalı.
        if mark_interrupted:
            self._mark_interrupted()

    # ------------------------------------------------------------------ disk
    def _dir(self, run_id: str) -> Path:
        if not RUN_ID_RE.match(run_id):
            raise KeyError(run_id)
        return self.runs_dir / run_id

    def _write_meta(self, meta: RunMeta) -> None:
        atomic_write_text(self._dir(meta.id) / "meta.json", json.dumps(asdict(meta), ensure_ascii=False, indent=2))

    def _read_meta(self, run_id: str) -> RunMeta:
        path = self._dir(run_id) / "meta.json"
        if not path.exists():
            raise KeyError(run_id)
        return RunMeta(**json.loads(path.read_text(encoding="utf-8")))

    def _mark_interrupted(self) -> None:
        """Sunucu kapanırken yarım kalan çalıştırmaları işaretle."""
        for meta_path in self.runs_dir.glob("*/meta.json"):
            meta = self._read_meta(meta_path.parent.name)
            if meta.status == "running":
                meta.status = "interrupted"
                self._write_meta(meta)

    # ------------------------------------------------------------------ sorgular
    def list(self) -> list[dict]:
        metas = []
        for p in self.runs_dir.glob("*/meta.json"):
            try:
                metas.append(asdict(self._read_meta(p.parent.name)))
            except (KeyError, ValueError, TypeError):
                continue
        return sorted(metas, key=self._order, reverse=True)

    @staticmethod
    def _order(m: dict) -> tuple:
        return m["id"][:15], m.get("created") or 0.0, m["id"]

    def get(self, run_id: str) -> dict:
        meta = self._read_meta(run_id)
        d = self._dir(run_id)
        results_path = d / "results.json"
        results, comparison = [], None
        if results_path.exists():
            try:
                data = json.loads(results_path.read_text(encoding="utf-8"))
                results = data["results"]
                comparison = data.get("meta", {}).get("comparison")
            except (OSError, ValueError, KeyError):
                results = []  # dosya o an yazılıyor olabilir; bir sonraki sorguda gelir
        log_path = d / "log.txt"
        log = log_path.read_text(encoding="utf-8", errors="replace")[-20000:] if log_path.exists() else ""
        return {**asdict(meta), "results": results, "log": log, "comparison": comparison}

    def pdf(self, run_id: str) -> Path:
        """Çalıştırmanın HTML raporunu PDF'e çevirir (bir kez; sonra diskteki kopya kullanılır)."""
        meta = self._read_meta(run_id)
        d = self._dir(run_id)
        html, pdf = d / "index.html", d / "rapor.pdf"
        if meta.status == "running" or not html.exists():
            raise FileNotFoundError("Rapor henüz hazır değil; çalıştırma bitince tekrar deneyin.")
        if pdf.exists() and pdf.stat().st_mtime >= html.stat().st_mtime:
            return pdf
        env = {**os.environ, "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"}
        proc = subprocess.run([sys.executable, "-m", "autotest.pdf", str(d)], cwd=self.root, capture_output=True,
                              text=True, encoding="utf-8", errors="replace", timeout=180, env=env)
        if proc.returncode != 0 or not pdf.exists():
            raise RuntimeError((proc.stderr or proc.stdout).strip().splitlines()[-1] if (proc.stderr or proc.stdout)
                               else "PDF oluşturulamadı.")
        return pdf

    def previous_site_run(self, url: str, before_id: str) -> str | None:
        """Aynı adrese yapılmış, `before_id`'den önce tamamlanmış en son site kontrolünün kimliği."""
        runs = self.list()  # en yeni önce
        ids = [m["id"] for m in runs]
        older = runs[ids.index(before_id) + 1:] if before_id in ids else [m for m in runs if m["id"] < before_id]
        for m in older:
            if (m.get("kind") == "site" and m.get("target_url") == url
                    and m["status"] in ("passed", "failed") and (self.runs_dir / m["id"] / "results.json").exists()):
                return m["id"]
        return None

    @property
    def active(self) -> str | None:
        return self._active

    # ------------------------------------------------------------------ çalıştırma
    def _new_run(self, **fields) -> tuple[RunMeta, Path]:
        with self._lock:
            if self._active:
                raise AlreadyRunning(self._active)
            run_id = f"{datetime.now():%Y%m%d-%H%M%S}-{secrets.token_hex(2)}"
            run_dir = self._dir(run_id)
            run_dir.mkdir(parents=True)
            meta = RunMeta(id=run_id, status="running", started_at=datetime.now().isoformat(timespec="seconds"),
                           created=time.time(), **fields)
            self._write_meta(meta)
            self._active = run_id
        return meta, run_dir

    def start(self, tests: list[str], browser: str, target_url: str | None, headed: bool) -> dict:
        """pytest test paketini çalıştırır."""
        meta, run_dir = self._new_run(browser=browser, target_url=target_url, headed=headed, tests=tests)
        cmd = [sys.executable, "-m", "pytest", "-p", "no:cacheprovider", "-q", "--color=no", "--tb=short",
               "--browser-name", browser, "--report-dir", str(run_dir)]
        if target_url:
            cmd += ["--target-url", target_url]
        if headed:
            cmd.append("--headed")
        cmd += ["--", *(tests or ["tests"])]  # "--": test kimlikleri seçenek olarak yorumlanmasın
        threading.Thread(target=self._run, args=(meta, cmd, run_dir), daemon=True).start()
        return asdict(meta)

    def start_checks(self, url: str, checks: list[str], params: dict, browser: str, headed: bool,
                     max_pages: int = 1, wait: bool = False, pdf: bool = False) -> dict:
        """Kontrol kataloğundan seçilen kontrolleri bir siteye uygular."""
        meta, run_dir = self._new_run(browser=browser, target_url=url, headed=headed, tests=[],
                                      kind="site", checks=checks, max_pages=max_pages)
        cmd = [sys.executable, "-m", "autotest.checks", f"--url={url}", f"--checks={','.join(checks)}",
               f"--params-json={json.dumps(params, ensure_ascii=False)}", "--browser-name", browser,
               "--report-dir", str(run_dir), f"--max-pages={int(max_pages)}"]
        previous = self.previous_site_run(url, meta.id)
        if previous:
            cmd.append(f"--baseline={self.runs_dir / previous / 'results.json'}")
        if headed:
            cmd.append("--headed")
        if pdf:
            cmd.append("--pdf")
        if wait:  # zamanlanmış görev: bitene kadar bekle
            self._run(meta, cmd, run_dir)
        else:
            threading.Thread(target=self._run, args=(meta, cmd, run_dir), daemon=True).start()
        return asdict(meta)

    def start_scenario(self, scenario: dict, browser: str, headed: bool) -> dict:
        """Kodsuz bir senaryoyu çalıştırır; senaryonun o anki hali çalıştırma klasörüne kopyalanır."""
        meta, run_dir = self._new_run(browser=browser, target_url=scenario["start_url"], headed=headed, tests=[],
                                      kind="scenario", scenario_id=scenario.get("id", ""),
                                      scenario_name=scenario["name"])
        path = run_dir / "scenario.json"
        atomic_write_text(path, json.dumps(scenario, ensure_ascii=False, indent=2))
        cmd = [sys.executable, "-m", "autotest.scenarios", f"--file={path}", "--browser-name", browser,
               "--report-dir", str(run_dir)]
        if headed:
            cmd.append("--headed")
        threading.Thread(target=self._run, args=(meta, cmd, run_dir), daemon=True).start()
        return asdict(meta)

    def _run(self, meta: RunMeta, cmd: list[str], run_dir: Path) -> None:
        try:
            with open(run_dir / "log.txt", "w", encoding="utf-8") as log:
                env = {**os.environ, "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"}
                proc = subprocess.run(cmd, cwd=self.root, stdout=log, stderr=subprocess.STDOUT, env=env)
            meta.exit_code = proc.returncode
            meta.status = "passed" if proc.returncode == 0 else "failed"
        except Exception as exc:  # pragma: no cover - beklenmeyen hata
            (run_dir / "log.txt").open("a", encoding="utf-8").write(f"\nAutoTest hatası: {exc}\n")
            meta.status = "failed"
        finally:
            meta.finished_at = datetime.now().isoformat(timespec="seconds")
            meta.summary = self._summary(run_dir)
            self._write_meta(meta)
            with self._lock:
                self._active = None

    @staticmethod
    def _summary(run_dir: Path) -> dict:
        path = run_dir / "results.json"
        if not path.exists():
            return {}
        try:
            results = json.loads(path.read_text(encoding="utf-8"))["results"]
        except (ValueError, KeyError):
            return {}
        out: dict[str, int] = {"total": len(results)}
        for r in results:
            out[r["outcome"]] = out.get(r["outcome"], 0) + 1
        return out
