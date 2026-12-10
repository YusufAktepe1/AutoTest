"""Hazır kontroller. Hepsi yalnızca Playwright ve tarayıcının kendi API'leriyle çalışır;
ücretli ya da dış bir hizmete bağımlı değildir."""
from __future__ import annotations

import time
from pathlib import Path
from urllib.parse import urldefrag, urljoin, urlparse

from autotest.checks.base import (
    FAILED, PASSED, SKIPPED, WARNING, CheckContext, CheckResult, Param, check,
)

SLOW_LOAD_SECONDS = 3.0
VERY_SLOW_LOAD_SECONDS = 10.0
MAX_LINKS = 40


def _worst(*outcomes: str) -> str:
    order = [PASSED, SKIPPED, WARNING, FAILED]
    return max(outcomes, key=order.index) if outcomes else PASSED


def _screenshot(page, report_dir: str, name: str, full_page: bool = True) -> str:
    rel = Path("screenshots") / f"{name}.png"
    (Path(report_dir) / rel.parent).mkdir(parents=True, exist_ok=True)
    page.screenshot(path=str(Path(report_dir) / rel), full_page=full_page)
    return rel.as_posix()


# ----------------------------------------------------------------------------- yükleme
@check("page_load", "Sayfa açılıyor mu", "Genel",
       "Sayfanın hatasız yüklendiğini, HTTP durum kodunu ve yüklenme süresini kontrol eder.",
       needs_page=False)
def page_load(ctx: CheckContext) -> CheckResult:
    if ctx.load_error:
        return CheckResult(FAILED, "Sayfa açılamadı.", [ctx.load_error])
    status = ctx.response.status if ctx.response else None
    secs = ctx.load_seconds or 0
    details = [f"HTTP durum kodu: {status}", f"Yüklenme süresi: {secs:.2f} sn", f"Son adres: {ctx.page.url}"]
    shot = _screenshot(ctx.page, ctx.report_dir, "page_load")
    if status is not None and status >= 400:
        return CheckResult(FAILED, f"Sunucu {status} hata kodu döndürdü.", details, shot)
    if secs > VERY_SLOW_LOAD_SECONDS:
        return CheckResult(FAILED, f"Sayfa çok yavaş yüklendi ({secs:.1f} sn).", details, shot)
    if secs > SLOW_LOAD_SECONDS:
        return CheckResult(WARNING, f"Sayfa yavaş yüklendi ({secs:.1f} sn).", details, shot)
    return CheckResult(PASSED, f"Sayfa {secs:.2f} sn'de yüklendi (HTTP {status}).", details, shot)


# ----------------------------------------------------------------------------- konsol
@check("console_errors", "Konsol hataları", "Genel",
       "Sayfa yüklenirken tarayıcı konsoluna düşen JavaScript hatalarını ve yakalanmamış istisnaları listeler.")
def console_errors(ctx: CheckContext) -> CheckResult:
    ctx.page.wait_for_timeout(500)  # yüklemeden hemen sonra çalışan betiklere kısa süre tanı
    # Yüklenemeyen kaynak mesajları "Kırık bağlantılar" kontrolünde raporlanır; burada tekrar sayılmaz.
    console = [e for e in ctx.console_errors if not e.startswith("Failed to load resource")]
    errors = [f"Yakalanmamış hata: {e}" for e in ctx.page_errors] + [f"Konsol: {e}" for e in console]
    if errors:
        return CheckResult(FAILED, f"{len(errors)} konsol hatası bulundu.", errors)
    return CheckResult(PASSED, "Konsolda hata yok.")


# ----------------------------------------------------------------------------- bağlantılar
@check("broken_links", "Kırık bağlantılar", "Genel",
       f"Sayfadaki aynı sitedeki bağlantıları (en fazla {MAX_LINKS}) tek tek açar; "
       "ayrıca yüklenemeyen görsel, betik ve stil dosyalarını raporlar. Siteyi yormamak için istekler arasında beklenir.")
def broken_links(ctx: CheckContext) -> CheckResult:
    base = urlparse(ctx.page.url)
    hrefs: list[str] = ctx.page.eval_on_selector_all("a[href]", "els => els.map(e => e.getAttribute('href'))")
    links: list[str] = []
    for href in hrefs:
        if not href or href.startswith(("mailto:", "tel:", "javascript:", "#")):
            continue
        absolute = urldefrag(urljoin(ctx.page.url, href))[0]
        u = urlparse(absolute)
        if u.scheme in ("http", "https") and u.netloc == base.netloc and absolute not in links:
            links.append(absolute)

    checked = links[:MAX_LINKS]
    broken: list[str] = []
    for link in checked:
        try:
            resp = ctx.page.request.head(link, timeout=10_000, max_redirects=5)
            if resp.status in (405, 501):  # HEAD desteklenmiyorsa GET ile dene
                resp = ctx.page.request.get(link, timeout=10_000, max_redirects=5)
            if resp.status >= 400:
                broken.append(f"{link} → HTTP {resp.status}")
        except Exception as exc:  # zaman aşımı, bağlantı hatası
            broken.append(f"{link} → {str(exc).splitlines()[0]}")
        time.sleep(ctx.request_delay)

    details = broken + [f"Yüklenemeyen kaynak: {r}" for r in ctx.failed_resources]
    note = f" (ilk {MAX_LINKS} tanesi)" if len(links) > MAX_LINKS else ""
    summary_ok = f"{len(checked)} bağlantı kontrol edildi{note}, hepsi çalışıyor."
    if not details:
        return CheckResult(PASSED, summary_ok if checked else "Sayfada kontrol edilecek site içi bağlantı yok.")
    parts = []
    if broken:
        parts.append(f"{len(broken)} kırık bağlantı")
    if ctx.failed_resources:
        parts.append(f"{len(ctx.failed_resources)} yüklenemeyen kaynak")
    return CheckResult(FAILED, f"{' ve '.join(parts)} bulundu ({len(checked)} bağlantı kontrol edildi{note}).", details)


# ----------------------------------------------------------------------------- erişilebilirlik
A11Y_SCRIPT = """
() => {
  const out = [];
  const name = el => (el.getAttribute('aria-label') || el.getAttribute('title') || el.innerText || '').trim();
  const desc = el => {
    let s = el.tagName.toLowerCase();
    if (el.id) s += '#' + el.id;
    else if (el.getAttribute('name')) s += `[name="${el.getAttribute('name')}"]`;
    return s;
  };
  if (!document.documentElement.getAttribute('lang'))
    out.push({level: 'failed', msg: '<html> etiketinde dil (lang) belirtilmemiş.'});
  document.querySelectorAll('img').forEach(img => {
    if (!img.hasAttribute('alt')) out.push({level: 'failed', msg: `Alt metni olmayan görsel: ${img.currentSrc || img.src}`});
  });
  document.querySelectorAll('input:not([type=hidden]):not([type=submit]):not([type=button]):not([type=reset]):not([type=image]), select, textarea')
    .forEach(el => {
      const labelled = (el.labels && el.labels.length) || el.getAttribute('aria-label') ||
                       el.getAttribute('aria-labelledby') || el.getAttribute('title');
      if (!labelled) out.push({level: 'failed', msg: `Etiketi (label) olmayan form alanı: ${desc(el)}`});
    });
  document.querySelectorAll('button, a[href], [role=button]').forEach(el => {
    const hasImgAlt = [...el.querySelectorAll('img[alt]')].some(i => i.alt.trim());
    if (!name(el) && !hasImgAlt) out.push({level: 'failed', msg: `Erişilebilir adı olmayan ${el.tagName === 'A' ? 'bağlantı' : 'düğme'}: ${desc(el)}`});
  });
  let prev = 0;
  document.querySelectorAll('h1,h2,h3,h4,h5,h6').forEach(h => {
    const lvl = +h.tagName[1];
    if (prev && lvl > prev + 1) out.push({level: 'warning', msg: `Başlık seviyesi atlanmış: h${prev} → h${lvl} ("${h.innerText.trim().slice(0, 40)}")`});
    prev = lvl;
  });
  return out;
}
"""


@check("accessibility", "Temel erişilebilirlik", "Erişilebilirlik",
       "Dil bilgisi, görsellerin alt metni, form alanlarının etiketi, düğme/bağlantı adları ve başlık sırasını kontrol eder.")
def accessibility(ctx: CheckContext) -> CheckResult:
    issues = ctx.page.evaluate(A11Y_SCRIPT)
    if not issues:
        return CheckResult(PASSED, "Temel erişilebilirlik sorunları bulunmadı.")
    outcome = _worst(*(i["level"] for i in issues))
    n_fail = sum(i["level"] == FAILED for i in issues)
    n_warn = len(issues) - n_fail
    parts = [p for p in (f"{n_fail} sorun" if n_fail else "", f"{n_warn} uyarı" if n_warn else "") if p]
    return CheckResult(outcome, f"{' ve '.join(parts)} bulundu.", [i["msg"] for i in issues])


# ----------------------------------------------------------------------------- SEO
SEO_SCRIPT = """
() => ({
  title: document.title.trim(),
  description: (document.querySelector('meta[name="description"]')?.content || '').trim(),
  h1: [...document.querySelectorAll('h1')].map(h => h.innerText.trim()),
  viewport: !!document.querySelector('meta[name="viewport"]'),
  robots: (document.querySelector('meta[name="robots"]')?.content || '').toLowerCase(),
  canonical: document.querySelector('link[rel="canonical"]')?.href || '',
})
"""


@check("seo", "SEO temelleri", "SEO",
       "Sayfa başlığı, açıklama etiketi, H1 başlığı, viewport ve arama motorlarına kapalılık (noindex) durumunu kontrol eder.")
def seo(ctx: CheckContext) -> CheckResult:
    d = ctx.page.evaluate(SEO_SCRIPT)
    found: list[tuple[str, str]] = []
    if not d["title"]:
        found.append((FAILED, "Sayfa başlığı (<title>) yok."))
    elif not 10 <= len(d["title"]) <= 70:
        found.append((WARNING, f"Başlık uzunluğu {len(d['title'])} karakter; 10–70 arası önerilir: \"{d['title']}\""))
    if not d["description"]:
        found.append((WARNING, "Açıklama etiketi (meta description) yok."))
    elif not 50 <= len(d["description"]) <= 160:
        found.append((WARNING, f"Açıklama {len(d['description'])} karakter; 50–160 arası önerilir."))
    if not d["h1"]:
        found.append((WARNING, "Sayfada H1 başlığı yok."))
    elif len(d["h1"]) > 1:
        found.append((WARNING, f"{len(d['h1'])} adet H1 var; genellikle tek H1 önerilir."))
    if not d["viewport"]:
        found.append((WARNING, "Viewport etiketi yok; mobilde yanlış ölçeklenebilir."))
    if "noindex" in d["robots"]:
        found.append((WARNING, "Sayfa arama motorlarına kapalı (robots: noindex)."))

    info = [f"Başlık: {d['title'] or '—'}"]
    if d["canonical"]:
        info.append(f"Canonical: {d['canonical']}")
    if not found:
        return CheckResult(PASSED, "SEO temelleri yerinde.", info)
    outcome = _worst(*(o for o, _ in found))
    return CheckResult(outcome, f"{len(found)} SEO bulgusu.", [m for _, m in found] + info)


# ----------------------------------------------------------------------------- mobil
OVERFLOW_SCRIPT = """
() => {
  const w = document.documentElement.clientWidth;
  const offenders = [];
  if (document.documentElement.scrollWidth > w + 1) {
    document.querySelectorAll('body *').forEach(el => {
      const r = el.getBoundingClientRect();
      if (r.right > w + 1 && r.width > 0 && offenders.length < 10) {
        let s = el.tagName.toLowerCase();
        if (el.id) s += '#' + el.id;
        else if (typeof el.className === 'string' && el.className.trim()) s += '.' + el.className.trim().split(/\\s+/)[0];
        offenders.push(`${s} (sağ kenar ${Math.round(r.right)}px)`);
      }
    });
  }
  return {width: w, scrollWidth: document.documentElement.scrollWidth, offenders,
          viewport: !!document.querySelector('meta[name="viewport"]')};
}
"""


@check("mobile", "Mobil görünüm", "Görünüm",
       "Sayfayı telefon ekranı boyutunda (390×844) açar, yatay taşma olup olmadığını kontrol eder ve ekran görüntüsü alır.")
def mobile(ctx: CheckContext) -> CheckResult:
    context = ctx.browser.new_context(
        viewport={"width": 390, "height": 844}, is_mobile=ctx.browser.browser_type.name != "firefox",
        has_touch=True, locale="tr-TR",
    )
    try:
        page = context.new_page()
        page.goto(ctx.url, wait_until="load", timeout=30_000)
        d = page.evaluate(OVERFLOW_SCRIPT)
        shot = _screenshot(page, ctx.report_dir, "mobile")
    finally:
        context.close()
    details = [f"Ekran genişliği: {d['width']}px, sayfa genişliği: {d['scrollWidth']}px"]
    if not d["viewport"]:
        details.append("Viewport etiketi olmadığı için telefon sayfayı masaüstü gibi geniş çiziyor ve küçültüyor.")
    if d["scrollWidth"] > d["width"] + 1:
        return CheckResult(FAILED, "Sayfa telefonda yana taşıyor (yatay kaydırma çıkıyor).",
                           details + [f"Taşan öğe: {o}" for o in d["offenders"]], shot)
    if not d["viewport"]:
        return CheckResult(WARNING, "Yatay taşma yok ama viewport etiketi eksik.", details, shot)
    return CheckResult(PASSED, "Sayfa telefon ekranına sığıyor.", details, shot)


# ----------------------------------------------------------------------------- güvenlik
SECURITY_HEADERS = {
    "strict-transport-security": "HSTS (tarayıcıyı hep HTTPS kullanmaya zorlar)",
    "content-security-policy": "Content-Security-Policy (betik enjeksiyonuna karşı)",
    "x-content-type-options": "X-Content-Type-Options",
    "referrer-policy": "Referrer-Policy",
}


@check("security", "HTTPS ve güvenlik başlıkları", "Güvenlik",
       "Sitenin HTTPS kullanıp kullanmadığını ve yaygın güvenlik başlıklarını kontrol eder. Saldırı ya da tarama yapmaz.")
def security(ctx: CheckContext) -> CheckResult:
    url = urlparse(ctx.page.url)
    headers = {k.lower(): v for k, v in (ctx.response.all_headers() if ctx.response else {}).items()}
    found: list[tuple[str, str]] = []
    local = url.hostname in ("localhost", "127.0.0.1", "::1")
    if url.scheme != "https":
        found.append((WARNING if local else FAILED, "Site HTTPS kullanmıyor; veriler şifrelenmeden gönderiliyor."))
    for h, label in SECURITY_HEADERS.items():
        if h == "strict-transport-security" and url.scheme != "https":
            continue
        if h not in headers:
            found.append((WARNING, f"Eksik başlık: {label}"))
    if not found:
        return CheckResult(PASSED, "HTTPS etkin ve temel güvenlik başlıkları mevcut.")
    return CheckResult(_worst(*(o for o, _ in found)), f"{len(found)} güvenlik bulgusu.", [m for _, m in found])


# ----------------------------------------------------------------------------- metin
@check("text_present", "Metin sayfada var mı", "İçerik",
       "Belirttiğiniz metnin sayfada görünüp görünmediğini kontrol eder (büyük/küçük harf duyarsız).",
       params=[Param("text", "Aranacak metin", "ör. İletişim", required=True)])
def text_present(ctx: CheckContext) -> CheckResult:
    text = (ctx.params.get("text") or "").strip()
    if not text:
        return CheckResult(SKIPPED, "Aranacak metin girilmediği için atlandı.")
    body = ctx.page.inner_text("body")
    if text.casefold() in body.casefold():
        return CheckResult(PASSED, f"\"{text}\" sayfada bulundu.")
    return CheckResult(FAILED, f"\"{text}\" sayfada bulunamadı.")
