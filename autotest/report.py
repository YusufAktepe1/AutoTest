"""Test sonuçlarından results.json ve tek dosyalık HTML rapor üretir."""
from __future__ import annotations

import json
import re
from collections import Counter
from html import escape
from pathlib import Path

from autotest.fsutil import atomic_write_text

_UNICODE_ESCAPE = re.compile(r"\\u([0-9a-fA-F]{4})")
_ANSI = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")


def strip_ansi(text: str) -> str:
    """Terminal renk kodlarını temizler (Playwright hata mesajları bunları içerir)."""
    return _ANSI.sub("", text)


def readable(test_name: str) -> str:
    """pytest parametre kimliklerindeki \\u015f gibi kaçışları gerçek karakterlere çevirir (yalnızca görüntü için)."""
    return _UNICODE_ESCAPE.sub(lambda m: chr(int(m.group(1), 16)), test_name)


STATUS_LABELS = {"passed": "Başarılı", "warning": "Uyarı", "failed": "Başarısız", "error": "Hata", "skipped": "Atlandı"}

CSS = """
:root{--ok:#15803d;--warn:#b45309;--fail:#b91c1c;--err:#c2410c;--skip:#6b7280;--bg:#f8fafc;--line:#e2e8f0}
*{box-sizing:border-box}
body{font-family:system-ui,-apple-system,sans-serif;margin:0;background:var(--bg);color:#0f172a}
header{background:#0f172a;color:#fff;padding:20px 32px}
header h1{margin:0 0 4px;font-size:22px}
header p{margin:0;color:#cbd5e1;font-size:14px}
main{padding:24px 32px;max-width:1200px;margin:auto}
.cards{display:flex;gap:12px;flex-wrap:wrap;margin-bottom:20px}
.card{background:#fff;border:1px solid var(--line);border-radius:8px;padding:12px 18px;min-width:120px}
.card b{display:block;font-size:26px}
.card span{font-size:13px;color:#475569}
.bar{display:flex;height:8px;border-radius:4px;overflow:hidden;margin-bottom:20px;background:var(--line)}
.filters{margin-bottom:12px;display:flex;gap:8px;flex-wrap:wrap}
.filters button{border:1px solid var(--line);background:#fff;border-radius:16px;padding:4px 12px;cursor:pointer}
.filters button.active{background:#0f172a;color:#fff}
table{width:100%;border-collapse:collapse;background:#fff;border:1px solid var(--line);border-radius:8px}
th,td{text-align:left;padding:10px 12px;border-bottom:1px solid var(--line);vertical-align:top;font-size:14px}
th{background:#f1f5f9;font-size:12px;text-transform:uppercase;color:#475569}
.badge{display:inline-block;padding:2px 8px;border-radius:10px;color:#fff;font-size:12px;white-space:nowrap}
.passed{background:var(--ok)}.warning{background:var(--warn)}.failed{background:var(--fail)}.error{background:var(--err)}.skipped{background:var(--skip)}
.mod{color:#64748b;font-size:12px}
.summary{font-size:13px;margin-top:2px}
details{margin-top:6px}
pre{white-space:pre-wrap;background:#fef2f2;border:1px solid #fecaca;padding:8px;border-radius:6px;font-size:12px;max-height:320px;overflow:auto}
img.thumb{width:180px;border:1px solid var(--line);border-radius:4px}
"""

JS = """
document.querySelectorAll('.filters button').forEach(b=>b.addEventListener('click',()=>{
  document.querySelectorAll('.filters button').forEach(x=>x.classList.remove('active'));
  b.classList.add('active');
  const f=b.dataset.f;
  document.querySelectorAll('tbody tr').forEach(r=>{r.style.display=(f==='all'||r.dataset.s===f)?'':'none'});
}));
"""


def _row(r: dict) -> str:
    status = r["outcome"]
    err = f"<details{' open' if status in ('failed', 'error', 'warning') else ''}><summary>Ayrıntı</summary><pre>{escape(r['error'])}</pre></details>" if r["error"] else ""
    shot = (
        f"<a href='{escape(r['screenshot'])}' target='_blank'>"
        f"<img class='thumb' loading='lazy' src='{escape(r['screenshot'])}' alt='Ekran görüntüsü'></a>"
        if r["screenshot"] else "—"
    )
    url = f"<div class='mod'>{escape(r['url'])}</div>" if r.get("url") else ""
    summary = (r.get("extra") or {}).get("summary")
    summary_html = f"<div class='summary'>{escape(summary)}</div>" if summary else ""
    return (
        f"<tr data-s='{status}'>"
        f"<td><span class='badge {status}'>{STATUS_LABELS.get(status, status)}</span></td>"
        f"<td><div>{escape(r['name'])}</div><div class='mod'>{escape(r['module'])}</div>{summary_html}{url}{err}</td>"
        f"<td>{r['duration']:.2f} sn</td><td>{shot}</td></tr>"
    )


def render_html(results: list[dict], meta: dict) -> str:
    counts = Counter(r["outcome"] for r in results)
    total = len(results)
    # Başarısızlar en üstte
    order = {"failed": 0, "error": 1, "warning": 2, "skipped": 3, "passed": 4}
    rows = "".join(_row(r) for r in sorted(results, key=lambda r: order.get(r["outcome"], 9)))

    def card(label: str, value) -> str:
        return f"<div class='card'><b>{value}</b><span>{label}</span></div>"

    bar = "".join(
        f"<div class='{k}' style='width:{counts[k] / total * 100:.2f}%'></div>"
        for k in ("passed", "warning", "failed", "error", "skipped") if total and counts[k]
    )
    filters = "<button class='active' data-f='all'>Tümü</button>" + "".join(
        f"<button data-f='{k}'>{v} ({counts[k]})</button>" for k, v in STATUS_LABELS.items() if counts[k]
    )
    rate = f"%{counts['passed'] / total * 100:.0f}" if total else "—"
    return f"""<!DOCTYPE html>
<html lang="tr"><head><meta charset="utf-8"><title>AutoTest Raporu</title>
<meta name="viewport" content="width=device-width,initial-scale=1"><style>{CSS}</style></head>
<body><header><h1>AutoTest Raporu</h1>
<p>{escape(meta['started_at'])} · Hedef: {escape(meta['target'])} · Tarayıcı: {escape(meta['browser'])}</p></header>
<main>
<div class="cards">{card('Toplam', total)}{card('Başarılı', counts['passed'])}{card('Uyarı', counts['warning']) if counts['warning'] else ''}{card('Başarısız', counts['failed'] + counts['error'])}{card('Atlandı', counts['skipped'])}{card('Başarı oranı', rate)}{card('Süre', f"{meta['duration']} sn")}</div>
<div class="bar">{bar}</div>
<div class="filters">{filters}</div>
<table><thead><tr><th>Durum</th><th>Test</th><th>Süre</th><th>Ekran görüntüsü</th></tr></thead>
<tbody>{rows}</tbody></table>
</main><script>{JS}</script></body></html>"""


def write_reports(report_dir: Path, results: list[dict], meta: dict) -> Path:
    report_dir.mkdir(parents=True, exist_ok=True)
    atomic_write_text(
        report_dir / "results.json", json.dumps({"meta": meta, "results": results}, ensure_ascii=False, indent=2)
    )
    html_path = report_dir / "index.html"
    html_path.write_text(render_html(results, meta), encoding="utf-8")
    return html_path
