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


# ---------------------------------------------------------------- site kontrolü raporu
SITE_CSS = """
:root{--ok:#15803d;--warn:#b45309;--bad:#b91c1c;--info:#2563eb;--skip:#6b7280;--bg:#f6f7f9;--line:#e3e6ea}
*{box-sizing:border-box}
body{font-family:system-ui,-apple-system,"Segoe UI",sans-serif;margin:0;background:var(--bg);color:#111827;line-height:1.45}
header{background:#0f172a;color:#fff;padding:22px 32px}
header h1{margin:0 0 4px;font-size:22px}header p{margin:0;color:#cbd5e1;font-size:14px;overflow-wrap:anywhere}
main{padding:24px 32px;max-width:1000px;margin:auto;display:flex;flex-direction:column;gap:16px}
.panel,.check{background:#fff;border:1px solid var(--line);border-radius:10px;padding:18px 20px}
.top{display:flex;gap:24px;align-items:center;flex-wrap:wrap}
.score{width:110px;height:110px;border-radius:50%;display:grid;place-items:center;font-size:36px;font-weight:700;
  border:10px solid var(--line);flex:none}
.good{color:var(--ok)}.fair{color:var(--warn)}.poor{color:var(--bad)}
.score.good{border-color:var(--ok)}.score.fair{border-color:var(--warn)}.score.poor{border-color:var(--bad)}
.verdict{font-size:22px;font-weight:700}.tally{display:flex;gap:16px;font-weight:600;flex-wrap:wrap}
.cats{display:grid;grid-template-columns:repeat(auto-fill,minmax(160px,1fr));gap:10px;margin-top:16px}
.cat{border:1px solid var(--line);border-radius:8px;padding:8px 12px;display:flex;justify-content:space-between}
h2{font-size:17px;margin:0 0 8px}ol{margin:0;padding-left:22px}ol li{margin:4px 0}ol a{color:var(--bad);font-weight:600}
.check{border-left:5px solid var(--skip)}.check.passed{border-left-color:var(--ok)}.check.warning{border-left-color:var(--warn)}
.check.failed,.check.error{border-left-color:var(--bad)}
.head{display:flex;justify-content:space-between;gap:12px}.head h3{margin:0;font-size:16px}
.pill{font-size:22px;font-weight:700}.pill small{font-size:12px;color:var(--skip);font-weight:500}
.sum{font-weight:600;margin:4px 0}.desc{color:var(--skip);font-size:13px;margin:4px 0 8px}
ul{list-style:none;padding:0;margin:8px 0 0;display:flex;flex-direction:column;gap:8px}
.mks{display:flex;gap:4px;align-items:center;flex-wrap:wrap;margin:4px 0}
.mk{display:inline-block;min-width:20px;height:20px;padding:0 6px;border-radius:10px;color:#fff;font-size:12px;
font-weight:700;line-height:20px;text-align:center;background:#d97706}.mk.error{background:#dc2626}
img.marked{outline:2px solid #dc2626;outline-offset:1px}
li.f{display:flex;gap:10px;padding:10px 12px;border-radius:8px;background:#f8fafc}
li.error{background:#fef2f2}li.warning{background:#fffbeb}li.ok{background:#f0fdf4;padding:6px 12px}
.i{flex:none;width:22px;height:22px;border-radius:50%;display:grid;place-items:center;color:#fff;font-weight:700;font-size:13px;background:var(--info)}
li.error .i{background:var(--bad)}li.warning .i{background:var(--warn)}li.ok .i{background:var(--ok)}
.t{font-weight:600}.d{font-family:ui-monospace,Consolas,monospace;font-size:12.5px;white-space:pre-wrap;overflow-wrap:anywhere;color:#374151}
.x{font-size:13.5px;margin:4px 0 0;white-space:pre-wrap;overflow-wrap:anywhere}
details summary{cursor:pointer;color:var(--ok);font-weight:600;margin-top:8px}
img.shot{max-width:280px;border:1px solid var(--line);border-radius:6px;margin-top:10px}
.note{color:var(--skip);font-size:12px}
.big{font-size:22px}ul.plain{display:block}ul.plain li{margin:6px 0}h3{font-size:15px;margin:14px 0 4px}
.tally{align-items:flex-end}.shots{display:flex;gap:12px;flex-wrap:wrap}.shots figure{margin:0}
.shots img.shot{max-width:200px}
table.pages{width:100%;border-collapse:collapse;font-size:14px}table.pages th,table.pages td{text-align:left;padding:6px 8px;border-bottom:1px solid var(--line);overflow-wrap:anywhere}
@media print{header{background:#fff;color:#000}header p{color:#333}.check,.panel{break-inside:avoid}}
"""

LEVEL_ICON = {"error": "✗", "warning": "!", "info": "i", "ok": "✓"}


def _tone(score: float) -> str:
    return "good" if score >= 90 else "fair" if score >= 50 else "poor"


def _verdict(score: float) -> tuple[str, str]:
    if score >= 90:
        return "Çok iyi", "Site genel olarak sağlıklı. Aşağıdaki küçük önerilere göz atabilirsiniz."
    if score >= 70:
        return "İyi", "Temel noktalar yerinde, ancak düzeltilmesi faydalı olacak birkaç konu var."
    if score >= 50:
        return "Orta", "Ziyaretçileri ve arama sıralamasını etkileyen sorunlar var. Önce kırmızı işaretli olanları düzeltin."
    return "Zayıf", "Önemli sorunlar var. \"Önce bunları düzeltin\" listesinden başlayın."


def _avg(rs: list[dict]) -> float | None:
    scores = [r["extra"]["score"] for r in rs if isinstance((r.get("extra") or {}).get("score"), (int, float))]
    return round(sum(scores) / len(scores)) if scores else None


def group_findings(findings: list[dict]) -> list[dict]:
    """Aynı türden bulguları (aynı başlık + açıklama) tek maddede toplar; arayüzdeki groupFindings ile aynı."""
    groups: dict[tuple, dict] = {}
    for f in findings:
        key = (f["level"], f["title"], f.get("why", ""), f.get("fix", ""))
        page, detail = f.get("page", ""), f.get("detail", "")
        line = (f"{page}: {detail}" if detail else page) if page else detail
        marker = (f"{page} · {f['marker']}" if page else str(f["marker"])) if f.get("marker") else ""
        if key in groups:
            g = groups[key]
            g["count"] += 1
            if line:
                g["lines"].append(line)
            if marker:
                g["markers"].append(marker)
        else:
            groups[key] = {**f, "count": 1, "lines": [line] if line else [], "markers": [marker] if marker else []}
    out = []
    for g in groups.values():
        lines = g.pop("lines")
        more = f"\n… ve {len(lines) - 15} tane daha" if len(lines) > 15 else ""
        out.append({**g, "detail": "\n".join(lines[:15]) + more})
    return out


def _finding(f: dict) -> str:
    count = f" ({f['count']} tane)" if f.get("count", 1) > 1 else ""
    parts = [f"<div class='t'>{escape(f['title'])}{count}</div>"]
    if f.get("detail"):
        parts.append(f"<div class='d'>{escape(f['detail'])}</div>")
    if f.get("markers"):
        badges = "".join(f"<span class='mk {f['level']}'>{escape(m)}</span>" for m in f["markers"][:12])
        parts.append(f"<div class='mks'><span class='note'>İşaretli görüntüde:</span>{badges}</div>")
    if f.get("why"):
        parts.append(f"<p class='x'><b>Neden önemli?</b> {escape(f['why'])}</p>")
    if f.get("fix"):
        parts.append(f"<p class='x'><b>Nasıl düzeltilir?</b> {escape(f['fix'])}</p>")
    return f"<li class='f {f['level']}'><span class='i'>{LEVEL_ICON.get(f['level'], 'i')}</span><div>{''.join(parts)}</div></li>"


def _comparison_html(c: dict | None) -> str:
    if not c:
        return ""

    def items(problems: list[dict], total: int, mark: str, cls: str) -> str:
        lis = "".join(
            f"<li><b class='{cls}'>{mark}</b> <b>{escape(p['title'])}</b> <span class='note'>— {escape(p['check'])}"
            f"{' · ' + escape(p['page']) if p.get('page') else ''}</span>"
            f"{'<div class=d>' + escape(p['detail']) + '</div>' if p.get('detail') else ''}</li>" for p in problems)
        more = f"<li class='note'>… ve {total - len(problems)} tane daha</li>" if total > len(problems) else ""
        return f"<ul class='plain'>{lis}{more}</ul>"

    before, after = c.get("score_before"), c.get("score_after")
    score = ""
    if before is not None and after is not None:
        d = after - before
        trend = f"<span class='good'>▲ {d} puan arttı</span>" if d > 0 else (
            f"<span class='poor'>▼ {-d} puan düştü</span>" if d < 0 else "<span class='note'>değişmedi</span>")
        score = f"<div><div class='note'>Puan</div><b class='big'>{before} → {after}</b> {trend}</div>"
    when = escape(str(c.get("previous_started_at", "")).replace("T", " "))
    parts = [f"<section class='panel'><h2>Önceki kontrolle karşılaştırma</h2><p class='note'>Önceki kontrol: {when}</p>",
             f"<div class='tally'>{score}<div class='good'><b class='big'>{c['fixed_count']}</b> sorun düzeldi</div>"
             f"<div class='poor'><b class='big'>{c['new_count']}</b> yeni sorun</div></div>"]
    if c["new_count"]:
        parts.append(f"<h3>Yeni çıkan sorunlar</h3>{items(c['new'], c['new_count'], '✗', 'poor')}")
    if c["fixed_count"]:
        parts.append(f"<h3>Düzelen sorunlar</h3>{items(c['fixed'], c['fixed_count'], '✓', 'good')}")
    if not c["new_count"] and not c["fixed_count"]:
        still = c.get("still_count", 0)
        parts.append(f"<p>Sorunlarda değişiklik yok: {still} sorun hâlâ duruyor.</p>" if still
                     else "<p>İki kontrolde de sorun bulunmadı.</p>")
    v = c.get("visual")
    if v:
        state = (f"<span class='fair'>sayfanın %{v['changed_pct']} kadarı değişti</span>" if v["significant"]
                 else f"<span class='good'>belirgin bir değişiklik yok (%{v['changed_pct']})</span>")
        imgs = "".join(f"<figure><a href='{escape(p)}' target='_blank'><img class='shot' src='{escape(p)}' alt='{label}'></a>"
                       f"<figcaption class='note'>{label}</figcaption></figure>"
                       for label, p in (("Önceki", v["before"]), ("Şimdi", v["after"]), ("Fark", v["diff"])))
        parts.append(f"<h3>Görünüm: {state}</h3><div class='shots'>{imgs}</div>")
    parts.append("</section>")
    return "".join(parts)


def render_site_html(results: list[dict], meta: dict) -> str:
    overall = _avg(results)
    findings = [(f, r) for r in results for f in group_findings(r["extra"].get("findings", []))]
    errors = [(f, r) for f, r in findings if f["level"] == "error"]
    n_warn = sum(f["level"] == "warning" for f, _ in findings)
    n_ok = sum(f["level"] == "ok" for f, _ in findings)

    top = "<p>Puan hesaplanacak sonuç yok.</p>"
    if overall is not None:
        label, text = _verdict(overall)
        top = (f"<div class='top'><div class='score {_tone(overall)}'>{overall}</div><div>"
               f"<div class='verdict {_tone(overall)}'>{label}</div><p>{text}</p>"
               f"<div class='tally'><span class='poor'>✗ {len(errors)} sorun türü</span>"
               f"<span class='fair'>! {n_warn} öneri</span><span class='good'>✓ {n_ok} doğru</span></div></div></div>")
    cats: dict[str, list[dict]] = {}
    for r in results:
        cats.setdefault(r["module"], []).append(r)
    cat_html = "".join(
        f"<div class='cat'><span>{escape(c)}</span><b class='{_tone(s) if s is not None else ''}'>"
        f"{s if s is not None else '—'}</b></div>" for c, rs in cats.items() for s in [_avg(rs)]
    )
    comp_html = _comparison_html(meta.get("comparison"))
    pages = next((r["extra"]["pages"] for r in results if r["extra"].get("pages")), None)
    pages_html = ""
    if pages:
        rows = "".join(
            f"<tr><td><a href='{escape(p['url'])}'>{escape(p['path'])}</a>"
            f"{'<div class=note>' + escape(p['error'] or 'HTTP ' + str(p['status'])) + '</div>' if p['error'] or p['status'] >= 400 else ''}</td>"
            f"<td class='{_tone(p['score']) if p['score'] is not None else ''}'><b>{p['score'] if p['score'] is not None else '—'}</b></td>"
            f"<td>{p['errors']}</td><td>{p['warnings']}</td></tr>"
            for p in sorted(pages, key=lambda p: p["score"] if p["score"] is not None else -1))
        pages_html = (f"<section class='panel'><h2>Taranan sayfalar ({len(pages)})</h2><table class='pages'>"
                      f"<thead><tr><th>Sayfa</th><th>Puan</th><th>Sorun</th><th>Öneri</th></tr></thead>"
                      f"<tbody>{rows}</tbody></table></section>")
    priority = ""
    if errors:
        items = "".join(f"<li><a href='#{escape(r['extra']['check_id'])}'>{escape(f['title'])}"
                        f"{' (' + str(f['count']) + ')' if f['count'] > 1 else ''}</a> "
                        f"<span class='note'>— {escape(r['name'])}</span></li>" for f, r in errors[:8])
        more = f"<p class='note'>… ve {len(errors) - 8} sorun daha.</p>" if len(errors) > 8 else ""
        priority = f"<section class='panel'><h2>Önce bunları düzeltin</h2><ol>{items}</ol>{more}</section>"

    cards = []
    for r in sorted(results, key=lambda r: r["extra"].get("score") if r["extra"].get("score") is not None else 101):
        ex = r["extra"]
        fs = group_findings(ex.get("findings", []))
        main_fs = "".join(_finding(f) for f in fs if f["level"] != "ok")
        oks = [f for f in fs if f["level"] == "ok"]
        ok_html = (f"<details><summary>✓ {len(oks)} nokta doğru</summary><ul>{''.join(_finding(f) for f in oks)}</ul>"
                   f"</details>") if oks else ""
        score = ex.get("score")
        pill = (f"<div class='pill {_tone(score)}'>{score}<small>/100</small></div>" if score is not None
                else f"<div class='pill'><small>{STATUS_LABELS.get(r['outcome'], '')}</small></div>")
        shots = [(m["path"], "Sorunlu yerler işaretli" + (f" · {m['page']}" if m.get("page") else ""), "shot marked")
                 for m in ex.get("marked", [])[:6]]
        if r["screenshot"]:
            shots.append((r["screenshot"], "Ekran görüntüsü", "shot"))
        shot = "<div class='shots'>" + "".join(
            f"<figure><a href='{escape(p)}' target='_blank'><img class='{cls}' loading='lazy' src='{escape(p)}' "
            f"alt='{escape(label)}'></a><figcaption class='note'>{escape(label)}</figcaption></figure>"
            for p, label, cls in shots) + "</div>" if shots else ""
        cards.append(
            f"<article class='check {r['outcome']}' id='{escape(ex.get('check_id', ''))}'>"
            f"<div class='head'><div><h3>{escape(r['name'])}</h3><div class='sum'>{escape(ex.get('summary', ''))}</div>"
            f"</div>{pill}</div><div class='desc'>{escape(ex.get('description', ''))}</div>"
            f"{f'<ul>{main_fs}</ul>' if main_fs else ''}{ok_html}{shot}</article>"
        )
    return f"""<!DOCTYPE html>
<html lang="tr"><head><meta charset="utf-8"><title>AutoTest Site Raporu · {escape(meta['target'])}</title>
<meta name="viewport" content="width=device-width,initial-scale=1"><style>{SITE_CSS}</style></head>
<body><header><h1>Site Kontrol Raporu</h1>
<p>{escape(meta['target'])} · {escape(meta['started_at'].replace('T', ' '))} · Tarayıcı: {escape(meta['browser'])} · {meta['duration']} sn</p></header>
<main><section class="panel">{top}<div class="cats">{cat_html}</div>
<p class="note">Her kontrol 100 puanla başlar; her sorun 30, her öneri 10 puan düşürür. Genel puan, kontrollerin ortalamasıdır.</p>
</section>{comp_html}{pages_html}{priority}{''.join(cards)}</main></body></html>"""


def write_reports(report_dir: Path, results: list[dict], meta: dict) -> Path:
    report_dir.mkdir(parents=True, exist_ok=True)
    atomic_write_text(
        report_dir / "results.json", json.dumps({"meta": meta, "results": results}, ensure_ascii=False, indent=2)
    )
    html_path = report_dir / "index.html"
    is_site = bool(results) and all("findings" in (r.get("extra") or {}) for r in results)
    html_path.write_text((render_site_html if is_site else render_html)(results, meta), encoding="utf-8")
    return html_path
