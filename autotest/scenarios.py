"""Kodsuz senaryolar: kullanıcının arayüzde adım adım kurduğu testler.

Bir senaryo; başlangıç adresi ve "şuraya tıkla", "şuraya yaz", "şu metin görünmeli" gibi
adımlardan oluşur. Hedefler kullanıcının ekranda gördüğü metinle (düğme yazısı, alan etiketi,
ipucu metni) ya da isteğe bağlı olarak bir CSS seçiciyle yazılır.

Senaryolar `scenarios/<id>.json` dosyalarında saklanır (git'e girmez). Çalıştırma sonuçları test
raporlarıyla aynı biçimdedir (her adım bir sonuç satırı).

Komut satırı:  python -m autotest.scenarios --file=senaryo.json --report-dir=reports/senaryo
"""
from __future__ import annotations

import argparse
import json
import re
import secrets
import sys
import time
from datetime import datetime
from pathlib import Path
from urllib.parse import urljoin, urlparse

from autotest.fsutil import atomic_write_text

STEP_TIMEOUT_MS = 10_000
MAX_STEPS = 50
SECRET_MASK = "••••••"
KEYS = ["Enter", "Tab", "Escape", "ArrowDown", "ArrowUp", "Space", "Backspace"]

# kimlik → (etiket, hedef alanının etiketi ya da None, değer alanının etiketi ya da None, açıklama)
ACTIONS: dict[str, tuple[str, str | None, str | None, str]] = {
    "goto": ("Sayfaya git", "Adres ya da yol", None, "ör. /iletisim ya da https://site.com/sepet"),
    "click": ("Tıkla", "Düğme ya da bağlantı", None, "Ekranda görünen yazıyı girin, ör. Giriş"),
    "fill": ("Yaz", "Alan", "Yazılacak metin", "Alanın etiketini ya da içindeki ipucu yazısını girin, ör. E-posta"),
    "select": ("Listeden seç", "Açılır liste", "Seçenek", "Listenin etiketi ve seçilecek seçeneğin yazısı"),
    "check": ("Kutuyu işaretle", "Onay kutusu", None, "Kutunun yanındaki yazı, ör. Beni hatırla"),
    "press": ("Tuşa bas", None, "Tuş", "Enter, Tab, Escape…"),
    "wait": ("Bekle", None, "Saniye", "En fazla 10 saniye"),
    "expect_text": ("Metin görünmeli", None, "Metin", "Sayfada bu yazı görünmüyorsa adım başarısız olur"),
    "expect_no_text": ("Metin görünmemeli", None, "Metin", "Ör. bir hata mesajının çıkmadığını doğrulamak için"),
    "expect_visible": ("Öğe görünmeli", "Öğe", None, "Düğme, bağlantı ya da yazı"),
    "expect_url": ("Adres şunu içermeli", None, "Adres parçası", "ör. /panel"),
    "expect_title": ("Sayfa başlığı şunu içermeli", None, "Başlık parçası", "Tarayıcı sekmesindeki başlık"),
    "screenshot": ("Ekran görüntüsü al", None, None, "O anki ekranın görüntüsünü rapora ekler"),
}


class StepError(Exception):
    """Kullanıcıya gösterilecek, sade Türkçe bir adım hatası."""


# ---------------------------------------------------------------- doğrulama
def validate(data: dict) -> dict:
    """Senaryoyu doğrular ve temizlenmiş halini döndürür; hata varsa ValueError (Türkçe mesaj)."""
    name = str(data.get("name", "")).strip()
    if not name or len(name) > 100:
        raise ValueError("Senaryo adı 1–100 karakter olmalı.")
    start = str(data.get("start_url", "")).strip()
    u = urlparse(start)
    if u.scheme not in ("http", "https") or not u.netloc:
        raise ValueError("Başlangıç adresi http:// veya https:// ile başlamalı.")
    steps = data.get("steps") or []
    if not isinstance(steps, list) or not 1 <= len(steps) <= MAX_STEPS:
        raise ValueError(f"Senaryoda 1 ile {MAX_STEPS} arasında adım olmalı.")
    clean = []
    for i, s in enumerate(steps, 1):
        action = str(s.get("action", ""))
        if action not in ACTIONS:
            raise ValueError(f"{i}. adım: bilinmeyen işlem \"{action}\".")
        _, target_label, value_label, _ = ACTIONS[action]
        target = str(s.get("target", "")).strip()
        value = str(s.get("value", ""))
        if len(target) > 300 or len(value) > 1000:
            raise ValueError(f"{i}. adım çok uzun.")
        if target_label and not target:
            raise ValueError(f"{i}. adım ({ACTIONS[action][0]}): \"{target_label}\" boş olamaz.")
        if value_label and not value.strip() and action not in ("fill",):
            raise ValueError(f"{i}. adım ({ACTIONS[action][0]}): \"{value_label}\" boş olamaz.")
        if action == "goto":
            dest = urlparse(urljoin(start, target))
            if dest.scheme not in ("http", "https"):
                raise ValueError(f"{i}. adım: adres http:// veya https:// olmalı.")
        if action == "press" and value not in KEYS:
            raise ValueError(f"{i}. adım: tuş şunlardan biri olmalı: {', '.join(KEYS)}.")
        if action == "wait":
            try:
                secs = float(value.replace(",", "."))
            except ValueError:
                raise ValueError(f"{i}. adım: bekleme süresi sayı olmalı.") from None
            if not 0 < secs <= 10:
                raise ValueError(f"{i}. adım: bekleme 0 ile 10 saniye arasında olmalı.")
        clean.append({"action": action, "target": target, "value": value,
                      "secret": bool(s.get("secret")) and action == "fill"})
    return {"name": name, "start_url": start, "steps": clean}


def describe(step: dict) -> str:
    """Adımı sade bir cümleyle anlatır (parola gibi gizli değerler maskelenir)."""
    a, t, v = step["action"], step.get("target", ""), step.get("value", "")
    shown = SECRET_MASK if step.get("secret") else v
    return {
        "goto": f"\"{t}\" sayfasına git",
        "click": f"\"{t}\" öğesine tıkla",
        "fill": f"\"{t}\" alanına \"{shown}\" yaz" if v else f"\"{t}\" alanını temizle",
        "select": f"\"{t}\" listesinden \"{v}\" seç",
        "check": f"\"{t}\" kutusunu işaretle",
        "press": f"{v} tuşuna bas",
        "wait": f"{v} saniye bekle",
        "expect_text": f"\"{v}\" yazısı görünmeli",
        "expect_no_text": f"\"{v}\" yazısı görünmemeli",
        "expect_visible": f"\"{t}\" görünmeli",
        "expect_url": f"Adres \"{v}\" içermeli",
        "expect_title": f"Sayfa başlığı \"{v}\" içermeli",
        "screenshot": "Ekran görüntüsü al",
    }[a]


# ---------------------------------------------------------------- saklama
class ScenarioStore:
    ID_RE = re.compile(r"^[0-9a-f]{12}$")

    def __init__(self, directory: Path):
        self.dir = directory
        self.dir.mkdir(parents=True, exist_ok=True)

    def _path(self, sid: str) -> Path:
        if not self.ID_RE.match(sid):
            raise KeyError(sid)
        return self.dir / f"{sid}.json"

    def list(self) -> list[dict]:
        items = []
        for p in self.dir.glob("*.json"):
            try:
                items.append(json.loads(p.read_text(encoding="utf-8")))
            except (OSError, ValueError):
                continue
        return sorted(items, key=lambda s: s.get("updated_at", ""), reverse=True)

    def get(self, sid: str) -> dict:
        path = self._path(sid)
        if not path.exists():
            raise KeyError(sid)
        return json.loads(path.read_text(encoding="utf-8"))

    def save(self, data: dict, sid: str | None = None) -> dict:
        clean = validate(data)
        now = datetime.now().isoformat(timespec="seconds")
        if sid:
            old = self.get(sid)
            item = {**old, **clean, "updated_at": now}
        else:
            item = {"id": secrets.token_hex(6), **clean, "created_at": now, "updated_at": now}
        atomic_write_text(self._path(item["id"]), json.dumps(item, ensure_ascii=False, indent=2))
        return item

    def delete(self, sid: str) -> None:
        path = self._path(sid)
        if not path.exists():
            raise KeyError(sid)
        path.unlink()


# ---------------------------------------------------------------- çalıştırma
def _is_css(t: str) -> bool:
    return t.startswith(("css=", "xpath=", "#", ".", "[", "//")) or bool(re.match(r"^[a-z][a-z0-9-]*[#.\[]", t))


def _css(page, t: str):
    return page.locator(t[4:] if t.startswith("css=") else t)


def _pick(candidates: list, what: str):
    """Adaylardan ilk eşleşeni önceliğe göre seçer (DOM sırasına göre değil).

    Örneğin "Giriş" için önce tam adı "Giriş" olan düğme, sonra bağlantı, en son "Giriş yap" gibi
    içinde "Giriş" geçen bir yazı seçilir. Öğe sonradan beliriyorsa en fazla STEP_TIMEOUT_MS beklenir.
    """
    union = candidates[0]
    for c in candidates[1:]:
        union = union.or_(c)
    _visible(union.first, what)
    for c in candidates:
        visible = c.locator("visible=true")
        if visible.count():
            return visible.first
    return union.first


def _clickable(page, t: str, what: str):
    if _is_css(t):
        loc = _css(page, t).first
        _visible(loc, what)
        return loc
    return _pick([
        page.get_by_role("button", name=t, exact=True), page.get_by_role("link", name=t, exact=True),
        page.get_by_role("button", name=t), page.get_by_role("link", name=t),
        page.get_by_label(t, exact=True), page.get_by_text(t, exact=True), page.get_by_label(t), page.get_by_text(t),
    ], what)


def _field(page, t: str, what: str):
    if _is_css(t):
        loc = _css(page, t).first
        _visible(loc, what)
        return loc
    quoted = t.replace("\\", "\\\\").replace('"', '\\"')
    return _pick([page.get_by_label(t, exact=True), page.get_by_label(t), page.get_by_placeholder(t),
                  page.locator(f'[name="{quoted}"]')], what)


def _visible(locator, what: str) -> None:
    try:
        locator.wait_for(state="visible", timeout=STEP_TIMEOUT_MS)
    except Exception:
        raise StepError(f"{what} bulunamadı: {STEP_TIMEOUT_MS // 1000} saniye içinde sayfada görünmedi. Yazımı "
                        f"ekrandakiyle karşılaştırın; gerekirse CSS seçici kullanın (ör. #giris-dugmesi).") from None


def _run_step(page, step: dict, start_url: str) -> None:
    from playwright.sync_api import expect  # noqa: PLC0415

    a, t, v = step["action"], step.get("target", ""), step.get("value", "")
    if a == "goto":
        dest = urljoin(page.url if page.url.startswith("http") else start_url, t)
        resp = page.goto(dest, wait_until="load", timeout=30_000)
        if resp and resp.status >= 400:
            raise StepError(f"Sayfa açıldı ama sunucu hata döndürdü: HTTP {resp.status} ({dest})")
    elif a == "click":
        loc = _clickable(page, t, f"\"{t}\" düğmesi ya da bağlantısı")
        loc.click(timeout=STEP_TIMEOUT_MS)
        try:
            page.wait_for_load_state("load", timeout=STEP_TIMEOUT_MS)
        except Exception:
            pass
    elif a == "fill":
        loc = _field(page, t, f"\"{t}\" alanı")
        loc.fill(v, timeout=STEP_TIMEOUT_MS)
    elif a == "select":
        loc = _field(page, t, f"\"{t}\" listesi")
        try:
            loc.select_option(label=v, timeout=STEP_TIMEOUT_MS)
        except Exception:
            raise StepError(f"\"{t}\" listesinde \"{v}\" seçeneği bulunamadı.") from None
    elif a == "check":
        loc = (_css(page, t).first if _is_css(t)
               else _pick([page.get_by_label(t, exact=True), page.get_by_label(t)], f"\"{t}\" kutusu"))
        _visible(loc, f"\"{t}\" kutusu")
        loc.check(timeout=STEP_TIMEOUT_MS)
    elif a == "press":
        page.keyboard.press(v)
        try:
            page.wait_for_load_state("load", timeout=STEP_TIMEOUT_MS)
        except Exception:
            pass
    elif a == "wait":
        page.wait_for_timeout(float(v.replace(",", ".")) * 1000)
    elif a == "expect_text":
        try:
            expect(page.get_by_text(v).first).to_be_visible(timeout=STEP_TIMEOUT_MS)
        except AssertionError:
            raise StepError(f"\"{v}\" yazısı sayfada görünmedi ({STEP_TIMEOUT_MS // 1000} saniye beklendi).") from None
    elif a == "expect_no_text":
        try:
            expect(page.get_by_text(v).locator("visible=true")).to_have_count(0, timeout=3_000)
        except AssertionError:
            raise StepError(f"\"{v}\" yazısı sayfada görünüyor; görünmemesi bekleniyordu.") from None
    elif a == "expect_visible":
        _clickable(page, t, f"\"{t}\"")
    elif a == "expect_url":
        try:
            page.wait_for_url(lambda u: v in u, timeout=STEP_TIMEOUT_MS)
        except Exception:
            raise StepError(f"Adres \"{v}\" içermiyor. Şu anki adres: {page.url}") from None
    elif a == "expect_title":
        try:
            expect(page).to_have_title(re.compile(re.escape(v), re.I), timeout=STEP_TIMEOUT_MS)
        except AssertionError:
            raise StepError(f"Sayfa başlığı \"{v}\" içermiyor. Şu anki başlık: \"{page.title()}\"") from None
    elif a == "screenshot":
        pass  # her adımdan sonra zaten ekran görüntüsü alınır


def run_scenario(scenario: dict, report_dir: Path, browser_name: str = "chromium", headed: bool = False,
                 log=print) -> list[dict]:
    from playwright.sync_api import sync_playwright  # noqa: PLC0415

    from autotest.report import write_reports  # noqa: PLC0415

    scenario = validate(scenario)
    report_dir.mkdir(parents=True, exist_ok=True)
    (report_dir / "screenshots").mkdir(exist_ok=True)
    started = time.time()
    steps = [{"action": "goto", "target": scenario["start_url"], "value": "", "secret": False}] + scenario["steps"]
    results: list[dict] = []

    def progress() -> None:
        try:
            atomic_write_text(report_dir / "results.json",
                              json.dumps({"meta": {"partial": True}, "results": results}, ensure_ascii=False))
        except OSError:
            pass

    with sync_playwright() as pw:
        browser = getattr(pw, browser_name).launch(headless=not headed)
        context = browser.new_context(viewport={"width": 1280, "height": 800}, locale="tr-TR")
        page = context.new_page()
        failed = False
        for i, step in enumerate(steps):
            title = "Başlangıç sayfasını aç" if i == 0 else f"{i}. {describe(step)}"
            record = {"nodeid": f"scenario::{i:02d}", "name": title, "module": scenario["name"], "outcome": "skipped",
                      "duration": 0.0, "error": "", "screenshot": "", "url": "",
                      "extra": {"step": i, "action": step["action"], "summary": ""}}
            if failed:
                record["extra"]["summary"] = "Önceki adım başarısız olduğu için çalıştırılmadı."
                results.append(record)
                continue
            t = time.time()
            try:
                _run_step(page, step, scenario["start_url"])
                record["outcome"] = "passed"
            except StepError as exc:
                record["outcome"], record["error"] = "failed", str(exc)
            except Exception as exc:  # beklenmeyen Playwright hatası
                record["outcome"] = "failed"
                record["error"] = "Adım tamamlanamadı: " + (str(exc).splitlines()[0] if str(exc) else repr(exc))
            record["duration"] = round(time.time() - t, 3)
            record["url"] = page.url
            rel = f"screenshots/adim-{i:02d}.png"
            try:
                page.screenshot(path=str(report_dir / rel), full_page=step["action"] == "screenshot")
                record["screenshot"] = rel
            except Exception:
                pass
            failed = record["outcome"] == "failed"
            log(f"[{record['outcome']}] {title}" + (f" — {record['error']}" if record["error"] else ""))
            results.append(record)
            progress()
        context.close()
        browser.close()

    meta = {
        "started_at": datetime.fromtimestamp(started).isoformat(timespec="seconds"),
        "duration": round(time.time() - started, 2),
        "browser": browser_name,
        "target": scenario["start_url"],
        "scenario": scenario["name"],
    }
    write_reports(report_dir, results, meta)
    log(f"AutoTest raporu: {(report_dir / 'index.html').resolve()}")
    return results


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    p = argparse.ArgumentParser(prog="python -m autotest.scenarios", description="Kodsuz bir senaryoyu çalıştırır.")
    p.add_argument("--file", required=True, help="Senaryo JSON dosyası")
    p.add_argument("--browser-name", default="chromium", choices=["chromium", "firefox", "webkit"])
    p.add_argument("--headed", action="store_true")
    p.add_argument("--report-dir", default="reports/senaryo")
    a = p.parse_args()
    try:
        scenario = json.loads(Path(a.file).read_text(encoding="utf-8"))
        results = run_scenario(scenario, Path(a.report_dir), a.browser_name, a.headed)
    except (OSError, ValueError) as exc:
        p.error(str(exc))
    return 1 if any(r["outcome"] == "failed" for r in results) else 0


if __name__ == "__main__":
    sys.exit(main())
