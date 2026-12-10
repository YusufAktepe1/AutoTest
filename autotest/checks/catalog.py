"""Genel kontroller. Hepsi yalnızca Playwright ve tarayıcının kendi API'leriyle çalışır;
ücretli ya da dış bir hizmete bağımlı değildir.

Her bulgu sade Türkçeyle yazılır: ne bulundu, neden önemli, nasıl düzeltilir.
"""
from __future__ import annotations

import time
from pathlib import Path
from urllib.parse import urldefrag, urljoin, urlparse

from autotest.checks.base import (
    ERR, INFO, OK, WARN, CheckContext, CheckResult, Finding, Param, check, skipped,
)
from autotest.checks.mark import TAG_JS, mark_problems

SLOW_LOAD_SECONDS = 3.0
VERY_SLOW_LOAD_SECONDS = 10.0
MAX_LINKS = 40


def screenshot(ctx: CheckContext, page, name: str, full_page: bool = True) -> str:
    rel = Path("screenshots") / f"{ctx.slug}{name}.png"
    (Path(ctx.report_dir) / rel.parent).mkdir(parents=True, exist_ok=True)
    page.screenshot(path=str(Path(ctx.report_dir) / rel), full_page=full_page)
    return rel.as_posix()


def plural(n: int, word: str) -> str:
    return f"{n} {word}"


# ----------------------------------------------------------------------------- yükleme
@check("page_load", "Sayfa açılıyor mu", "Genel",
       "Sayfanın hatasız açıldığını, sunucunun verdiği yanıtı ve açılış süresini kontrol eder.",
       needs_page=False)
def page_load(ctx: CheckContext) -> CheckResult:
    if ctx.load_error:
        return CheckResult("Sayfa açılamadı.", [Finding(
            ERR, "Sayfa açılamadı", ctx.load_error,
            why="Ziyaretçiler ve arama motorları bu sayfaya hiç ulaşamıyor.",
            fix="Adresin doğru yazıldığından ve sitenin çalıştığından emin olun. Sorun sürüyorsa "
                "barındırma (hosting) firmanızla görüşün.",
        )])
    status = ctx.response.status if ctx.response else 0
    secs = ctx.load_seconds or 0
    shot = screenshot(ctx, ctx.page, "page_load")
    findings: list[Finding] = []
    if status >= 400:
        findings.append(Finding(
            ERR, f"Sunucu hata döndürdü (HTTP {status})", ctx.page.url,
            why="Sayfa açılmıyor ya da hata sayfası gösteriliyor; ziyaretçiler içeriği göremez.",
            fix="404 ise adres yanlış ya da sayfa silinmiş olabilir; doğru adrese yönlendirme ekleyin. "
                "500'lü kodlar sunucu tarafında bir hata olduğunu gösterir.",
        ))
    else:
        findings.append(Finding(OK, "Sayfa hatasız açıldı", f"HTTP {status}"))

    speed_detail = f"{secs:.1f} saniye"
    if secs > VERY_SLOW_LOAD_SECONDS:
        findings.append(Finding(
            ERR, "Sayfa çok yavaş açılıyor", speed_detail,
            why="Ziyaretçilerin çoğu birkaç saniye içinde açılmayan sayfayı terk eder. Google da yavaş sayfaları "
                "daha alt sıralarda gösterebilir.",
            fix="Büyük görselleri küçültün, gereksiz eklenti ve betikleri kaldırın, bir önbellek (cache) kullanın.",
        ))
    elif secs > SLOW_LOAD_SECONDS:
        findings.append(Finding(
            WARN, "Sayfa yavaş açılıyor", speed_detail,
            why="3 saniyeden uzun açılış, ziyaretçi kaybına yol açar.",
            fix="Görselleri sıkıştırın ve gereksiz betikleri azaltın. Ayrıntı için \"Hız ve sayfa ağırlığı\" "
                "kontrolüne bakın.",
        ))
    else:
        findings.append(Finding(OK, "Sayfa hızlı açıldı", speed_detail))

    if ctx.page.url.rstrip("/") != ctx.url.rstrip("/"):
        findings.append(Finding(INFO, "Sayfa başka bir adrese yönlendirildi", f"{ctx.url} → {ctx.page.url}"))

    if status >= 400:
        summary = f"Sunucu {status} hata kodu döndürdü."
    else:
        summary = f"Sayfa {secs:.1f} saniyede açıldı."
    return CheckResult(summary, findings, shot)


# ----------------------------------------------------------------------------- konsol
@check("console_errors", "Konsol hataları", "Genel",
       "Sayfada çalışan JavaScript kodlarının hata verip vermediğini kontrol eder.")
def console_errors(ctx: CheckContext) -> CheckResult:
    ctx.page.wait_for_timeout(500)  # yüklemeden hemen sonra çalışan betiklere kısa süre tanı
    # Yüklenemeyen kaynak mesajları "Kırık bağlantılar" kontrolünde raporlanır; burada tekrar sayılmaz.
    console = [e for e in ctx.console_errors if not e.startswith("Failed to load resource")]
    errors = ctx.page_errors + console
    if not errors:
        return CheckResult("Sayfada JavaScript hatası yok.",
                           [Finding(OK, "JavaScript hatası bulunmadı")])
    findings = [Finding(
        ERR, "JavaScript hatası", e,
        why="Hatalı kod, menü, form, sepet gibi düğmelerin çalışmamasına yol açabilir. Ziyaretçi "
            "bunu genellikle \"site bozuk\" diye algılar.",
        fix="Hatayı sitenizin geliştiricisine iletin. Tarayıcıda F12 → Console sekmesinde aynı mesajı "
            "görebilirsiniz.",
    ) for e in errors]
    return CheckResult(f"{len(errors)} JavaScript hatası bulundu.", findings)


# ----------------------------------------------------------------------------- bağlantılar
@check("broken_links", "Kırık bağlantılar", "Genel",
       f"Sayfadaki site içi bağlantıları (en fazla {MAX_LINKS}) tek tek açar ve yüklenemeyen görsel, "
       "betik ve stil dosyalarını bulur. Siteyi yormamak için istekler arasında beklenir.")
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

    # Çok sayfalı taramada aynı bağlantı bir kez açılır ve tüm site için toplam bir sınır vardır.
    already: set[str] = ctx.site.setdefault("checked_links", set())
    budget = ctx.site.get("link_budget", MAX_LINKS)
    fresh = [l for l in links if l not in already]
    checked = fresh[:max(0, min(MAX_LINKS, budget))]
    ctx.site["link_budget"] = budget - len(checked)
    already.update(checked)
    findings: list[Finding] = []
    for link in checked:
        problem = None
        try:
            resp = ctx.page.request.head(link, timeout=10_000, max_redirects=5)
            if resp.status in (405, 501):  # HEAD desteklenmiyorsa GET ile dene
                resp = ctx.page.request.get(link, timeout=10_000, max_redirects=5)
            if resp.status >= 400:
                problem = f"HTTP {resp.status}"
        except Exception as exc:  # zaman aşımı, bağlantı hatası
            problem = str(exc).splitlines()[0]
        if problem:
            findings.append(Finding(
                ERR, "Kırık bağlantı", f"{link} → {problem}",
                why="Ziyaretçi tıkladığında hata sayfasıyla karşılaşır. Arama motorları da kırık bağlantıları "
                    "sitenin bakımsız olduğu yönünde bir işaret sayar.",
                fix="Bağlantıyı doğru adrese güncelleyin ya da kaldırın. Sayfa taşındıysa eski adresten yenisine "
                    "kalıcı (301) yönlendirme ekleyin.",
            ))
        time.sleep(ctx.request_delay)

    for res in ctx.failed_resources:
        findings.append(Finding(
            ERR, "Yüklenemeyen dosya (görsel, stil ya da betik)", res,
            why="Sayfada eksik görsel, bozuk görünüm ya da çalışmayan özellik olarak ortaya çıkar.",
            fix="Dosyanın sunucuda olduğundan ve adresinin doğru yazıldığından emin olun.",
        ))

    note = f" (ilk {len(checked)} tanesi)" if len(fresh) > len(checked) else ""
    if len(fresh) < len(links):
        note += f"; {len(links) - len(fresh)} bağlantı başka sayfada zaten kontrol edildi"
    n_broken = sum(f.title == "Kırık bağlantı" for f in findings)
    if not findings:
        if not checked and links:
            return CheckResult("Bu sayfadaki bağlantılar başka sayfalarda zaten kontrol edildi.",
                               [Finding(INFO, "Yeni bağlantı yok", f"{len(links)} bağlantı daha önce kontrol edildi")])
        if not checked:
            return CheckResult("Sayfada kontrol edilecek site içi bağlantı yok.",
                               [Finding(INFO, "Site içi bağlantı bulunamadı")])
        return CheckResult(f"{len(checked)} bağlantı{note} kontrol edildi, hepsi çalışıyor.",
                           [Finding(OK, "Tüm bağlantılar çalışıyor", f"{len(checked)} bağlantı{note}")])
    parts = []
    if n_broken:
        parts.append(f"{n_broken} kırık bağlantı")
    if ctx.failed_resources:
        parts.append(f"{len(ctx.failed_resources)} yüklenemeyen dosya")
    findings.append(Finding(INFO, "Kontrol edilen bağlantı sayısı", f"{len(checked)}{note}"))
    return CheckResult(f"{' ve '.join(parts)} bulundu.", findings)


# ----------------------------------------------------------------------------- erişilebilirlik
A11Y_SCRIPT = """
() => {""" + TAG_JS + """
  const out = {lang: document.documentElement.getAttribute('lang') || '', imgNoAlt: [], unlabeled: [],
               unnamed: [], skips: [], images: document.images.length};
  // innerText, kapalı <details> (ör. SSS) içindeki yazıyı boş verir; ekran okuyucu yine de okur → textContent
  const name = el => (el.getAttribute('aria-label') || el.getAttribute('title') || el.innerText.trim() ||
                      el.textContent || '').trim();
  const desc = el => {
    let s = el.tagName.toLowerCase();
    if (el.id) s += '#' + el.id;
    else if (el.getAttribute('name')) s += `[name="${el.getAttribute('name')}"]`;
    else if (el.getAttribute('href')) s += `[href="${el.getAttribute('href')}"]`;
    return s;
  };
  document.querySelectorAll('img').forEach(img => {
    if (!img.hasAttribute('alt')) out.imgNoAlt.push([img.currentSrc || img.src, tag(img)]);
  });
  document.querySelectorAll('input:not([type=hidden]):not([type=submit]):not([type=button]):not([type=reset]):not([type=image]), select, textarea')
    .forEach(el => {
      const labelled = (el.labels && el.labels.length) || el.getAttribute('aria-label') ||
                       el.getAttribute('aria-labelledby') || el.getAttribute('title');
      if (!labelled) out.unlabeled.push([desc(el), tag(el)]);
    });
  document.querySelectorAll('button, a[href], [role=button]').forEach(el => {
    const hasImgAlt = [...el.querySelectorAll('img[alt]')].some(i => i.alt.trim());
    if (!name(el) && !hasImgAlt) out.unnamed.push([(el.tagName === 'A' ? 'Bağlantı: ' : 'Düğme: ') + desc(el), tag(el)]);
  });
  let prev = 0;
  document.querySelectorAll('h1,h2,h3,h4,h5,h6').forEach(h => {
    const lvl = +h.tagName[1];
    if (prev && lvl > prev + 1) out.skips.push([`h${prev} → h${lvl} ("${(h.innerText.trim() || h.textContent.trim()).slice(0, 40)}")`, tag(h)]);
    prev = lvl;
  });
  return out;
}
"""

SCREEN_READER_WHY = ("Görme engelli ziyaretçiler sayfayı ekran okuyucu programlarla dinler; bu program "
                     "adı olmayan öğeleri okuyamaz. Erişilebilirlik birçok ülkede yasal bir gerekliliktir ve "
                     "arama motorları da bu bilgilerden yararlanır.")


@check("accessibility", "Temel erişilebilirlik", "Erişilebilirlik",
       "Engelli ziyaretçilerin siteyi kullanabilmesi için gereken temel noktaları kontrol eder: sayfa dili, "
       "görsel açıklamaları, form etiketleri, düğme adları ve başlık sırası.")
def accessibility(ctx: CheckContext) -> CheckResult:
    d = ctx.page.evaluate(A11Y_SCRIPT)
    f: list[Finding] = []
    if d["lang"]:
        f.append(Finding(OK, "Sayfa dili belirtilmiş", f"lang=\"{d['lang']}\""))
    else:
        f.append(Finding(ERR, "Sayfa dili belirtilmemiş", "<html> etiketinde lang yok",
                         why="Ekran okuyucular metni hangi dilde okuyacağını bilemez; Türkçe metin İngilizce "
                             "telaffuzla okunabilir.",
                         fix="Sayfanın en başındaki <html> etiketine dil ekleyin: <html lang=\"tr\">"))
    for src, sel in d["imgNoAlt"]:
        f.append(Finding(ERR, "Açıklaması (alt metni) olmayan görsel", src, why=SCREEN_READER_WHY, targets=[sel],
                         fix="Görsele ne gösterdiğini anlatan bir alt metni ekleyin: <img src=\"…\" alt=\"Kırmızı "
                             "spor ayakkabı\">. Süs amaçlı görsellerde boş bırakın: alt=\"\"."))
    if d["images"] and not d["imgNoAlt"]:
        f.append(Finding(OK, "Tüm görsellerin açıklaması var", plural(d["images"], "görsel")))
    for el, sel in d["unlabeled"]:
        f.append(Finding(ERR, "Etiketi olmayan form alanı", el, why=SCREEN_READER_WHY, targets=[sel],
                         fix="Alanın üstüne ne girileceğini söyleyen bir etiket ekleyin: "
                             "<label for=\"eposta\">E-posta</label> <input id=\"eposta\">"))
    for el, sel in d["unnamed"]:
        f.append(Finding(ERR, "Adı olmayan düğme ya da bağlantı", el, why=SCREEN_READER_WHY, targets=[sel],
                         fix="Düğmenin içine metin yazın; yalnızca simge varsa aria-label ekleyin: "
                             "<button aria-label=\"Menüyü aç\">☰</button>"))
    for s, sel in d["skips"]:
        f.append(Finding(WARN, "Başlık seviyesi atlanmış", s, targets=[sel],
                         why="Ekran okuyucu kullananlar sayfada başlıklar arasında gezinir; atlanan seviye, "
                             "eksik bir bölüm varmış gibi algılanır.",
                         fix="Başlıkları sırayla kullanın: H1'in altında H2, onun altında H3."))
    problems = [x for x in f if x.level in (ERR, WARN)]
    summary = "Temel erişilebilirlik sorunu yok." if not problems else f"{len(problems)} erişilebilirlik sorunu bulundu."
    return CheckResult(summary, f)


# ----------------------------------------------------------------------------- mobil
OVERFLOW_SCRIPT = """
() => {""" + TAG_JS + """
  const w = document.documentElement.clientWidth;
  const offenders = [];
  if (document.documentElement.scrollWidth > w + 1) {
    document.querySelectorAll('body *').forEach(el => {
      const r = el.getBoundingClientRect();
      if (r.right > w + 1 && r.width > 0 && offenders.length < 10) {
        let s = el.tagName.toLowerCase();
        if (el.id) s += '#' + el.id;
        else if (typeof el.className === 'string' && el.className.trim()) s += '.' + el.className.trim().split(/\\s+/)[0];
        offenders.push([`${s} (${Math.round(r.right)}px genişliğe uzanıyor)`, tag(el)]);
      }
    });
  }
  // Metin içindeki bağlantılar (paragraf, liste) küçük olabilir; WCAG 2.2 bunları hariç tutar.
  const small = [...document.querySelectorAll('a, button')].filter(el => {
    if (el.tagName === 'A' && el.closest('p, li, td, dd, blockquote')) return false;
    const r = el.getBoundingClientRect();
    return r.width > 0 && r.height > 0 && (r.width < 24 || r.height < 24);
  }).map(tag);
  const fontSize = parseFloat(getComputedStyle(document.body).fontSize);
  return {width: w, scrollWidth: document.documentElement.scrollWidth, offenders, small, fontSize,
          viewport: !!document.querySelector('meta[name="viewport"]')};
}
"""


@check("mobile", "Mobil görünüm", "Görünüm",
       "Sayfayı telefon ekranı boyutunda (390×844) açar; yana taşma, yazı boyutu ve dokunulacak "
       "öğelerin büyüklüğünü kontrol eder ve ekran görüntüsü alır.")
def mobile(ctx: CheckContext) -> CheckResult:
    context = ctx.browser.new_context(
        viewport={"width": 390, "height": 844}, is_mobile=ctx.browser.browser_type.name != "firefox",
        has_touch=True, locale="tr-TR",
    )
    try:
        page = context.new_page()
        page.goto(ctx.url, wait_until="load", timeout=30_000)
        d = page.evaluate(OVERFLOW_SCRIPT)
        shot = screenshot(ctx, page, "mobile")
        result = CheckResult("", _mobile_findings(d), shot)
        mark_problems(ctx, page, result, "mobile")  # telefon görünümünde işaretle (sayfa kapanmadan)
    finally:
        context.close()
    problems = [x for x in result.findings if x.level in (ERR, WARN)]
    if not problems:
        result.summary = "Sayfa telefonda düzgün görünüyor."
    elif any(x.title == "Sayfa telefonda yana taşıyor" for x in result.findings):
        result.summary = "Sayfa telefonda yana taşıyor."
    else:
        result.summary = f"Mobilde {len(problems)} sorun bulundu."
    return result


def _mobile_findings(d: dict) -> list[Finding]:
    f: list[Finding] = []
    if not d["viewport"]:
        f.append(Finding(ERR, "Mobil uyum etiketi (viewport) yok",
                         f"Telefon sayfayı {d['width']}px genişliğinde masaüstü gibi çizip küçültüyor",
                         why="Telefonda yazılar çok küçük görünür, ziyaretçi yakınlaştırmak zorunda kalır. "
                             "Google siteleri mobil sürümüne göre değerlendirir.",
                         fix="<head> içine şunu ekleyin: <meta name=\"viewport\" content=\"width=device-width, "
                             "initial-scale=1\">"))
    if d["scrollWidth"] > d["width"] + 1:
        f.append(Finding(ERR, "Sayfa telefonda yana taşıyor",
                         f"Ekran {d['width']}px, sayfa {d['scrollWidth']}px genişliğinde",
                         why="Ziyaretçi içeriği görmek için sağa sola kaydırmak zorunda kalır; bu, mobilde en çok "
                             "şikâyet edilen sorunlardandır.",
                         fix="Taşan öğelere sabit genişlik (ör. width:1200px) yerine max-width:100% verin.",
                         targets=[sel for _, sel in d["offenders"]]))
        for o, _ in d["offenders"]:
            f.append(Finding(INFO, "Taşan öğe", o))
    else:
        f.append(Finding(OK, "Sayfa telefon ekranına sığıyor", f"{d['width']}px genişlikte"))
    if d["fontSize"] and d["fontSize"] < 14:
        f.append(Finding(WARN, "Yazılar telefonda küçük", f"Temel yazı boyutu {d['fontSize']:.0f}px",
                         why="Küçük yazı telefonda zor okunur.",
                         fix="Gövde yazı boyutunu en az 16px yapın."))
    if d["small"]:
        f.append(Finding(WARN, "Parmakla basılması zor küçük düğme/bağlantılar", f"{len(d['small'])} öğe 24px'ten küçük",
                         targets=d["small"],
                         why="Küçük dokunma alanları yanlış öğeye basılmasına yol açar.",
                         fix="Düğme ve bağlantıların dokunma alanını en az 24×24px (tercihen 44×44px) yapın."))
    return f


# ----------------------------------------------------------------------------- güvenlik
SECURITY_HEADERS = {
    "strict-transport-security": (
        "HSTS başlığı yok",
        "Tarayıcıya siteye her zaman şifreli (HTTPS) bağlanmasını söyler; araya girme saldırılarını zorlaştırır.",
        "Sunucu ayarlarına ekleyin: Strict-Transport-Security: max-age=31536000"),
    "content-security-policy": (
        "İçerik güvenlik politikası (CSP) yok",
        "Sitenize zararlı kod enjekte edilmesine (XSS) karşı önemli bir korumadır.",
        "Sunucu ayarlarına bir Content-Security-Policy başlığı ekleyin; geliştiricinizden yardım alın."),
    "x-content-type-options": (
        "X-Content-Type-Options başlığı yok",
        "Tarayıcının dosya türünü tahmin etmesini engeller; bazı saldırı türlerini kapatır.",
        "Sunucu ayarlarına ekleyin: X-Content-Type-Options: nosniff"),
    "referrer-policy": (
        "Referrer-Policy başlığı yok",
        "Ziyaretçiler başka sitelere geçerken hangi adres bilgisinin paylaşılacağını belirler.",
        "Sunucu ayarlarına ekleyin: Referrer-Policy: strict-origin-when-cross-origin"),
}


@check("security", "HTTPS ve güvenlik başlıkları", "Güvenlik",
       "Sitenin şifreli bağlantı (HTTPS) kullanıp kullanmadığını ve tarayıcıya verilen temel güvenlik "
       "ayarlarını kontrol eder. Saldırı ya da açık taraması yapmaz.")
def security(ctx: CheckContext) -> CheckResult:
    url = urlparse(ctx.page.url)
    headers = {k.lower(): v for k, v in (ctx.response.all_headers() if ctx.response else {}).items()}
    local = url.hostname in ("localhost", "127.0.0.1", "::1")
    f: list[Finding] = []
    if url.scheme == "https":
        f.append(Finding(OK, "Site şifreli bağlantı (HTTPS) kullanıyor"))
    else:
        f.append(Finding(WARN if local else ERR, "Site şifreli bağlantı (HTTPS) kullanmıyor", ctx.page.url,
                         why="Formlara girilen bilgiler (e-posta, parola) şifrelenmeden gönderilir. Tarayıcılar "
                             "bu siteleri \"Güvenli değil\" diye işaretler; Google da HTTPS'i tercih eder.",
                         fix="Barındırma firmanızdan ücretsiz bir SSL sertifikası (ör. Let's Encrypt) etkinleştirin "
                             "ve tüm http adreslerini https'e yönlendirin."))
    for h, (title, why, fix) in SECURITY_HEADERS.items():
        if h == "strict-transport-security" and url.scheme != "https":
            continue
        if h in headers:
            f.append(Finding(OK, title.replace(" yok", " mevcut")))
        else:
            f.append(Finding(WARN, title, why=why, fix=fix))
    problems = [x for x in f if x.level in (ERR, WARN)]
    summary = "HTTPS ve güvenlik başlıkları yerinde." if not problems else f"{len(problems)} güvenlik bulgusu."
    return CheckResult(summary, f)


# ----------------------------------------------------------------------------- metin
@check("text_present", "Metin sayfada var mı", "İçerik",
       "Belirttiğiniz metnin sayfada görünüp görünmediğini kontrol eder (büyük/küçük harf duyarsız).",
       params=[Param("text", "Aranacak metin", "ör. İletişim", required=True)])
def text_present(ctx: CheckContext) -> CheckResult:
    text = (ctx.params.get("text") or "").strip()
    if not text:
        return skipped("Aranacak metin girilmediği için atlandı.")
    body = ctx.page.inner_text("body")
    if text.casefold() in body.casefold():
        return CheckResult(f"\"{text}\" sayfada bulundu.", [Finding(OK, "Metin bulundu", text)])
    return CheckResult(f"\"{text}\" sayfada bulunamadı.", [Finding(
        ERR, "Metin bulunamadı", text,
        why="Beklediğiniz içerik sayfada görünmüyor.",
        fix="Metnin doğru yazıldığını ve sayfanın doğru adres olduğunu kontrol edin. İçerik bir düğmeye "
            "tıklayınca açılıyorsa bu kontrol onu göremez.",
    )])
