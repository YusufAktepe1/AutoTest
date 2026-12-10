"""Kapsamlı SEO kontrolleri.

Altı kontrol, arama motorlarının bir sayfaya baktığı başlıca alanları kapsar:
  seo_meta     başlık, açıklama, canonical, robots, dil, adres yapısı
  seo_content  H1 ve başlık yapısı, içerik miktarı, anahtar kelime uyumu, bağlantılar
  seo_images   alt metinleri, dosya boyutları, boyut bilgisi, modern biçimler, tembel yükleme
  seo_social   Open Graph / Twitter önizlemesi, favicon, yapılandırılmış veri (JSON-LD)
  seo_crawl    robots.txt, site haritası (sitemap.xml), http → https yönlendirmesi
  seo_speed    sunucu yanıtı, ilk/en büyük içerik çizimi, düzen kayması, sayfa ağırlığı, sıkıştırma

Hepsi tarayıcının kendi API'leriyle çalışır; ücretli bir hizmete bağlı değildir. Dış istekler
siteyi yormayacak kadar azdır (robots.txt, tek bir site haritası, paylaşım görseli, http sürümü).
"""
from __future__ import annotations

import json
import re
import time
import xml.etree.ElementTree as ET
from urllib.parse import urljoin, urlparse

from autotest.checks.base import ERR, INFO, OK, WARN, CheckContext, CheckResult, Finding, check

LIST_LIMIT = 10  # bir bulgunun ayrıntısında listelenecek en fazla öğe
MAX_SITEMAP_BYTES = 5 * 1024 * 1024

PAGE_DATA_SCRIPT = r"""
() => {
  const q = s => document.querySelector(s);
  const qa = s => [...document.querySelectorAll(s)];
  const meta = n => (q(`meta[name="${n}" i]`) || {}).content;
  const prop = n => (q(`meta[property="${n}" i]`) || q(`meta[name="${n}" i]`) || {}).content;
  const vw = window.innerWidth, vh = window.innerHeight;
  const text = (document.body && document.body.innerText) || '';
  return {
    titles: qa('head title').map(t => t.textContent.trim()),
    descriptions: qa('meta[name="description" i]').map(m => (m.content || '').trim()),
    canonicals: qa('link[rel="canonical" i]').map(l => l.href),
    robots: [meta('robots'), meta('googlebot')].filter(Boolean).join(', '),
    charset: !!(q('meta[charset]') || q('meta[http-equiv="content-type" i]')),
    lang: document.documentElement.getAttribute('lang') || '',
    viewport: meta('viewport') || '',
    hreflang: qa('link[rel="alternate" i][hreflang]').map(l => ({lang: l.hreflang, href: l.href})),
    og: {title: prop('og:title'), description: prop('og:description'), image: prop('og:image'),
         url: prop('og:url'), type: prop('og:type'), site_name: prop('og:site_name')},
    twitter: {card: prop('twitter:card'), image: prop('twitter:image')},
    favicon: qa('link[rel~="icon" i], link[rel="apple-touch-icon" i]').map(l => l.href)[0] || '',
    jsonld: qa('script[type="application/ld+json"]').map(s => s.textContent),
    microdata: qa('[itemscope][itemtype]').map(e => e.getAttribute('itemtype')).slice(0, 10),
    headings: qa('h1,h2,h3,h4,h5,h6').map(h => ({level: +h.tagName[1], text: h.innerText.trim() || h.textContent.trim()})),
    text,
    links: qa('a[href]').map(a => ({href: a.href, raw: a.getAttribute('href'), rel: (a.rel || '').toLowerCase(),
             // kapalı <details> içindeki bağlantılarda innerText boş gelir; textContent gerçek metni verir
             text: (a.innerText.trim() || a.textContent.trim() || a.getAttribute('aria-label') || a.title ||
                    [...a.querySelectorAll('img[alt]')].map(i => i.alt).join(' ')).trim()})),
    images: qa('img').map(img => {
      const r = img.getBoundingClientRect();
      return {src: img.currentSrc || img.src, alt: img.getAttribute('alt'), loading: img.loading || '',
              hasSize: img.hasAttribute('width') && img.hasAttribute('height') ||
                       !!(img.style.width && img.style.height) || !!getComputedStyle(img).aspectRatio.match(/\d/),
              naturalWidth: img.naturalWidth, naturalHeight: img.naturalHeight, complete: img.complete,
              shownWidth: Math.round(r.width), shownHeight: Math.round(r.height),
              belowFold: r.top > vh * 1.5};
    }),
    blockingScripts: qa('head script[src]').filter(s => !s.async && !s.defer && s.type !== 'module')
                       .map(s => s.src),
    domSize: document.getElementsByTagName('*').length,
  };
}
"""

PERF_SCRIPT = r"""
async () => {
  const nav = performance.getEntriesByType('navigation')[0] || {};
  const paints = Object.fromEntries(performance.getEntriesByType('paint').map(p => [p.name, p.startTime]));
  const observe = type => new Promise(resolve => {
    try {
      if (!PerformanceObserver.supportedEntryTypes.includes(type)) return resolve(null);
      const list = [];
      const po = new PerformanceObserver(l => list.push(...l.getEntries()));
      po.observe({type, buffered: true});
      setTimeout(() => { po.disconnect(); resolve(list); }, 300);
    } catch (e) { resolve(null); }
  });
  const lcp = await observe('largest-contentful-paint');
  const shifts = await observe('layout-shift');
  const resources = performance.getEntriesByType('resource').map(r => ({
    name: r.name, type: r.initiatorType, size: r.transferSize || 0, body: r.encodedBodySize || 0}));
  return {
    ttfb: nav.responseStart ? nav.responseStart - (nav.startTime || 0) : null,
    domContentLoaded: nav.domContentLoadedEventEnd || null,
    load: nav.loadEventEnd || null,
    htmlSize: nav.transferSize || nav.encodedBodySize || 0,
    fcp: paints['first-contentful-paint'] ?? null,
    lcp: lcp && lcp.length ? lcp[lcp.length - 1].startTime : null,
    cls: shifts ? shifts.filter(s => !s.hadRecentInput).reduce((a, s) => a + s.value, 0) : null,
    resources,
  };
}
"""

STOPWORDS = set("""
ve ile için bir bu şu da de mi mu mü ne ya veya ama gibi daha çok en her hem kadar olan olarak sonra önce
the and for with from your you our are this that home page sayfa ana anasayfa hoş geldiniz
""".split())

GENERIC_ANCHORS = {"tıklayın", "tıkla", "buraya tıklayın", "buraya", "burada", "devamı", "devamını oku",
                   "daha fazla", "detay", "detaylar", "incele", "link", "bağlantı", "click here", "here",
                   "read more", "more", "learn more"}


def page_data(ctx: CheckContext) -> dict:
    if "seo" not in ctx.cache:
        ctx.cache["seo"] = ctx.page.evaluate(PAGE_DATA_SCRIPT)
    return ctx.cache["seo"]


def bullet_list(items: list[str]) -> str:
    shown = items[:LIST_LIMIT]
    more = len(items) - len(shown)
    return "\n".join(shown) + (f"\n… ve {more} tane daha" if more > 0 else "")


def kb(n: float) -> str:
    return f"{n / 1024 / 1024:.1f} MB" if n >= 1024 * 1024 else f"{n / 1024:.0f} KB"


def summarize(findings: list[Finding], clean: str, label: str) -> str:
    errors = sum(f.level == ERR for f in findings)
    warnings = sum(f.level == WARN for f in findings)
    if not errors and not warnings:
        return clean
    parts = []
    if errors:
        parts.append(f"{errors} sorun")
    if warnings:
        parts.append(f"{warnings} iyileştirme önerisi")
    return f"{' ve '.join(parts)} bulundu."


def words(text: str) -> list[str]:
    return re.findall(r"[0-9A-Za-zÇĞİÖŞÜçğıöşüÂâÎîÛû]+", text)


def keywords(text: str) -> set[str]:
    return {w.casefold() for w in words(text) if len(w) > 3 and w.casefold() not in STOPWORDS}


def polite_get(ctx: CheckContext, url: str, method: str = "get", **kw):
    """Hedef siteye tek bir istek atar; ardından `request_delay` kadar bekler."""
    try:
        fn = ctx.page.request.head if method == "head" else ctx.page.request.get
        return fn(url, timeout=10_000, **kw)
    finally:
        time.sleep(ctx.request_delay)


# ============================================================================ 1. meta
@check("seo_meta", "SEO: başlık, açıklama ve meta etiketleri", "SEO",
       "Google sonuçlarında görünen başlık ve açıklamayı, sayfanın dizine eklenmesini engelleyen ayarları, "
       "canonical (asıl adres) etiketini, dil ve karakter bilgisini ve adres (URL) yapısını kontrol eder.")
def seo_meta(ctx: CheckContext) -> CheckResult:
    d = page_data(ctx)
    f: list[Finding] = []

    # --- başlık
    titles = d["titles"]
    title = titles[0] if titles else ""
    title_why = ("Başlık, Google sonuçlarında tıklanan mavi yazıdır ve sayfanın ne hakkında olduğunu "
                 "arama motoruna söyleyen en önemli işarettir.")
    if not title:
        f.append(Finding(ERR, "Sayfa başlığı (title) yok", why=title_why,
                         fix="<head> içine sayfayı anlatan bir başlık ekleyin: "
                             "<title>Ankara Diş Kliniği | Gülüş Ağız ve Diş Sağlığı</title>"))
    elif len(title) < 10:
        f.append(Finding(ERR, "Sayfa başlığı çok kısa", f"\"{title}\" ({len(title)} karakter)", why=title_why,
                         fix="Başlığı 30–60 karakter arasında, sayfanın konusunu ve markanızı içerecek şekilde "
                             "yazın."))
    elif len(title) < 30:
        f.append(Finding(WARN, "Sayfa başlığı kısa", f"\"{title}\" ({len(title)} karakter)", why=title_why,
                         fix="30–60 karakter idealdir. Konuyu daha açık anlatan bir ya da iki kelime ekleyin."))
    elif len(title) > 65:
        f.append(Finding(WARN, "Sayfa başlığı uzun, Google'da kesilebilir", f"\"{title}\" ({len(title)} karakter)",
                         why="Google yaklaşık 60 karakterden sonrasını \"…\" ile keser; önemli kelimeler görünmeyebilir.",
                         fix="Başlığı 60 karakterin altına indirin; en önemli kelimeleri başa alın."))
    else:
        f.append(Finding(OK, "Sayfa başlığı uygun uzunlukta", f"\"{title}\" ({len(title)} karakter)"))
    if len(titles) > 1:
        f.append(Finding(WARN, "Sayfada birden fazla başlık (title) etiketi var", bullet_list(titles),
                         why="Arama motoru hangisini kullanacağını tahmin etmek zorunda kalır.",
                         fix="Yalnızca bir <title> etiketi bırakın."))

    # --- açıklama
    descs = d["descriptions"]
    desc = descs[0] if descs else ""
    desc_why = ("Açıklama, Google sonuçlarında başlığın altında görünen metindir. İyi bir açıklama tıklanma "
                "oranını artırır; yoksa Google sayfadan rastgele bir parça seçer.")
    if not desc:
        f.append(Finding(ERR, "Sayfa açıklaması (meta description) yok", why=desc_why,
                         fix="<head> içine 70–160 karakterlik bir açıklama ekleyin: "
                             "<meta name=\"description\" content=\"…\">"))
    elif len(desc) < 70:
        f.append(Finding(WARN, "Sayfa açıklaması kısa", f"\"{desc}\" ({len(desc)} karakter)", why=desc_why,
                         fix="70–160 karakter idealdir. Sayfada ne bulunduğunu ve ziyaretçinin neden tıklaması "
                             "gerektiğini anlatın."))
    elif len(desc) > 160:
        f.append(Finding(WARN, "Sayfa açıklaması uzun, Google'da kesilebilir", f"{len(desc)} karakter",
                         why="Google yaklaşık 160 karakterden sonrasını keser.",
                         fix="Açıklamayı 160 karakterin altına indirin."))
    else:
        f.append(Finding(OK, "Sayfa açıklaması uygun uzunlukta", f"{len(desc)} karakter"))
    if len(descs) > 1:
        f.append(Finding(WARN, "Birden fazla açıklama (meta description) etiketi var", f"{len(descs)} tane",
                         why="Arama motoru hangisini kullanacağını bilemez.",
                         fix="Yalnızca bir açıklama etiketi bırakın."))
    if title and desc and title.casefold() == desc.casefold():
        f.append(Finding(WARN, "Açıklama, başlığın aynısı",
                         why="Aynı metni iki kez göstermek, ziyaretçiye ek bilgi vermez.",
                         fix="Açıklamada başlıkta olmayan ayrıntılara yer verin."))

    # --- dizine ekleme engelleri
    robots = (d["robots"] or "").lower()
    header_robots = ""
    if ctx.response:
        header_robots = (ctx.response.all_headers().get("x-robots-tag") or "").lower()
    if "noindex" in robots or "noindex" in header_robots:
        where = "robots meta etiketi" if "noindex" in robots else "X-Robots-Tag sunucu başlığı"
        f.append(Finding(ERR, "Sayfa Google'dan gizlenmiş (noindex)", f"{where}: {robots or header_robots}",
                         why="Bu ayar varken sayfa arama sonuçlarında hiç görünmez.",
                         fix="Sayfanın aranabilir olmasını istiyorsanız noindex ifadesini kaldırın. (Site "
                             "yapım aşamasında bilerek eklendiyse yayına çıkarken kaldırmayı unutmayın.)"))
    else:
        f.append(Finding(OK, "Sayfanın arama sonuçlarında görünmesine engel yok"))
    if "nofollow" in robots or "nofollow" in header_robots:
        f.append(Finding(WARN, "Sayfadaki bağlantılar takip edilmiyor (nofollow)",
                         why="Arama motoru bu sayfadaki bağlantılardan diğer sayfalarınıza geçmez.",
                         fix="Bilerek eklenmediyse robots etiketindeki nofollow ifadesini kaldırın."))

    # --- canonical
    canon = d["canonicals"]
    canon_why = ("Canonical etiketi, aynı içerik birden fazla adreste açılabildiğinde (ör. ?utm=… ekli adresler) "
                 "Google'a asıl adresin hangisi olduğunu söyler; yoksa sıralama gücü bölünebilir.")
    if not canon:
        f.append(Finding(WARN, "Asıl adres (canonical) etiketi yok", why=canon_why,
                         fix=f"<head> içine ekleyin: <link rel=\"canonical\" href=\"{ctx.page.url}\">"))
    elif len(set(canon)) > 1:
        f.append(Finding(ERR, "Birden fazla, birbirinden farklı canonical etiketi var", bullet_list(canon),
                         why="Çelişen etiketler varsa Google hepsini yok sayar.",
                         fix="Yalnızca bir canonical etiketi bırakın."))
    else:
        c = urlparse(canon[0])
        here = urlparse(ctx.page.url)
        if c.netloc != here.netloc:
            f.append(Finding(WARN, "Canonical başka bir alan adını gösteriyor", canon[0],
                             why="Bu sayfa başka bir sitenin kopyası olarak işaretlenmiş; arama sonuçlarında o site "
                                 "gösterilir.",
                             fix="Bilerek yapılmadıysa canonical adresini bu sayfanın kendi adresi yapın."))
        elif c.path.rstrip("/") != here.path.rstrip("/"):
            f.append(Finding(INFO, "Canonical başka bir sayfayı gösteriyor",
                             f"{canon[0]}\nBu sayfa arama sonuçlarında o adresle temsil edilir."))
        else:
            f.append(Finding(OK, "Asıl adres (canonical) etiketi doğru", canon[0]))

    # --- dil, karakter, mobil
    if d["lang"]:
        f.append(Finding(OK, "Sayfa dili belirtilmiş", d["lang"]))
    else:
        f.append(Finding(WARN, "Sayfa dili belirtilmemiş",
                         why="Arama motoru sayfayı doğru dildeki aramalarda göstermek için bu bilgiyi kullanır.",
                         fix="<html lang=\"tr\"> şeklinde dil ekleyin."))
    if not d["charset"]:
        f.append(Finding(WARN, "Karakter kodlaması belirtilmemiş",
                         why="Türkçe karakterler (ç, ğ, ş…) arama sonuçlarında bozuk görünebilir.",
                         fix="<head> içine en başa ekleyin: <meta charset=\"utf-8\">"))
    if not d["viewport"]:
        f.append(Finding(ERR, "Mobil uyum etiketi (viewport) yok",
                         why="Google sıralamayı sayfanın mobil sürümüne göre yapar; bu etiket olmadan sayfa mobil "
                             "uyumlu sayılmaz.",
                         fix="<head> içine ekleyin: <meta name=\"viewport\" content=\"width=device-width, "
                             "initial-scale=1\">"))
    else:
        f.append(Finding(OK, "Mobil uyum etiketi (viewport) var"))

    # --- hreflang
    if d["hreflang"]:
        bad = [h["lang"] for h in d["hreflang"]
               if not re.fullmatch(r"(?i)x-default|[a-z]{2,3}(-[a-z0-9]{2,4})?", h["lang"])]
        if bad:
            f.append(Finding(WARN, "Hatalı dil kodu (hreflang)", ", ".join(bad),
                             why="Hatalı kodları Google yok sayar.",
                             fix="Dil kodlarını \"tr\", \"en\", \"en-GB\" biçiminde yazın."))
        else:
            f.append(Finding(OK, "Dil seçenekleri (hreflang) tanımlı",
                             ", ".join(h["lang"] for h in d["hreflang"][:LIST_LIMIT])))

    # --- adres yapısı
    u = urlparse(ctx.page.url)
    path = u.path
    url_issues = []
    if len(ctx.page.url) > 100:
        url_issues.append(f"adres çok uzun ({len(ctx.page.url)} karakter)")
    if re.search(r"[A-Z]", path):
        url_issues.append("büyük harf içeriyor")
    if "_" in path:
        url_issues.append("kelimeler alt çizgiyle (_) ayrılmış; tire (-) tercih edilir")
    if u.query and len(u.query.split("&")) > 2:
        url_issues.append("çok sayıda parametre (?a=…&b=…) içeriyor")
    if url_issues:
        f.append(Finding(WARN, "Adres (URL) yapısı iyileştirilebilir", "\n".join(url_issues),
                         why="Kısa, okunabilir adresler hem ziyaretçiye hem arama motoruna sayfanın konusunu anlatır.",
                         fix="Küçük harfli, kelimeleri tire ile ayrılmış kısa adresler kullanın: "
                             "/hizmetler/dis-beyazlatma"))
    else:
        f.append(Finding(OK, "Adres (URL) yapısı okunabilir", ctx.page.url))

    return CheckResult(summarize(f, "Başlık, açıklama ve meta etiketleri uygun.", "Meta etiketleri"), f)


# ============================================================================ 2. içerik
@check("seo_content", "SEO: başlıklar ve içerik", "SEO",
       "Ana başlığı (H1) ve alt başlıkların sırasını, sayfadaki yazı miktarını, başlıktaki kelimelerin "
       "içerikte geçip geçmediğini ve sayfa içi bağlantıları kontrol eder.")
def seo_content(ctx: CheckContext) -> CheckResult:
    d = page_data(ctx)
    f: list[Finding] = []
    heads = d["headings"]
    h1s = [h["text"] for h in heads if h["level"] == 1]

    # --- H1
    h1_why = "H1, sayfanın ana başlığıdır. Arama motoru sayfanın konusunu anlamak için ilk ona bakar."
    if not h1s:
        f.append(Finding(ERR, "Sayfada ana başlık (H1) yok", why=h1_why,
                         fix="Sayfanın en üstüne konuyu anlatan tek bir ana başlık ekleyin: <h1>Diş Beyazlatma</h1>"))
    else:
        if len(h1s) > 1:
            f.append(Finding(WARN, "Birden fazla ana başlık (H1) var", bullet_list(h1s),
                             why="Birden çok H1, sayfanın asıl konusunu belirsizleştirir.",
                             fix="Tek bir H1 bırakın; diğerlerini H2 yapın."))
        if not h1s[0]:
            f.append(Finding(ERR, "Ana başlık (H1) boş", why=h1_why, fix="H1'in içine metin yazın."))
        elif len(h1s[0]) > 70:
            f.append(Finding(WARN, "Ana başlık (H1) çok uzun", f"{len(h1s[0])} karakter",
                             why="Uzun başlıklar konuyu sulandırır.", fix="H1'i 70 karakterin altında tutun."))
        if len(h1s) == 1 and h1s[0]:
            f.append(Finding(OK, "Tek bir ana başlık (H1) var", f"\"{h1s[0]}\""))

    # --- başlık sırası
    skips, prev = [], 0
    for h in heads:
        if prev and h["level"] > prev + 1:
            skips.append(f"H{prev} → H{h['level']} (\"{h['text'][:40]}\")")
        prev = h["level"]
    if heads and heads[0]["level"] != 1 and h1s:
        skips.insert(0, f"ilk başlık H{heads[0]['level']}, H1 değil")
    if skips:
        f.append(Finding(WARN, "Başlık sırası düzensiz", bullet_list(skips),
                         why="Başlıklar sayfanın içindekiler tablosu gibidir; atlanan seviyeler yapıyı bozar.",
                         fix="Başlıkları sırayla kullanın: H1 → H2 → H3."))
    elif len(heads) > 1:
        f.append(Finding(OK, "Başlıklar düzgün sıralanmış", f"{len(heads)} başlık"))

    # --- içerik miktarı
    n_words = len(words(d["text"]))
    if n_words < 100:
        f.append(Finding(WARN, "Sayfada çok az yazı var", f"{n_words} kelime",
                         why="Arama motorları az içerikli sayfaları genellikle üst sıralarda göstermez; sayfanın "
                             "konusunu anlamakta zorlanır.",
                         fix="Konuyu anlatan en az 300 kelimelik özgün bir metin ekleyin. (Giriş, iletişim gibi "
                             "sayfalarda az yazı normaldir.)"))
    elif n_words < 300:
        f.append(Finding(INFO, "Sayfadaki yazı miktarı az", f"{n_words} kelime. Bilgi veren sayfalarda 300+ "
                                                           "kelime önerilir."))
    else:
        f.append(Finding(OK, "Sayfada yeterli yazı var", f"{n_words} kelime"))

    # --- anahtar kelime uyumu
    title = d["titles"][0] if d["titles"] else ""
    title_kw = keywords(title)
    if title_kw:
        body_kw = keywords(d["text"])
        h1_kw = keywords(" ".join(h1s))
        missing_body = sorted(title_kw - body_kw)
        if len(missing_body) == len(title_kw):
            f.append(Finding(WARN, "Başlıktaki kelimeler sayfa içeriğinde geçmiyor", ", ".join(sorted(title_kw)),
                             why="Başlıkta vaat edilen konu içerikte geçmiyorsa, arama motoru sayfanın o konuyla "
                                 "ilgili olduğuna inanmaz.",
                             fix="Başlıktaki ana kelimeleri H1'de ve ilk paragrafta doğal biçimde kullanın."))
        elif h1s and not (title_kw & h1_kw):
            f.append(Finding(INFO, "Başlık (title) ile ana başlık (H1) farklı konulardan bahsediyor",
                             f"Başlık: \"{title}\"\nH1: \"{h1s[0]}\""))
        else:
            f.append(Finding(OK, "Başlıktaki kelimeler içerikte geçiyor",
                             ", ".join(sorted(title_kw & body_kw)[:LIST_LIMIT])))

    # --- bağlantılar
    here = urlparse(ctx.page.url)
    links = [l for l in d["links"] if urlparse(l["href"]).scheme in ("http", "https")]
    internal = [l for l in links if urlparse(l["href"]).netloc == here.netloc]
    external = [l for l in links if urlparse(l["href"]).netloc != here.netloc]
    if not internal:
        f.append(Finding(WARN, "Sayfadan sitenin diğer sayfalarına bağlantı yok",
                         why="Arama motorları diğer sayfalarınızı bağlantıları izleyerek bulur. Bağlantısız sayfa, "
                             "\"çıkmaz sokak\" gibidir.",
                         fix="Menü, ilgili sayfalar ya da metin içi bağlantılarla diğer sayfalarınıza bağlantı verin."))
    generic = sorted({l["text"] for l in links if l["text"].casefold().strip(" .…!>»") in GENERIC_ANCHORS})
    if generic:
        f.append(Finding(WARN, "Anlamsız bağlantı metinleri", ", ".join(f"\"{g}\"" for g in generic),
                         why="Arama motoru, bağlantının gittiği sayfanın konusunu bağlantı metninden anlar. "
                             "\"Buraya tıklayın\" hiçbir şey anlatmaz.",
                         fix="Bağlantı metninde gidilen sayfayı anlatın: \"buraya tıklayın\" yerine "
                             "\"fiyat listesini inceleyin\"."))
    no_text = [l["raw"] for l in links if not l["text"]]
    if no_text:
        f.append(Finding(WARN, "Metni olmayan bağlantılar", bullet_list(no_text),
                         why="Metinsiz bağlantının nereye gittiğini arama motoru da ekran okuyucu da anlayamaz.",
                         fix="Bağlantıya metin ya da simgeyse aria-label / görsel alt metni ekleyin."))
    nofollow_internal = [l["raw"] for l in internal if "nofollow" in l["rel"]]
    if nofollow_internal:
        f.append(Finding(WARN, "Site içi bağlantılarda nofollow kullanılmış", bullet_list(nofollow_internal),
                         why="Kendi sayfalarınıza verdiğiniz bağlantıları arama motorunun izlemesini engeller.",
                         fix="Site içi bağlantılardan rel=\"nofollow\" ifadesini kaldırın."))
    if len(links) > 300:
        f.append(Finding(WARN, "Sayfada çok fazla bağlantı var", f"{len(links)} bağlantı",
                         why="Bağlantıların değeri bölünür ve önemli sayfalarınız öne çıkmaz.",
                         fix="Gereksiz bağlantıları azaltın."))
    f.append(Finding(INFO, "Bağlantı sayısı", f"{len(internal)} site içi, {len(external)} dış bağlantı"))

    return CheckResult(summarize(f, "Başlık yapısı ve içerik uygun.", "Başlıklar ve içerik"), f)


# ============================================================================ 3. görseller
@check("seo_images", "SEO: görseller", "SEO",
       "Görsellerin açıklamalarını (alt metni), dosya boyutlarını, gereğinden büyük olup olmadıklarını, "
       "boyut bilgisini, modern biçimleri (WebP/AVIF) ve tembel yüklemeyi kontrol eder.")
def seo_images(ctx: CheckContext) -> CheckResult:
    d = page_data(ctx)
    imgs = [i for i in d["images"] if i["src"]]
    f: list[Finding] = []
    if not imgs:
        return CheckResult("Sayfada görsel yok.", [Finding(INFO, "Sayfada görsel bulunmuyor")])

    def name(src: str) -> str:
        return urlparse(src).path.rsplit("/", 1)[-1] or src

    broken = [i["src"] for i in imgs if i["complete"] and i["naturalWidth"] == 0]
    if broken:
        f.append(Finding(ERR, f"{len(broken)} görsel yüklenemiyor", bullet_list(broken),
                         why="Ziyaretçi boş kutu görür; arama motoru da görseli dizine ekleyemez.",
                         fix="Görsel dosyasının sunucuda olduğundan ve adresinin doğru olduğundan emin olun."))

    no_alt = [i["src"] for i in imgs if i["alt"] is None]
    if no_alt:
        f.append(Finding(ERR, f"{len(no_alt)} görselin açıklaması (alt metni) yok", bullet_list(no_alt),
                         why="Google görselin ne gösterdiğini alt metninden anlar; alt metni olmayan görseller "
                             "Google Görseller aramasında çıkmaz. Görme engelli ziyaretçiler de görseli bilemez.",
                         fix="Her görsele ne gösterdiğini anlatan kısa bir açıklama ekleyin: "
                             "<img src=\"…\" alt=\"Beyaz seramik kahve fincanı\">"))
    else:
        f.append(Finding(OK, "Tüm görsellerin alt metni var", f"{len(imgs)} görsel"))
    long_alt = [f"{name(i['src'])}: {len(i['alt'])} karakter" for i in imgs if i["alt"] and len(i["alt"]) > 125]
    if long_alt:
        f.append(Finding(WARN, "Çok uzun alt metinleri", bullet_list(long_alt),
                         why="Uzun alt metinleri anahtar kelime doldurma gibi algılanabilir.",
                         fix="Alt metnini 125 karakterin altında, kısa ve açıklayıcı tutun."))
    file_alt = [f"{name(i['src'])}: \"{i['alt']}\"" for i in imgs
                if i["alt"] and re.search(r"\.(jpe?g|png|gif|webp|avif|svg)$|^(img|image|dsc|photo)[-_ ]?\d+",
                                          i["alt"].strip(), re.I)]
    if file_alt:
        f.append(Finding(WARN, "Alt metni olarak dosya adı yazılmış", bullet_list(file_alt),
                         why="\"IMG_2041.jpg\" gibi bir açıklama görsel hakkında bilgi vermez.",
                         fix="Alt metnine görselin ne gösterdiğini yazın."))

    # dosya boyutları (performans kayıtlarından)
    perf = ctx.page.evaluate(
        "() => performance.getEntriesByType('resource').filter(r => r.initiatorType === 'img' || "
        "/\\.(png|jpe?g|gif|webp|avif|svg)(\\?|$)/i.test(r.name)).map(r => [r.name, r.encodedBodySize || r.transferSize || 0])")
    sizes = {name_: size for name_, size in perf}
    huge = [f"{name(s)}: {kb(n)}" for s, n in sizes.items() if n > 1024 * 1024]
    big = [f"{name(s)}: {kb(n)}" for s, n in sizes.items() if 200 * 1024 < n <= 1024 * 1024]
    if huge:
        f.append(Finding(ERR, "Çok büyük görsel dosyaları (1 MB üstü)", bullet_list(huge),
                         why="Büyük görseller sayfayı yavaşlatır; özellikle mobil veriyle gezenler bekler ve "
                             "sayfayı terk eder. Hız, Google sıralamasını etkiler.",
                         fix="Görselleri sıkıştırın (ör. ücretsiz Squoosh.app) ve WebP biçimine çevirin."))
    if big:
        f.append(Finding(WARN, "Büyük görsel dosyaları (200 KB üstü)", bullet_list(big),
                         why="Sayfanın açılmasını yavaşlatır.",
                         fix="Görselleri sıkıştırın ya da WebP/AVIF biçimine çevirin."))
    if sizes and not huge and not big:
        f.append(Finding(OK, "Görsel dosya boyutları makul", f"en büyüğü {kb(max(sizes.values()))}"))

    oversized = [f"{name(i['src'])}: dosya {i['naturalWidth']}px, ekranda {i['shownWidth']}px"
                 for i in imgs if i["shownWidth"] > 0 and i["naturalWidth"] > 2 * i["shownWidth"] + 50]
    if oversized:
        f.append(Finding(WARN, "Ekranda gösterildiğinden çok daha büyük görseller", bullet_list(oversized),
                         why="Ziyaretçi, ekranda küçük görünen bir görsel için büyük bir dosya indirir.",
                         fix="Görseli gösterileceği boyuta yakın ölçüde kaydedin ya da srcset ile farklı boyutlar "
                             "sunun."))

    no_size = [name(i["src"]) for i in imgs if not i["hasSize"]]
    if no_size:
        f.append(Finding(WARN, "Boyutu (width/height) belirtilmemiş görseller", bullet_list(no_size),
                         why="Görsel yüklenince altındaki içerik aşağı kayar (düzen kayması). Google bunu "
                             "\"CLS\" ölçüsüyle cezalandırır; ziyaretçi yanlış yere tıklayabilir.",
                         fix="Görsele genişlik ve yükseklik ekleyin: <img src=\"…\" width=\"800\" height=\"600\" "
                             "alt=\"…\">"))

    raster = [i for i in imgs if re.search(r"\.(jpe?g|png)(\?|$)", i["src"], re.I)]
    if len(raster) >= 3 and not any(re.search(r"\.(webp|avif)(\?|$)", i["src"], re.I) for i in imgs):
        f.append(Finding(INFO, "Modern görsel biçimi kullanılmıyor",
                         f"{len(raster)} JPG/PNG görsel. WebP ya da AVIF, aynı kalitede %25–50 daha küçüktür."))

    lazy = [name(i["src"]) for i in imgs if i["belowFold"] and i["loading"] != "lazy"]
    if lazy:
        f.append(Finding(INFO, "Ekranın altındaki görseller hemen yükleniyor",
                         bullet_list(lazy) + "\nloading=\"lazy\" eklenirse yalnızca görülünce yüklenir."))

    return CheckResult(summarize(f, f"{len(imgs)} görselin hepsi SEO açısından uygun.", "Görseller"), f)


# ============================================================================ 4. sosyal + yapılandırılmış veri
@check("seo_social", "SEO: sosyal medya önizlemesi ve yapılandırılmış veri", "SEO",
       "Sayfa WhatsApp, Facebook, LinkedIn ya da X'te paylaşıldığında görünen önizlemeyi (Open Graph), "
       "site simgesini (favicon) ve Google'ın zengin sonuçlar için kullandığı yapılandırılmış veriyi "
       "(JSON-LD) kontrol eder.")
def seo_social(ctx: CheckContext) -> CheckResult:
    d = page_data(ctx)
    og, tw = d["og"], d["twitter"]
    f: list[Finding] = []
    share_why = ("Sayfa bir sosyal medya uygulamasında paylaşıldığında başlık, açıklama ve görsel bu etiketlerden "
                 "alınır. Eksikse paylaşım sönük görünür ve daha az tıklanır.")

    missing = [name for key, name in (("title", "og:title"), ("description", "og:description"),
                                      ("image", "og:image")) if not og.get(key)]
    if missing:
        f.append(Finding(WARN, "Paylaşım önizlemesi (Open Graph) eksik", ", ".join(missing), why=share_why,
                         fix="<head> içine ekleyin:\n<meta property=\"og:title\" content=\"…\">\n"
                             "<meta property=\"og:description\" content=\"…\">\n"
                             "<meta property=\"og:image\" content=\"https://siteniz.com/paylasim.jpg\">"))
    else:
        f.append(Finding(OK, "Paylaşım önizlemesi (Open Graph) tanımlı", og["title"]))
    if og.get("image"):
        img = og["image"]
        if not urlparse(img).scheme:
            f.append(Finding(WARN, "Paylaşım görselinin adresi tam değil", img,
                             why="Sosyal medya siteleri göreli adresleri (ör. /img/a.jpg) okuyamaz.",
                             fix="Tam adres yazın: https://siteniz.com/img/a.jpg"))
            img = urljoin(ctx.page.url, img)
        try:
            resp = polite_get(ctx, img, method="head")
            if resp.status in (405, 501):
                resp = polite_get(ctx, img)
            if resp.status >= 400:
                f.append(Finding(ERR, "Paylaşım görseli açılmıyor", f"{img} → HTTP {resp.status}",
                                 why="Paylaşımlarda görsel yerine boş alan görünür.",
                                 fix="og:image adresini çalışan bir görselle değiştirin (önerilen: 1200×630 piksel)."))
            else:
                f.append(Finding(OK, "Paylaşım görseli erişilebilir", img))
        except Exception as exc:
            f.append(Finding(WARN, "Paylaşım görseline ulaşılamadı", f"{img}: {str(exc).splitlines()[0]}"))
    if not og.get("url") or not og.get("type"):
        f.append(Finding(INFO, "İsteğe bağlı Open Graph etiketleri eksik",
                         ", ".join(n for k, n in (("url", "og:url"), ("type", "og:type")) if not og.get(k))))
    if not tw.get("card"):
        f.append(Finding(INFO, "X (Twitter) kart etiketi yok",
                         "<meta name=\"twitter:card\" content=\"summary_large_image\"> eklenirse X'te büyük görselli "
                         "önizleme çıkar."))

    # favicon
    favicon = d["favicon"]
    if favicon:
        f.append(Finding(OK, "Site simgesi (favicon) tanımlı", favicon))
    else:
        try:
            resp = polite_get(ctx, urljoin(ctx.page.url, "/favicon.ico"), method="head")
            ok = resp.status < 400
        except Exception:
            ok = False
        if ok:
            f.append(Finding(OK, "Site simgesi (favicon) var", "/favicon.ico"))
        else:
            f.append(Finding(WARN, "Site simgesi (favicon) yok",
                             why="Google mobil arama sonuçlarında sitenizin yanında bu simgeyi gösterir; yoksa "
                                 "genel bir dünya simgesi çıkar. Tarayıcı sekmesinde de siteniz tanınmaz.",
                             fix="Logonuzdan 48×48 piksel bir simge hazırlayın ve <head> içine ekleyin: "
                                 "<link rel=\"icon\" href=\"/favicon.png\">"))

    # yapılandırılmış veri
    types: list[str] = []
    invalid = 0
    no_type = 0
    for raw in d["jsonld"]:
        try:
            data = json.loads(raw)
        except ValueError:
            invalid += 1
            continue
        items = data if isinstance(data, list) else data.get("@graph", [data]) if isinstance(data, dict) else []
        for item in items:
            if not isinstance(item, dict):
                continue
            t = item.get("@type")
            if not t:
                no_type += 1
            else:
                types.extend(t if isinstance(t, list) else [str(t)])
    types += [m.rsplit("/", 1)[-1] for m in d["microdata"]]
    sd_why = ("Yapılandırılmış veri, Google'a sayfanın ne olduğunu (işletme, ürün, makale, etkinlik…) makinenin "
              "anlayacağı dilde söyler. Arama sonuçlarında yıldız, fiyat, adres gibi \"zengin sonuç\"lar bununla "
              "çıkar.")
    if invalid:
        f.append(Finding(ERR, "Hatalı yapılandırılmış veri (JSON-LD okunamıyor)", f"{invalid} blok",
                         why="Hatalı veriyi Google tamamen yok sayar.",
                         fix="JSON-LD kodunu Google'ın ücretsiz \"Zengin Sonuç Testi\" aracıyla kontrol edip düzeltin."))
    if no_type:
        f.append(Finding(WARN, "Türü (@type) belirtilmemiş yapılandırılmış veri", f"{no_type} öğe",
                         why=sd_why, fix="Her öğeye bir tür ekleyin: \"@type\": \"Organization\""))
    if types:
        f.append(Finding(OK, "Yapılandırılmış veri var", ", ".join(dict.fromkeys(types))))
    elif not invalid:
        f.append(Finding(WARN, "Yapılandırılmış veri (JSON-LD) yok", why=sd_why,
                         fix="Sitenize uygun bir şema ekleyin. Örneğin işletmeler için:\n"
                             "<script type=\"application/ld+json\">{\"@context\": \"https://schema.org\", "
                             "\"@type\": \"LocalBusiness\", \"name\": \"…\", \"address\": \"…\"}</script>"))

    return CheckResult(summarize(f, "Paylaşım önizlemesi ve yapılandırılmış veri uygun.",
                                 "Sosyal medya ve yapılandırılmış veri"), f)


# ============================================================================ 5. taranabilirlik
def robots_rules(text: str) -> tuple[list[tuple[str, str]], list[str]]:
    """robots.txt içinden '*' (ya da Googlebot) için geçerli kuralları ve Sitemap satırlarını çıkarır."""
    groups: list[tuple[list[str], list[tuple[str, str]]]] = []
    sitemaps: list[str] = []
    agents: list[str] = []
    rules: list[tuple[str, str]] = []
    last_was_agent = False
    for line in text.splitlines():
        line = line.split("#", 1)[0].strip()
        if ":" not in line:
            continue
        key, value = (x.strip() for x in line.split(":", 1))
        key = key.lower()
        if key == "user-agent":
            if not last_was_agent and agents:
                groups.append((agents, rules))
                agents, rules = [], []
            agents.append(value.lower())
            last_was_agent = True
            continue
        last_was_agent = False
        if key in ("allow", "disallow"):
            rules.append((key, value))
        elif key == "sitemap":
            sitemaps.append(value)
    if agents:
        groups.append((agents, rules))
    for wanted in ("googlebot", "*"):
        for ags, rs in groups:
            if wanted in ags:
                return rs, sitemaps
    return [], sitemaps


def robots_blocks(rules: list[tuple[str, str]], path: str) -> str | None:
    """Verilen yol engelleniyorsa engelleyen kuralı döndürür (en uzun eşleşme kazanır)."""
    best: tuple[int, str, str] | None = None
    for kind, pattern in rules:
        if not pattern:
            continue
        rx = "^" + re.escape(pattern).replace(r"\*", ".*").replace(r"\$", "$")
        if re.match(rx, path) and (best is None or len(pattern) > best[0] or
                                   (len(pattern) == best[0] and kind == "allow")):
            best = (len(pattern), kind, pattern)
    return f"Disallow: {best[2]}" if best and best[1] == "disallow" else None


@check("seo_crawl", "SEO: taranabilirlik (robots.txt ve site haritası)", "SEO",
       "Arama motorlarının sitenizi gezebilmesi için gereken robots.txt ve site haritası (sitemap.xml) "
       "dosyalarını ve http adresinin https'e yönlendirilip yönlendirilmediğini kontrol eder. "
       "Siteye en fazla birkaç istek atar. Çok sayfalı taramada bir kez çalışır.", scope="site")
def seo_crawl(ctx: CheckContext) -> CheckResult:
    f: list[Finding] = []
    here = urlparse(ctx.page.url)
    root = f"{here.scheme}://{here.netloc}"
    path = here.path or "/"
    if here.query:
        path += "?" + here.query

    # --- robots.txt
    sitemaps: list[str] = []
    try:
        resp = polite_get(ctx, f"{root}/robots.txt")
        if resp.status == 404:
            f.append(Finding(WARN, "robots.txt dosyası yok", f"{root}/robots.txt → 404",
                             why="robots.txt, arama motorlarına sitenizde neyi gezip neyi gezmeyeceklerini ve site "
                                 "haritanızın yerini söyler. Yokluğu sıralamayı bozmaz ama site haritasını bulmayı "
                                 "zorlaştırır.",
                             fix="Sitenin köküne şu içerikle bir robots.txt dosyası koyun:\n"
                                 f"User-agent: *\nAllow: /\nSitemap: {root}/sitemap.xml"))
        elif resp.status >= 500:
            f.append(Finding(ERR, "robots.txt sunucu hatası veriyor", f"HTTP {resp.status}",
                             why="Google, robots.txt'ye ulaşamazsa güvenli tarafta kalıp siteyi gezmeyi "
                                 "durdurabilir.",
                             fix="Sunucu hatasını giderin ya da dosyayı yeniden oluşturun."))
        elif resp.status >= 400:
            f.append(Finding(WARN, "robots.txt açılmıyor", f"HTTP {resp.status}"))
        else:
            rules, sitemaps = robots_rules(resp.text()[:500_000])
            blocked_root = robots_blocks(rules, "/")
            blocked_here = robots_blocks(rules, path)
            if blocked_root:
                f.append(Finding(ERR, "robots.txt tüm siteyi arama motorlarına kapatıyor", blocked_root,
                                 why="Arama motorları sitenizin hiçbir sayfasını gezemez; sayfalarınız aramada "
                                     "görünmez ya da açıklamasız görünür.",
                                 fix="robots.txt'deki \"Disallow: /\" satırını kaldırın ya da \"Allow: /\" yapın."))
            elif blocked_here:
                f.append(Finding(ERR, "Bu sayfa robots.txt ile engellenmiş", f"{path} — {blocked_here}",
                                 why="Arama motorları bu sayfayı gezemez.",
                                 fix="Sayfanın aranabilir olmasını istiyorsanız bu kuralı robots.txt'den kaldırın."))
            else:
                f.append(Finding(OK, "robots.txt var ve bu sayfayı engellemiyor", f"{root}/robots.txt"))
            if not sitemaps:
                f.append(Finding(INFO, "robots.txt'de site haritası belirtilmemiş",
                                 f"robots.txt'ye şu satırı eklemek, site haritasının bulunmasını kolaylaştırır:\n"
                                 f"Sitemap: {root}/sitemap.xml"))
    except Exception as exc:
        f.append(Finding(WARN, "robots.txt kontrol edilemedi", str(exc).splitlines()[0]))

    # --- site haritası
    sitemap_url = sitemaps[0] if sitemaps else f"{root}/sitemap.xml"
    sm_why = ("Site haritası, sitenizdeki tüm sayfaların listesidir. Arama motorlarının yeni ve derindeki "
              "sayfalarınızı hızla bulmasını sağlar.")
    try:
        resp = polite_get(ctx, sitemap_url)
        if resp.status >= 400:
            f.append(Finding(WARN, "Site haritası (sitemap.xml) bulunamadı", f"{sitemap_url} → HTTP {resp.status}",
                             why=sm_why,
                             fix="Bir site haritası oluşturun (çoğu site yazılımında hazır eklentisi vardır; "
                                 "WordPress'te Yoast ya da Rank Math ücretsizdir) ve robots.txt'de adresini belirtin."))
        else:
            body = resp.body()
            if len(body) > MAX_SITEMAP_BYTES:
                f.append(Finding(INFO, "Site haritası çok büyük olduğu için ayrıntılı incelenmedi",
                                 f"{kb(len(body))}"))
            else:
                try:
                    tree = ET.fromstring(body)
                except ET.ParseError as exc:
                    f.append(Finding(ERR, "Site haritası okunamıyor (hatalı XML)", f"{sitemap_url}: {exc}",
                                     why="Hatalı site haritasını arama motorları kullanamaz.",
                                     fix="Site haritasını yeniden oluşturun ya da XML hatasını düzeltin."))
                else:
                    tag = tree.tag.rsplit("}", 1)[-1]
                    locs = [e.text.strip() for e in tree.iter() if e.tag.rsplit("}", 1)[-1] == "loc" and e.text]
                    if tag == "sitemapindex":
                        f.append(Finding(OK, "Site haritası dizini var",
                                         f"{sitemap_url}\n{len(locs)} alt site haritası (alt haritalar ayrıca "
                                         f"incelenmedi)"))
                    elif not locs:
                        f.append(Finding(WARN, "Site haritası boş", sitemap_url, why=sm_why,
                                         fix="Site haritasına sayfalarınızın adreslerini ekleyin."))
                    else:
                        f.append(Finding(OK, "Site haritası var", f"{sitemap_url}\n{len(locs)} sayfa listelenmiş"))
                        foreign = [l for l in locs if urlparse(l).netloc != here.netloc]
                        if foreign:
                            f.append(Finding(WARN, "Site haritasında başka alan adına ait adresler var",
                                             bullet_list(foreign),
                                             why="Google, site haritasında yalnızca aynı alan adındaki adresleri "
                                                 "kabul eder (ör. www'li ve www'siz adresler farklı sayılır).",
                                             fix="Site haritasındaki adresleri sitenin asıl adresiyle yazın."))
                        norm = {l.rstrip("/") for l in locs}
                        if ctx.page.url.rstrip("/") not in norm and here.path not in ("", "/"):
                            f.append(Finding(INFO, "Bu sayfa site haritasında listelenmemiş", ctx.page.url))
    except Exception as exc:
        f.append(Finding(WARN, "Site haritası kontrol edilemedi", str(exc).splitlines()[0]))

    # --- http → https
    if here.scheme == "https" and here.hostname not in ("localhost", "127.0.0.1", "::1"):
        http_url = ctx.page.url.replace("https://", "http://", 1)
        try:
            resp = polite_get(ctx, http_url, max_redirects=0)
            loc = resp.headers.get("location", "")
            if resp.status in (301, 308) and loc.startswith("https://"):
                f.append(Finding(OK, "http adresi kalıcı olarak https'e yönlendiriliyor"))
            elif resp.status in (302, 303, 307) and loc.startswith("https://"):
                f.append(Finding(WARN, "http → https yönlendirmesi geçici (302)", f"HTTP {resp.status}",
                                 why="Geçici yönlendirmede arama motoru eski adresi de saklamaya devam edebilir.",
                                 fix="Yönlendirmeyi kalıcı (301) yapın."))
            elif resp.status < 300:
                f.append(Finding(WARN, "Sitenin http sürümü https'e yönlendirilmiyor", http_url,
                                 why="Aynı içerik iki adreste açılır (çift içerik) ve ziyaretçiler şifresiz sürüme "
                                     "düşebilir.",
                                 fix="Sunucu ayarlarında tüm http isteklerini 301 ile https'e yönlendirin."))
        except Exception:
            pass  # http portu kapalıysa sorun yok

    return CheckResult(summarize(f, "Arama motorları siteyi rahatça gezebilir.", "Taranabilirlik"), f)


# ============================================================================ 6. hız
def ms(v: float | None) -> str:
    return "ölçülemedi" if v is None else (f"{v / 1000:.1f} sn" if v >= 1000 else f"{v:.0f} ms")


@check("seo_speed", "SEO: hız ve sayfa ağırlığı", "SEO",
       "Google'ın sıralamada kullandığı hız ölçülerini (Core Web Vitals) tarayıcının kendi ölçümleriyle "
       "hesaplar: sunucu yanıt süresi, ilk içerik, en büyük içerik, düzen kayması; ayrıca sayfa ağırlığını, "
       "istek sayısını, sıkıştırmayı ve sayfanın açılmasını geciktiren betikleri kontrol eder.")
def seo_speed(ctx: CheckContext) -> CheckResult:
    p = ctx.page.evaluate(PERF_SCRIPT)
    d = page_data(ctx)
    f: list[Finding] = []

    def rate(value, good, poor, title, detail, why, fix, unit=ms):
        if value is None:
            f.append(Finding(INFO, f"{title}: ölçülemedi", "Bu tarayıcı bu ölçümü desteklemiyor."))
        elif value > poor:
            f.append(Finding(ERR, f"{title} kötü", f"{unit(value)} ({detail})", why=why, fix=fix))
        elif value > good:
            f.append(Finding(WARN, f"{title} iyileştirilmeli", f"{unit(value)} ({detail})", why=why, fix=fix))
        else:
            f.append(Finding(OK, f"{title} iyi", unit(value)))

    rate(p["ttfb"], 800, 1800, "Sunucu yanıt süresi (TTFB)", "iyi: 0,8 sn altı",
         why="Sunucu ne kadar geç yanıt verirse sayfa o kadar geç görünmeye başlar.",
         fix="Bir önbellek (cache) eklentisi kullanın, daha hızlı bir barındırma paketine ya da sunucunuza "
             "yakın bir konuma geçin.")
    rate(p["fcp"], 1800, 3000, "İlk içerik görünme süresi (FCP)", "iyi: 1,8 sn altı",
         why="Ziyaretçi bu süre boyunca boş ekrana bakar.",
         fix="Sayfanın açılmasını geciktiren betik ve stil dosyalarını azaltın.")
    rate(p["lcp"], 2500, 4000, "En büyük içerik görünme süresi (LCP)", "iyi: 2,5 sn altı",
         why="Google'ın üç temel hız ölçüsünden biridir; sayfanın ana içeriğinin ne zaman göründüğünü ölçer.",
         fix="Sayfanın üstündeki büyük görseli sıkıştırın ve öncelikli yükleyin (fetchpriority=\"high\"), "
             "sunucu yanıtını hızlandırın.")
    rate(p["cls"], 0.1, 0.25, "Düzen kayması (CLS)", "iyi: 0,1 altı",
         why="Google'ın üç temel hız ölçüsünden biridir. Sayfa yüklenirken içerik kayarsa ziyaretçi yanlış yere "
             "tıklar.",
         fix="Görsellere ve reklam alanlarına sabit boyut verin; içeriğin üstüne sonradan öğe eklemeyin.",
         unit=lambda v: f"{v:.3f}")

    # sayfa ağırlığı
    total = p["htmlSize"] + sum(r["size"] or r["body"] for r in p["resources"])
    n_req = len(p["resources"]) + 1
    if total > 5 * 1024 * 1024:
        f.append(Finding(ERR, "Sayfa çok ağır", f"{kb(total)}, {n_req} istek",
                         why="Mobil veriyle gezen ziyaretçiler için sayfa çok yavaş açılır ve kotalarını tüketir.",
                         fix="Görselleri sıkıştırın, kullanılmayan betik ve yazı tiplerini kaldırın."))
    elif total > 2 * 1024 * 1024:
        f.append(Finding(WARN, "Sayfa ağır", f"{kb(total)}, {n_req} istek (öneri: 2 MB altı)",
                         why="Yavaş bağlantılarda sayfa geç açılır.",
                         fix="Görselleri sıkıştırın ve gereksiz dosyaları kaldırın."))
    else:
        f.append(Finding(OK, "Sayfa ağırlığı makul", f"{kb(total)}, {n_req} istek"))
    if n_req > 100:
        f.append(Finding(WARN, "Çok fazla dosya isteği", f"{n_req} istek",
                         why="Her istek açılışa ek süre katar.",
                         fix="Dosyaları birleştirin, gereksiz eklenti ve takip kodlarını kaldırın."))
    heaviest = sorted(p["resources"], key=lambda r: -(r["size"] or r["body"]))[:5]
    if heaviest and (heaviest[0]["size"] or heaviest[0]["body"]) > 100 * 1024:
        f.append(Finding(INFO, "En ağır dosyalar",
                         "\n".join(f"{urlparse(r['name']).path.rsplit('/', 1)[-1] or r['name']}: "
                                   f"{kb(r['size'] or r['body'])}" for r in heaviest)))

    # sıkıştırma
    if ctx.response:
        enc = (ctx.response.all_headers().get("content-encoding") or "").lower()
        if enc in ("gzip", "br", "zstd", "deflate"):
            f.append(Finding(OK, "Sayfa sıkıştırılarak gönderiliyor", enc))
        elif p["htmlSize"] > 2048 or len(d["text"]) > 2048:
            f.append(Finding(WARN, "Sayfa sıkıştırılmadan gönderiliyor",
                             why="Sıkıştırma (gzip/brotli) HTML'in boyutunu genellikle %70 küçültür; ücretsizdir.",
                             fix="Sunucu ya da barındırma panelinizde gzip veya brotli sıkıştırmayı açın."))

    # açılışı geciktiren betikler
    if d["blockingScripts"]:
        f.append(Finding(WARN, "Sayfanın açılmasını geciktiren betikler", bullet_list(d["blockingScripts"]),
                         why="<head> içindeki bu betikler indirilip çalışana kadar tarayıcı sayfayı çizmeyi bekler.",
                         fix="Betiklere defer ekleyin: <script src=\"…\" defer></script>"))

    if d["domSize"] > 1500:
        f.append(Finding(WARN, "Sayfada çok fazla HTML öğesi var", f"{d['domSize']} öğe (öneri: 1500 altı)",
                         why="Büyük sayfalar telefonlarda yavaş çalışır.",
                         fix="Gereksiz iç içe kutuları ve gizli içerikleri azaltın."))

    f.append(Finding(INFO, "Ölçüm notu",
                     "Değerler tek bir ölçümdür ve bu bilgisayarın bağlantısına göre değişir. Google, gerçek "
                     "ziyaretçilerin ortalamasını kullanır."))
    return CheckResult(summarize(f, "Sayfa hızlı ve hafif.", "Hız"), f)
