"""Seçilen kontrolleri bir siteye karşı çalıştırır ve sonuçları test raporlarıyla aynı
biçimde (results.json + index.html) yazar; böylece arayüz ve rapor ikisini de gösterebilir.

`max_pages` 1 ise yalnızca verilen sayfa kontrol edilir. Daha büyükse site taranır: sayfalar
bağlantılardan ve site haritasından bulunur, her sayfada kontroller çalışır, sonuçlar kontrol
başına birleştirilir ve bir "Site geneli" kaydı eklenir.
"""
from __future__ import annotations

import json
import time
from dataclasses import asdict
from datetime import datetime
from pathlib import Path

from playwright.sync_api import sync_playwright

from autotest.checks.base import (
    ERR, ERROR, LEVEL_ORDER, REGISTRY, CheckContext, CheckDef, CheckResult, Finding, skipped,
)
from autotest.checks.mark import mark_problems
from autotest.fsutil import atomic_write_text
from autotest.report import write_reports

# kontrollerin modüle kaydolması için içe aktarılır
from autotest.checks import axe, catalog, seo  # noqa: F401
from autotest.checks.crawl import (
    MAX_PAGES_LIMIT, PAGE_DELAY, PAGE_INFO_SCRIPT, SITE_LINK_BUDGET, Discovery, merge_check, normalize,
    page_entry, site_overview,
)


def _record(cdef: CheckDef, result: CheckResult, duration: float, url: str) -> dict:
    return {
        "nodeid": f"check::{cdef.id}",
        "name": cdef.title,
        "module": cdef.category,
        "outcome": result.outcome,
        "duration": round(duration, 3),
        "error": result.details_text(),
        "screenshot": result.screenshot,
        "url": url,
        "extra": {
            "summary": result.summary,
            "check_id": cdef.id,
            "score": result.score,
            "description": cdef.description,
            "marked": [{"page": "", "path": result.marked}] if result.marked else [],
            # sorunlar önce: hata, uyarı, bilgi, iyi
            "findings": [asdict(f) for f in sorted(result.findings, key=lambda f: -LEVEL_ORDER.index(f.level))],
        },
    }


def _run_one(cdef: CheckDef, ctx: CheckContext) -> CheckResult:
    if cdef.needs_page and ctx.page is None:
        return skipped("Sayfa açılamadığı için atlandı.")
    try:
        result = cdef.func(ctx)
        if not result.marked and ctx.page is not None:
            mark_problems(ctx, ctx.page, result, cdef.id)
        return result
    except Exception as exc:
        message = str(exc).splitlines()[0] if str(exc) else repr(exc)
        return CheckResult("Kontrol çalışırken beklenmeyen bir hata oluştu.", [Finding(
            ERR, "Kontrol tamamlanamadı", message,
            why="Bu, sitenizdeki bir sorundan değil, kontrolün kendisinden kaynaklanıyor olabilir.",
            fix="Kontrolü tekrar çalıştırın; sorun sürerse AutoTest'e hata kaydı açın.",
        )], forced_outcome=ERROR)


def _open(browser, url: str, report_dir: Path, site: dict, slug: str, log):
    """Sayfayı yeni bir bağlamda açar ve olay dinleyicileriyle birlikte bir CheckContext döndürür."""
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
        params={}, site=site, slug=slug,
    )
    return ctx, context


def run_checks(url: str, check_ids: list[str], params: dict[str, dict[str, str]], report_dir: Path,
               browser_name: str = "chromium", headed: bool = False, log=print, max_pages: int = 1,
               baseline: Path | None = None) -> list[dict]:
    unknown = [c for c in check_ids if c not in REGISTRY]
    if unknown:
        raise ValueError(f"Bilinmeyen kontrol: {', '.join(unknown)}")
    if not 1 <= max_pages <= MAX_PAGES_LIMIT:
        raise ValueError(f"Sayfa sayısı 1 ile {MAX_PAGES_LIMIT} arasında olmalı.")
    report_dir.mkdir(parents=True, exist_ok=True)
    started = time.time()
    results: list[dict] = []

    def progress(current: list[dict]) -> None:
        try:
            atomic_write_text(report_dir / "results.json",
                              json.dumps({"meta": {"partial": True}, "results": current}, ensure_ascii=False))
        except OSError:
            pass

    with sync_playwright() as pw:
        browser = getattr(pw, browser_name).launch(headless=not headed)
        if max_pages == 1:
            ctx, context = _open(browser, url, report_dir, {}, "", log)
            for cid in check_ids:
                cdef = REGISTRY[cid]
                ctx.params = params.get(cid, {})
                t = time.time()
                result = _run_one(cdef, ctx)
                results.append(_record(cdef, result, time.time() - t, url))
                log(f"[{result.outcome}] {cdef.title}: {result.summary}")
                progress(results)
            context.close()
        else:
            results = _crawl(browser, url, check_ids, params, report_dir, max_pages, log, progress)
        comparison = _compare_with(baseline, results, log, browser, report_dir) if baseline else None
        browser.close()

    meta = {
        "started_at": datetime.fromtimestamp(started).isoformat(timespec="seconds"),
        "duration": round(time.time() - started, 2),
        "browser": browser_name,
        "target": url,
        "max_pages": max_pages,
    }
    if comparison:
        meta["comparison"] = comparison
    write_reports(report_dir, results, meta)
    log(f"AutoTest raporu: {(report_dir / 'index.html').resolve()}")
    return results


def _compare_with(baseline: Path, results: list[dict], log, browser=None, report_dir: Path | None = None) -> dict | None:
    """Önceki çalıştırmanın results.json dosyasıyla karşılaştırır (dosya yoksa ya da okunamazsa None).

    İki çalıştırmada da sayfa açılış ekran görüntüsü varsa görünüm de karşılaştırılır.
    """
    from autotest.compare import compare  # noqa: PLC0415

    try:
        old = json.loads(baseline.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if old.get("meta", {}).get("partial"):
        return None
    run_id = baseline.parent.name
    started = old.get("meta", {}).get("started_at", "")
    comp = compare(old.get("results", []), results, run_id, started)
    log(f"Önceki kontrolle karşılaştırma ({run_id}): puan {comp['score_before']} → {comp['score_after']}, "
        f"{comp['fixed_count']} sorun düzeldi, {comp['new_count']} yeni sorun.")
    if browser is not None and report_dir is not None:
        comp["visual"] = _visual_diff(baseline.parent, old.get("results", []), results, browser, report_dir, log)
    return comp


def _visual_diff(old_dir: Path, old_results: list[dict], results: list[dict], browser, report_dir: Path, log):
    import shutil  # noqa: PLC0415

    from autotest.visual import compare_images  # noqa: PLC0415

    def shot(rs):
        return next((r.get("screenshot") for r in rs if (r.get("extra") or {}).get("check_id") == "page_load"), "")

    before_rel, after_rel = shot(old_results), shot(results)
    before = old_dir / before_rel if before_rel else None
    if not before or not before.exists() or not after_rel or not (report_dir / after_rel).exists():
        return None
    copy_rel = "screenshots/onceki-page_load.png"
    shutil.copyfile(before, report_dir / copy_rel)
    diff_rel = "screenshots/fark-page_load.png"
    try:
        r = compare_images(browser, before, report_dir / after_rel, report_dir / diff_rel)
    except Exception as exc:  # görüntü okunamadı vb.; karşılaştırmanın geri kalanı yine de gösterilsin
        log(f"Görsel karşılaştırma yapılamadı: {exc}")
        return None
    log(f"Görsel karşılaştırma: piksellerin %{r['changed_pct']} kadarı değişti.")
    return {"before": copy_rel, "after": after_rel, "diff": diff_rel, "changed_pct": r["changed_pct"],
            "significant": r["significant"], "size_before": r["sizeA"], "size_after": r["sizeB"]}


def _crawl(browser, url, check_ids, params, report_dir, max_pages, log, progress) -> list[dict]:
    site: dict = {"link_budget": SITE_LINK_BUDGET}
    api = browser.new_context()
    discovery = Discovery(api.request, url, max_pages, log)
    api.close()
    log(f"Tarama: en fazla {max_pages} sayfa; site haritasında {len(discovery.sitemap_urls)} adres bulundu.")

    per_check: dict[str, list[tuple[str, CheckResult]]] = {cid: [] for cid in check_ids}
    pages: list[dict] = []
    results: list[dict] = []
    visited: set[str] = set()
    first = True
    while (page_url := discovery.next(len(pages))) is not None:
        idx = len(pages) + 1
        log(f"--- Sayfa {idx}/{max_pages}: {page_url}")
        ctx, context = _open(browser, page_url, report_dir, site, f"s{idx:02d}-", log)
        if ctx.page is not None:
            final = normalize(ctx.page.url)
            if final in visited:  # zaten taranmış bir sayfaya yönlendirdi (ör. giriş sayfası)
                log(f"Atlandı: {page_url} → {final} (daha önce tarandı)")
                context.close()
                continue
            visited.add(final)
            page_url = final
        status = ctx.response.status if ctx.response else 0
        info = ctx.page.evaluate(PAGE_INFO_SCRIPT) if ctx.page else {}
        page_results: list[CheckResult] = []
        for cid in check_ids:
            cdef = REGISTRY[cid]
            if cdef.scope == "site" and not first:
                continue
            ctx.params = params.get(cid, {})
            result = _run_one(cdef, ctx)
            per_check[cid].append((page_url, result))
            page_results.append(result)
        log(f"[sayfa] {page_url}: {sum(f.level == ERR for r in page_results for f in r.findings)} sorun")
        context.close()
        pages.append(page_entry(page_url, status, ctx.load_error, info, page_results))
        discovery.add(info.get("links", []))
        if first:
            discovery.add(discovery.sitemap_urls)
            first = False

        results = [merge_check(REGISTRY[cid], per_check[cid], url) for cid in check_ids if per_check[cid]]
        results.insert(0, site_overview(pages, discovery, url))
        progress(results)
        time.sleep(PAGE_DELAY)

    for r in results:
        log(f"[{r['outcome']}] {r['name']}: {r['extra']['summary']}")
    return results
