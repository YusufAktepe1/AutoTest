"""Görsel değişiklik tespiti: iki ekran görüntüsünü piksel piksel karşılaştırır.

Ek bir kütüphane kullanmaz; karşılaştırma zaten açık olan tarayıcının <canvas> özelliğiyle yapılır.
Değişen pikseller kırmızıyla işaretlenmiş bir "fark" görüntüsü üretilir.
"""
from __future__ import annotations

import base64
from pathlib import Path

CHANGE_THRESHOLD = 1.0  # yüzde; bunun altındaki farklar (kenar yumuşatma vb.) değişiklik sayılmaz
PIXEL_TOLERANCE = 40  # kanal başına renk farkı toleransı (0-255)

DIFF_SCRIPT = """
async ([a, b, tol]) => {
  const load = src => new Promise((ok, fail) => { const i = new Image(); i.onload = () => ok(i); i.onerror = fail; i.src = src; });
  const [ia, ib] = await Promise.all([load(a), load(b)]);
  const w = Math.max(ia.width, ib.width), h = Math.max(ia.height, ib.height);
  const draw = img => { const c = document.createElement('canvas'); c.width = w; c.height = h;
    const x = c.getContext('2d'); x.fillStyle = '#fff'; x.fillRect(0, 0, w, h); x.drawImage(img, 0, 0);
    return x.getImageData(0, 0, w, h); };
  const da = draw(ia), db = draw(ib);
  const out = document.createElement('canvas'); out.width = w; out.height = h;
  const ox = out.getContext('2d'); const od = ox.createImageData(w, h);
  let changed = 0, minX = w, minY = h, maxX = -1, maxY = -1;
  for (let p = 0; p < da.data.length; p += 4) {
    const d = Math.max(Math.abs(da.data[p] - db.data[p]), Math.abs(da.data[p+1] - db.data[p+1]),
                       Math.abs(da.data[p+2] - db.data[p+2]));
    const g = (db.data[p] * 0.3 + db.data[p+1] * 0.59 + db.data[p+2] * 0.11) * 0.35 + 165;  // soluk arka plan
    if (d > tol) {
      changed++;
      od.data[p] = 220; od.data[p+1] = 38; od.data[p+2] = 38; od.data[p+3] = 255;
      const i = p / 4, x = i % w, y = (i - x) / w;
      if (x < minX) minX = x; if (x > maxX) maxX = x; if (y < minY) minY = y; if (y > maxY) maxY = y;
    } else {
      od.data[p] = od.data[p+1] = od.data[p+2] = g; od.data[p+3] = 255;
    }
  }
  ox.putImageData(od, 0, 0);
  return {changed, total: w * h, width: w, height: h,
          sizeA: [ia.width, ia.height], sizeB: [ib.width, ib.height],
          box: maxX >= 0 ? [minX, minY, maxX, maxY] : null,
          diff: out.toDataURL('image/png')};
}
"""


def _data_url(path: Path) -> str:
    return "data:image/png;base64," + base64.b64encode(path.read_bytes()).decode()


def compare_images(browser, before: Path, after: Path, diff_out: Path) -> dict:
    """İki PNG'yi karşılaştırır; fark görüntüsünü `diff_out`'a yazar ve özet döndürür."""
    context = browser.new_context()
    try:
        page = context.new_page()
        page.set_content("<html><body></body></html>")
        r = page.evaluate(DIFF_SCRIPT, [_data_url(before), _data_url(after), PIXEL_TOLERANCE])
    finally:
        context.close()
    diff_out.parent.mkdir(parents=True, exist_ok=True)
    diff_out.write_bytes(base64.b64decode(r.pop("diff").split(",", 1)[1]))
    r["changed_pct"] = round(r["changed"] / r["total"] * 100, 2) if r["total"] else 0.0
    r["significant"] = r["changed_pct"] >= CHANGE_THRESHOLD
    return r
