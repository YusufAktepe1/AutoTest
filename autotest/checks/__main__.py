"""Komut satırından site kontrolü.

Örnekler:
    python -m autotest.checks --url https://example.com
    python -m autotest.checks --url https://example.com --checks page_load,seo_meta,mobile
    python -m autotest.checks --url https://example.com --checks text_present --text "Hakkımızda"
    python -m autotest.checks --url https://example.com --max-pages 25     (siteyi tara)
    python -m autotest.checks --list
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from urllib.parse import urlparse

from autotest.checks.base import FAILED, ERROR, REGISTRY
from autotest.checks.runner import run_checks


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    p = argparse.ArgumentParser(prog="python -m autotest.checks", description="Bir siteye hazır kontrolleri uygular.")
    p.add_argument("--url", help="Kontrol edilecek sayfa (http:// veya https://)")
    p.add_argument("--checks", default="", help="Virgülle ayrılmış kontrol kimlikleri; boşsa hepsi")
    p.add_argument("--text", default="", help="text_present kontrolü için aranacak metin")
    p.add_argument("--params-json", default="", help="Kontrol parametreleri (JSON): {\"text_present\": {\"text\": \"…\"}}")
    p.add_argument("--browser-name", default="chromium", choices=["chromium", "firefox", "webkit"])
    p.add_argument("--headed", action="store_true")
    p.add_argument("--report-dir", default="reports/site")
    p.add_argument("--max-pages", type=int, default=1,
                   help="1: yalnızca verilen sayfa; daha büyükse siteyi tarayıp en fazla bu kadar sayfayı kontrol eder (≤50)")
    p.add_argument("--baseline", default="", help="Karşılaştırılacak önceki çalıştırmanın results.json dosyası")
    p.add_argument("--pdf", action="store_true", help="Raporun PDF kopyasını da üret (rapor.pdf)")
    p.add_argument("--list", action="store_true", help="Kontrolleri listele ve çık")
    a = p.parse_args()

    if a.list:
        for c in REGISTRY.values():
            print(f"{c.id:16} {c.title}  [{c.category}]\n{'':16} {c.description}")
        return 0
    if not a.url or urlparse(a.url).scheme not in ("http", "https"):
        p.error("--url http:// veya https:// ile başlamalı")

    ids = [c.strip() for c in a.checks.split(",") if c.strip()] or [
        c for c in REGISTRY if c != "text_present" or a.text]
    params = json.loads(a.params_json) if a.params_json else {}
    if a.text:
        params.setdefault("text_present", {})["text"] = a.text
    try:
        results = run_checks(a.url, ids, params, Path(a.report_dir), a.browser_name, a.headed,
                             max_pages=a.max_pages, baseline=Path(a.baseline) if a.baseline else None)
    except ValueError as exc:
        p.error(str(exc))
    if a.pdf:
        from autotest.pdf import PDF_NAME, html_to_pdf  # noqa: PLC0415

        try:
            print(f"PDF rapor: {html_to_pdf(Path(a.report_dir) / 'index.html', Path(a.report_dir) / PDF_NAME)}")
        except (FileNotFoundError, RuntimeError) as exc:
            print(f"PDF oluşturulamadı: {exc}", file=sys.stderr)
    return 1 if any(r["outcome"] in (FAILED, ERROR) for r in results) else 0


if __name__ == "__main__":
    sys.exit(main())
