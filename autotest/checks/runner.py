"""Seçilen kontrolleri bir siteye karşı çalıştırır ve sonuçları test raporlarıyla aynı
biçimde (results.json + index.html) yazar; böylece arayüz ve rapor ikisini de gösterebilir."""
from __future__ import annotations

import json
import time
from datetime import datetime
from pathlib import Path

from playwright.sync_api import sync_playwright

from autotest.checks.base import ERROR, REGISTRY, SKIPPED, CheckContext, CheckResult
from autotest.fsutil import atomic_write_text
from autotest.report import write_reports

# kontrollerin modüle kaydolması için içe aktarılır
from autotest.checks import catalog  # noqa: F401


def _record(cdef, result: CheckResult, duration: float, url: str) -> dict:
    return {
        "nodeid": f"check::{cdef.id}",
        "name": cdef.title,
        "module": cdef.category,
        "outcome": result.outcome,
        "duration": round(duration, 3),
        "error": result.details_text(),
        "screenshot": result.screenshot,
        "url": url,
        "extra": {"summary": result.summary, "check_id": cdef.id},
    }


def run_checks(url: str, check_ids: list[str], params: dict[str, dict[str, str]], report_dir: Path,
               browser_name: str = "chromium", headed: bool = False, log=print) -> list[dict]:
    unknown = [c for c in check_ids if c not in REGISTRY]
    if unknown:
        raise ValueError(f"Bilinmeyen kontrol: {', '.join(unknown)}")
    report_dir.mkdir(parents=True, exist_ok=True)
    started = time.time()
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
        console_errors: list[str] = []
        page_errors: list[str] = []
        failed_resources: list[str] = []
        page.on("console", lambda m: console_errors.append(m.text) if m.type == "error" else None)
        page.on("pageerror", lambda e: page_errors.append(str(e)))
        page.on("requestfailed", lambda r: failed_resources.append(f"{r.url} ({r.failure})")
                if r.resource_type != "document" else None)
        page.on("response", lambda r: failed_resources.append(f"{r.url} → HTTP {r.status}")
                if r.status >= 400 and r.request.resource_type != "document" else None)

        log(f"Sayfa yükleniyor: {url}")
        response, load_error, load_seconds = None, None, None
        t0 = time.time()
        try:
            response = page.goto(url, wait_until="load", timeout=30_000)
            load_seconds = time.time() - t0
        except Exception as exc:
            load_error = str(exc).splitlines()[0]
            log(f"Sayfa açılamadı: {load_error}")

        ctx = CheckContext(
            url=url, browser=browser, page=None if load_error else page, response=response,
            load_error=load_error, load_seconds=load_seconds, console_errors=console_errors,
            page_errors=page_errors, failed_resources=failed_resources, report_dir=str(report_dir),
            params={},
        )

        for cid in check_ids:
            cdef = REGISTRY[cid]
            ctx.params = params.get(cid, {})
            t = time.time()
            if cdef.needs_page and ctx.page is None:
                result = CheckResult(SKIPPED, "Sayfa açılamadığı için atlandı.")
            else:
                try:
                    result = cdef.func(ctx)
                except Exception as exc:
                    result = CheckResult(ERROR, "Kontrol çalışırken beklenmeyen bir hata oluştu.",
                                         [str(exc).splitlines()[0] if str(exc) else repr(exc)])
            results.append(_record(cdef, result, time.time() - t, url))
            log(f"[{result.outcome}] {cdef.title}: {result.summary}")
            progress()

        context.close()
        browser.close()

    meta = {
        "started_at": datetime.fromtimestamp(started).isoformat(timespec="seconds"),
        "duration": round(time.time() - started, 2),
        "browser": browser_name,
        "target": url,
    }
    write_reports(report_dir, results, meta)
    log(f"AutoTest raporu: {(report_dir / 'index.html').resolve()}")
    return results
