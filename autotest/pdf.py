"""HTML raporundan PDF üretir (Playwright'ın Chromium'u ile; ücretsiz, ek bağımlılık yok).

Komut satırı:
    python -m autotest.pdf runs/20261210-120000-abcd          (klasördeki index.html → rapor.pdf)
    python -m autotest.pdf --html rapor/index.html --out rapor.pdf
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

PDF_NAME = "rapor.pdf"

FOOTER = (
    "<div style='font-size:8px;width:100%;padding:0 12mm;color:#6b7280;display:flex;justify-content:space-between;"
    "font-family:system-ui,sans-serif'><span>AutoTest raporu</span>"
    "<span>Sayfa <span class='pageNumber'></span> / <span class='totalPages'></span></span></div>"
)

# PDF'te her şey açık ve sayfaya sığar halde olsun.
PRINT_CSS = """
@page { margin: 14mm 12mm 16mm; }
details > summary { list-style: none; }
.filters, .bar button { display: none !important; }
img { max-width: 100% !important; }
img.thumb, img.shot { max-width: 320px !important; }
pre { max-height: none !important; overflow: visible !important; }
html, body, main { background: #fff !important; }
/* uzun kartlar sayfalar arasında bölünebilir; tek bir bulgu ya da satır bölünmez */
article, section, .check, .panel { break-inside: auto !important; }
li.f, tr, .head, .top, .cats { break-inside: avoid !important; }
h2, h3, .head { break-after: avoid; }
"""


def html_to_pdf(html: Path, out: Path) -> Path:
    from playwright.sync_api import sync_playwright  # noqa: PLC0415

    if not html.exists():
        raise FileNotFoundError(f"Rapor bulunamadı: {html}")
    with sync_playwright() as pw:
        try:
            browser = pw.chromium.launch()
        except Exception as exc:
            raise RuntimeError("PDF için Chromium gerekli. Kurmak için: python -m playwright install chromium") from exc
        try:
            page = browser.new_page()
            page.goto(html.resolve().as_uri(), wait_until="load")
            page.add_style_tag(content=PRINT_CSS)
            page.evaluate("() => document.querySelectorAll('details').forEach(d => d.open = true)")
            page.emulate_media(media="print")
            tmp = out.with_suffix(".pdf.tmp")
            page.pdf(path=str(tmp), format="A4", print_background=True, display_header_footer=True,
                     header_template="<span></span>", footer_template=FOOTER,
                     margin={"top": "14mm", "bottom": "16mm", "left": "12mm", "right": "12mm"})
            tmp.replace(out)
        finally:
            browser.close()
    return out


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    p = argparse.ArgumentParser(prog="python -m autotest.pdf", description="HTML raporunu PDF'e çevirir.")
    p.add_argument("folder", nargs="?", help="index.html içeren rapor klasörü")
    p.add_argument("--html", help="HTML rapor dosyası")
    p.add_argument("--out", help="PDF dosyası (varsayılan: rapor klasöründe rapor.pdf)")
    a = p.parse_args()
    if not a.folder and not a.html:
        p.error("Bir rapor klasörü ya da --html verin.")
    html = Path(a.html) if a.html else Path(a.folder) / "index.html"
    out = Path(a.out) if a.out else html.parent / PDF_NAME
    try:
        html_to_pdf(html, out)
    except (FileNotFoundError, RuntimeError) as exc:
        print(exc, file=sys.stderr)
        return 1
    print(f"PDF rapor: {out.resolve()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
