"""Çok sayfalı tarama: sayfaları bulur, sonuçları kontrol başına birleştirir ve site geneli
analizini ("Site geneli" kaydı) üretir.

Tarama nazik davranır: yalnızca aynı alan adındaki sayfalara gider, robots.txt'nin kapattığı
sayfaları atlar, sayfa sayısı sınırlıdır ve sayfalar arasında beklenir.
"""
from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from collections import defaultdict
from dataclasses import asdict
from urllib.parse import urldefrag, urlparse

from autotest.checks.base import (
    ERR, ERROR, FAILED, INFO, LEVEL_ORDER, OK, PASSED, SKIPPED, WARN, WARNING, CheckDef, CheckResult, Finding,
)
from autotest.checks.seo import MAX_SITEMAP_BYTES, robots_blocks, robots_rules

MAX_PAGES_LIMIT = 50
PAGE_DELAY = 0.5  # sayfalar arasında bekleme (sn)
SITE_LINK_BUDGET = 120  # taramanın tamamında kontrol edilecek en fazla bağlantı

SKIP_EXT = re.compile(r"\.(pdf|jpe?g|png|gif|webp|avif|svg|ico|zip|rar|7z|gz|docx?|xlsx?|pptx?|mp[34]|avi|mov|"
                      r"webm|exe|dmg|apk|css|js|json|xml|txt|rss|woff2?|ttf)$", re.I)
SKIP_WORDS = re.compile(r"(logout|log-out|signout|sign-out|cikis|çıkış|oturumu-kapat|wp-admin|/admin)", re.I)

PAGE_INFO_SCRIPT = """
() => ({
  title: (document.title || '').trim(),
  description: ((document.querySelector('meta[name="description" i]') || {}).content || '').trim(),
  canonical: (document.querySelector('link[rel="canonical" i]') || {}).href || '',
  links: [...document.querySelectorAll('a[href]')].map(a => a.href),
})
"""

OUTCOME_RANK = {FAILED: 0, ERROR: 1, WARNING: 2, PASSED: 3, SKIPPED: 4}


def normalize(url: str) -> str:
    url = urldefrag(url)[0]
    u = urlparse(url)
    return u._replace(path=u.path or "/").geturl()


def crawlable(url: str, host: str) -> bool:
    u = urlparse(url)
    return (u.scheme in ("http", "https") and u.netloc == host and not SKIP_EXT.search(u.path)
            and not SKIP_WORDS.search(u.path))


def path_of(url: str) -> str:
    u = urlparse(url)
    return (u.path or "/") + (f"?{u.query}" if u.query else "")


class Discovery:
    """robots.txt ve site haritasını bir kez okur; taranacak adresleri sıraya koyar."""

    def __init__(self, request, start_url: str, max_pages: int, log=print):
        self.request = request
        self.start = normalize(start_url)
        u = urlparse(self.start)
        self.host = u.netloc
        self.root = f"{u.scheme}://{u.netloc}"
        self.max_pages = max_pages
        self.queue: list[str] = [self.start]
        self.seen: set[str] = {self.start}
        self.rules: list[tuple[str, str]] = []
        self.sitemap_urls: list[str] = []
        self.blocked: list[str] = []
        self.log = log
        self._read_robots_and_sitemap()

    def _get(self, url: str):
        try:
            resp = self.request.get(url, timeout=10_000)
            return resp if resp.status < 400 else None
        except Exception:
            return None

    def _read_robots_and_sitemap(self) -> None:
        sitemaps: list[str] = []
        resp = self._get(f"{self.root}/robots.txt")
        if resp:
            self.rules, sitemaps = robots_rules(resp.text()[:500_000])
        for sm in (sitemaps or [f"{self.root}/sitemap.xml"])[:2]:
            self.sitemap_urls += self._read_sitemap(sm, depth=0)
            if len(self.sitemap_urls) >= MAX_PAGES_LIMIT * 4:
                break

    def _read_sitemap(self, url: str, depth: int) -> list[str]:
        resp = self._get(url)
        if not resp:
            return []
        body = resp.body()
        if len(body) > MAX_SITEMAP_BYTES:
            return []
        try:
            tree = ET.fromstring(body)
        except ET.ParseError:
            return []
        locs = [e.text.strip() for e in tree.iter() if e.tag.rsplit("}", 1)[-1] == "loc" and e.text]
        if tree.tag.rsplit("}", 1)[-1] == "sitemapindex":
            found: list[str] = []
            for child in locs[:3] if depth == 0 else []:  # dizinde en fazla 3 alt harita
                found += self._read_sitemap(child, depth + 1)
            return found
        return locs

    def add(self, urls: list[str]) -> None:
        for raw in urls:
            url = normalize(raw)
            if url in self.seen or not crawlable(url, self.host):
                continue
            self.seen.add(url)
            if robots_blocks(self.rules, path_of(url)):
                self.blocked.append(url)
                continue
            self.queue.append(url)

    def next(self, visited: int) -> str | None:
        if visited >= self.max_pages or not self.queue:
            return None
        return self.queue.pop(0)


# ---------------------------------------------------------------- birleştirme
def merge_check(cdef: CheckDef, per_page: list[tuple[str, CheckResult]], url: str) -> dict:
    """Bir kontrolün sayfa sayfa sonuçlarını tek kayıtta birleştirir."""
    findings: list[Finding] = []
    for page_url, res in per_page:
        for f in res.findings:
            findings.append(Finding(**{**asdict(f), "page": path_of(page_url)}))
    outcomes = [r.outcome for _, r in per_page]
    real = [o for o in outcomes if o != SKIPPED] or [SKIPPED]
    outcome = min(real, key=lambda o: OUTCOME_RANK.get(o, 9))
    scores = [r.score for _, r in per_page if r.score is not None]
    score = round(sum(scores) / len(scores)) if scores else None
    n = len(per_page)
    bad = sum(r.outcome in (FAILED, ERROR) for _, r in per_page)
    warn = sum(r.outcome == WARNING for _, r in per_page)
    if cdef.scope == "site" or n == 1:
        summary = per_page[0][1].summary
    elif outcome == SKIPPED:
        summary = "Sayfalar açılamadığı için atlandı."
    elif not bad and not warn:
        summary = f"{n} sayfanın hepsinde sorun yok."
    else:
        if bad == n:
            summary = f"{n} sayfanın hepsinde sorun var."
        elif warn == n:
            summary = f"{n} sayfanın hepsinde iyileştirme önerisi var."
        else:
            parts = [f"{bad} sayfada sorun"] if bad else []
            if warn:
                parts.append(f"{warn} sayfada iyileştirme önerisi")
            summary = f"{n} sayfadan {' ve '.join(parts)} var."
    shot = next((r.screenshot for _, r in per_page if r.screenshot), "")
    ordered = sorted(findings, key=lambda f: -LEVEL_ORDER.index(f.level))
    return {
        "nodeid": f"check::{cdef.id}",
        "name": cdef.title,
        "module": cdef.category,
        "outcome": outcome,
        "duration": 0.0,
        "error": CheckResult("", findings).details_text(),
        "screenshot": shot,
        "url": url,
        "extra": {
            "summary": summary, "check_id": cdef.id, "score": score, "description": cdef.description,
            "pages_checked": n, "findings": [asdict(f) for f in ordered],
            "marked": [{"page": path_of(u), "path": r.marked} for u, r in per_page if r.marked],
        },
    }


def site_overview(pages: list[dict], discovery: Discovery, url: str) -> dict:
    """Site geneli bulguları: tekrar eden başlık/açıklamalar, açılmayan sayfalar, sayfa puanları."""
    f: list[Finding] = []
    loaded = [p for p in pages if not p["error"]]
    f.append(Finding(INFO, "Taranan sayfalar", f"{len(pages)} sayfa"
                     + (f" (sınır {discovery.max_pages}; sitede başka sayfalar da olabilir)"
                        if discovery.queue else "")))

    for p in pages:
        if p["error"]:
            f.append(Finding(ERR, "Sayfa açılamadı", f"{p['path']}: {p['error']}",
                             why="Bu sayfaya ziyaretçiler ve arama motorları ulaşamıyor.",
                             fix="Sayfanın adresini ve sunucuyu kontrol edin; sayfa kaldırıldıysa ona verilen "
                                 "bağlantıları güncelleyin."))
        elif p["status"] >= 400:
            f.append(Finding(ERR, "Sayfa hata kodu döndürüyor", f"{p['path']} → HTTP {p['status']}",
                             why="Sitenizin içinden bu sayfaya bağlantı var ama sayfa açılmıyor.",
                             fix="Sayfayı geri getirin ya da eski adresten yenisine kalıcı (301) yönlendirme ekleyin."))

    def duplicates(key: str) -> dict[str, list[str]]:
        groups: dict[str, list[str]] = defaultdict(list)
        for p in loaded:
            if p[key] and p["status"] < 400:
                groups[p[key].casefold()].append(p["path"])
        return {k: v for k, v in groups.items() if len(v) > 1}

    dup_titles = duplicates("title")
    if dup_titles:
        detail = "\n".join(f"\"{next(p['title'] for p in loaded if p['path'] == paths[0])}\": {', '.join(paths)}"
                           for paths in dup_titles.values())
        f.append(Finding(WARN, "Aynı başlığı kullanan sayfalar", detail,
                         why="Google aynı başlıklı sayfaları birbirinden ayıramaz; hangisini göstereceğini bilemez ve "
                             "sayfalar birbiriyle yarışır.",
                         fix="Her sayfaya kendi içeriğini anlatan farklı bir başlık verin."))
    elif len(loaded) > 1:
        f.append(Finding(OK, "Her sayfanın başlığı farklı"))
    dup_desc = duplicates("description")
    if dup_desc:
        detail = "\n".join(", ".join(paths) for paths in dup_desc.values())
        f.append(Finding(WARN, "Aynı açıklamayı kullanan sayfalar", detail,
                         why="Arama sonuçlarında sayfalarınız birbirinin aynısı gibi görünür.",
                         fix="Her sayfa için o sayfanın içeriğini özetleyen ayrı bir açıklama yazın."))
    elif len(loaded) > 1:
        f.append(Finding(OK, "Her sayfanın açıklaması farklı"))

    # site haritasında olup taranan sayfalardan hiç bağlantı verilmeyenler
    linked = {normalize(l) for p in loaded for l in p["links"]}
    orphans = [path_of(u) for u in discovery.sitemap_urls
               if normalize(u) not in linked and normalize(u) != discovery.start
               and urlparse(u).netloc == discovery.host]
    if orphans:
        f.append(Finding(INFO, "Taranan sayfalardan bağlantı verilmeyen sayfalar",
                         "\n".join(orphans[:15]) + (f"\n… ve {len(orphans) - 15} tane daha" if len(orphans) > 15 else "")
                         + "\nSite haritasında var, ancak taranan sayfaların hiçbirinden bağlantı verilmemiş. "
                           "Ziyaretçiler bu sayfalara menüden ulaşamıyor olabilir."))
    if discovery.blocked:
        f.append(Finding(INFO, "robots.txt'nin kapattığı sayfalar taranmadı",
                         "\n".join(path_of(u) for u in discovery.blocked[:15])))

    worst = sorted((p for p in loaded if p["score"] is not None), key=lambda p: p["score"])[:5]
    if len(loaded) > 1 and worst and worst[0]["score"] < 90:
        f.append(Finding(INFO, "En düşük puanlı sayfalar",
                         "\n".join(f"{p['path']}: {p['score']} puan" for p in worst)))

    res = CheckResult(
        (f"{sum(x.level == ERR for x in f)} sorun, {sum(x.level == WARN for x in f)} öneri bulundu."
                           if any(x.level in (ERR, WARN) for x in f) else f"{len(pages)} sayfa tarandı, site geneli sorun yok."),
        f,
    )
    return {
        "nodeid": "check::site_overview",
        "name": "Site geneli",
        "module": "Site geneli",
        "outcome": res.outcome,
        "duration": 0.0,
        "error": res.details_text(),
        "screenshot": "",
        "url": url,
        "extra": {
            "summary": res.summary, "check_id": "site_overview", "score": res.score,
            "description": "Taranan tüm sayfalara birlikte bakar: tekrar eden başlık ve açıklamalar, açılmayan "
                           "sayfalar, menüden ulaşılamayan sayfalar ve en düşük puanlı sayfalar.",
            "findings": [asdict(x) for x in sorted(f, key=lambda x: -LEVEL_ORDER.index(x.level))],
            "pages": [{k: p[k] for k in ("url", "path", "status", "score", "errors", "warnings", "error")}
                      for p in pages],
        },
    }


def page_entry(url: str, status: int, error: str | None, info: dict, results: list[CheckResult]) -> dict:
    scores = [r.score for r in results if r.score is not None]
    return {
        "url": url, "path": path_of(url), "status": status, "error": error or "",
        "title": info.get("title", ""), "description": info.get("description", ""),
        "links": info.get("links", []),
        "score": round(sum(scores) / len(scores)) if scores else None,
        "errors": sum(f.level == ERR for r in results for f in r.findings),
        "warnings": sum(f.level == WARN for r in results for f in r.findings),
    }
