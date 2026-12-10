"""Sorunlu öğeleri ekran görüntüsünde numaralı kırmızı çerçeveyle işaretler.

Kontroller, sorunlu öğelerin CSS seçicilerini `Finding.targets` içine yazar. Bu modül her sorunlu
bulguya bir numara verir (`Finding.marker`), sayfanın üstüne geçici çerçeveler çizer, tam sayfa
ekran görüntüsü alır ve çerçeveleri kaldırır. Bulgu listesindeki numara resimdeki numarayla eşleşir.
"""
from __future__ import annotations

from pathlib import Path

from autotest.checks.base import ERR, WARN, CheckContext, CheckResult

MAX_ELEMENTS_PER_FINDING = 10
MAX_ELEMENTS = 80

# Kendi sayfa betiklerimizin öğe etiketlemek için kullandığı JS parçası: öğeye benzersiz bir
# data-at-mark değeri verir ve onu bulan seçiciyi döndürür.
TAG_JS = """
const tag = el => {
  if (!el.dataset.atMark) { window.__atMarkN = (window.__atMarkN || 0) + 1; el.dataset.atMark = String(window.__atMarkN); }
  return `[data-at-mark="${el.dataset.atMark}"]`;
};
"""

DRAW_SCRIPT = """
([groups, maxPer, maxAll, dry]) => {
  const layer = document.createElement('div');
  layer.id = '__autotest_marks';
  layer.style.cssText = 'position:absolute;left:0;top:0;width:0;height:0;z-index:2147483647;pointer-events:none';
  const drawn = {};
  const placed = [];  // numaraların çakışmaması için yerleştirilen konumlar
  let total = 0;
  for (const [n, color, selectors] of groups) {
    let count = 0;
    for (const sel of selectors) {
      let els = [];
      try { els = [...document.querySelectorAll(sel)]; } catch (e) { continue; }
      for (const el of els) {
        if (count >= maxPer || total >= maxAll) break;
        if (el === document.documentElement || el === document.body) continue;  // tüm sayfa: çerçeve anlamsız
        if (el.checkVisibility && !el.checkVisibility()) continue;  // ör. kapalı <details> içinde: ekranda yok
        const r = el.getBoundingClientRect();
        if (r.width < 1 && r.height < 1) continue;
        const style = getComputedStyle(el);
        if (style.visibility === 'hidden' || style.display === 'none') continue;
        if (dry) { count++; total++; continue; }
        const pad = 4, x = r.left + window.scrollX - pad, y = r.top + window.scrollY - pad;
        const box = document.createElement('div');
        box.style.cssText = `position:absolute;left:${x}px;top:${y}px;width:${Math.max(r.width, 8) + pad * 2}px;` +
          `height:${Math.max(r.height, 8) + pad * 2}px;border:3px solid ${color};border-radius:6px;` +
          `box-shadow:0 0 0 2px #fff;box-sizing:border-box`;
        const badge = document.createElement('div');
        badge.textContent = n;
        let bx = Math.max(0, x - 12), by = Math.max(0, y - 12);
        while (placed.some(([px, py]) => Math.abs(px - bx) < 26 && Math.abs(py - by) < 24)) bx += 26;
        placed.push([bx, by]);
        badge.style.cssText = `position:absolute;left:${bx}px;top:${by}px;` +
          `min-width:22px;height:22px;padding:0 5px;border-radius:11px;background:${color};color:#fff;` +
          `font:bold 13px/22px system-ui,sans-serif;text-align:center;box-shadow:0 0 0 2px #fff;box-sizing:border-box`;
        layer.append(box, badge);
        count++; total++;
      }
    }
    if (count) drawn[n] = count;
  }
  if (!dry) document.documentElement.appendChild(layer);
  return drawn;
}
"""

CLEAR_SCRIPT = "() => document.getElementById('__autotest_marks')?.remove()"

COLORS = {ERR: "#dc2626", WARN: "#d97706"}


def mark_problems(ctx: CheckContext, page, result: CheckResult, name: str) -> None:
    """Sorunlu bulguların öğelerini işaretleyip `result.marked`'a ekran görüntüsü yolunu yazar."""
    problems = [f for f in result.findings if f.level in (ERR, WARN) and f.targets]
    if not problems or page is None:
        return
    try:
        # 1. geçiş: hangi bulguların görünür öğesi var? Yalnızca onlara ardışık numara verilir.
        groups = [[i, COLORS[f.level], f.targets[:50]] for i, f in enumerate(problems)]
        visible = page.evaluate(DRAW_SCRIPT, [groups, MAX_ELEMENTS_PER_FINDING, MAX_ELEMENTS, True])
        shown = [f for i, f in enumerate(problems) if str(i) in visible]
        if not shown:
            return
        for n, f in enumerate(shown, 1):
            f.marker = n
        # 2. geçiş: çerçeveleri çiz
        page.evaluate(DRAW_SCRIPT, [[[f.marker, COLORS[f.level], f.targets[:50]] for f in shown],
                                    MAX_ELEMENTS_PER_FINDING, MAX_ELEMENTS, False])
        rel = Path("screenshots") / f"{ctx.slug}isaretli-{name}.png"
        (Path(ctx.report_dir) / rel.parent).mkdir(parents=True, exist_ok=True)
        page.screenshot(path=str(Path(ctx.report_dir) / rel), full_page=True)
        result.marked = rel.as_posix()
    except Exception:  # işaretleme yardımcı bir özellik; başarısız olursa kontrol sonucu yine geçerli
        for f in problems:
            f.marker = 0
    finally:
        try:
            page.evaluate(CLEAR_SCRIPT)
        except Exception:
            pass
