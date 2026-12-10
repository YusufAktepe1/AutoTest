"""axe-core ile derin erişilebilirlik kontrolü (WCAG 2.2 A/AA).

axe-core (MPL-2.0) `autotest/vendor/axe/` klasöründe projeyle birlikte gelir; internet bağlantısı
ya da ücretli bir hizmet gerekmez. axe'ın Türkçe çevirisi olmadığı için en sık görülen kuralların
açıklamaları burada Türkçe yazılmıştır; diğerlerinde axe'ın kendi (İngilizce) açıklaması gösterilir.
"""
from __future__ import annotations

from pathlib import Path

from autotest.checks.base import ERR, INFO, OK, WARN, CheckContext, CheckResult, Finding, check

AXE_JS = Path(__file__).resolve().parent.parent / "vendor" / "axe" / "axe.min.js"
TAGS = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"]
MAX_NODES = 10

# kural kimliği → (başlık, neden önemli, nasıl düzeltilir)
TR: dict[str, tuple[str, str, str]] = {
    "color-contrast": (
        "Yazı ile arka plan rengi arasındaki kontrast yetersiz",
        "Düşük kontrastlı yazılar az gören kişiler, yaşlılar ve güneş altında telefon kullananlar için okunmaz.",
        "Yazı rengini koyulaştırın ya da arka planı açın. Normal yazıda en az 4.5:1, büyük yazıda 3:1 oran "
        "gerekir; ücretsiz \"WebAIM Contrast Checker\" ile renkleri deneyebilirsiniz."),
    "image-alt": (
        "Görselin açıklaması (alt metni) yok",
        "Ekran okuyucu kullanan görme engelli ziyaretçiler görselin ne olduğunu bilemez.",
        "Görsele ne gösterdiğini anlatan bir alt metni ekleyin: alt=\"…\". Süs görsellerinde alt=\"\" kullanın."),
    "label": (
        "Form alanının etiketi yok",
        "Ekran okuyucu alanın ne için olduğunu söyleyemez; ziyaretçi neyi gireceğini bilemez.",
        "Alana bir <label for=\"…\"> bağlayın ya da aria-label ekleyin."),
    "link-name": (
        "Bağlantının okunabilir bir adı yok",
        "Ekran okuyucu bağlantıyı yalnızca \"bağlantı\" diye okur; nereye gittiği anlaşılmaz.",
        "Bağlantıya metin ekleyin; yalnızca simge varsa aria-label ya da simgeye alt metni verin."),
    "button-name": (
        "Düğmenin okunabilir bir adı yok",
        "Ekran okuyucu düğmenin ne işe yaradığını söyleyemez.",
        "Düğmenin içine metin yazın ya da aria-label ekleyin: <button aria-label=\"Ara\">🔍</button>"),
    "html-has-lang": (
        "Sayfa dili belirtilmemiş",
        "Ekran okuyucu metni yanlış dilin telaffuzuyla okur.",
        "<html lang=\"tr\"> şeklinde dil ekleyin."),
    "html-lang-valid": (
        "Sayfa dili geçersiz bir kodla yazılmış",
        "Geçersiz dil kodu, dil hiç yazılmamış gibi davranır.",
        "Geçerli bir dil kodu kullanın: tr, en, de…"),
    "document-title": (
        "Sayfanın başlığı (title) yok",
        "Ekran okuyucu kullananlar sekmeler arasında sayfayı başlığından tanır.",
        "<head> içine anlamlı bir <title> ekleyin."),
    "heading-order": (
        "Başlık seviyeleri sırayla gitmiyor",
        "Başlıklar arasında gezinen kullanıcılar atlanan seviyeyi eksik bölüm sanar.",
        "Başlıkları sırayla kullanın: H1 → H2 → H3."),
    "list": (
        "Liste yapısı hatalı",
        "Ekran okuyucu listedeki öğe sayısını ve sırasını doğru bildiremez.",
        "<ul>/<ol> içinde yalnızca <li> öğeleri kullanın."),
    "listitem": (
        "Liste öğesi bir listenin içinde değil",
        "Ekran okuyucu bu öğeyi liste olarak tanıyamaz.",
        "<li> öğelerini <ul> ya da <ol> içine alın."),
    "duplicate-id-aria": (
        "Aynı kimlik (id) birden fazla öğede kullanılmış",
        "Etiketler ve açıklamalar yanlış öğeye bağlanır.",
        "Her id değerinin sayfada yalnızca bir kez geçtiğinden emin olun."),
    "frame-title": (
        "Gömülü çerçevenin (iframe) başlığı yok",
        "Ekran okuyucu çerçevenin içinde ne olduğunu söyleyemez (ör. harita, video).",
        "iframe'e title ekleyin: <iframe title=\"Konum haritası\" …>"),
    "meta-viewport": (
        "Sayfa yakınlaştırmayı engelliyor",
        "Az gören kullanıcılar telefonda yazıları büyütemez.",
        "viewport etiketinden user-scalable=no ve maximum-scale=1 ifadelerini kaldırın."),
    "aria-allowed-attr": (
        "Öğede izin verilmeyen ARIA özelliği var",
        "Yardımcı teknolojiler öğeyi yanlış tanıtır.",
        "Öğenin rolüne uygun olmayan aria-* özelliklerini kaldırın."),
    "aria-required-attr": (
        "ARIA rolü için gerekli özellik eksik",
        "Öğenin durumu (ör. açık/kapalı, seçili) ekran okuyucuya iletilmez.",
        "Rolün gerektirdiği aria-* özelliklerini ekleyin."),
    "aria-valid-attr-value": (
        "ARIA özelliğinin değeri geçersiz",
        "Yardımcı teknolojiler öğeyi yanlış tanıtır.",
        "aria-* özelliklerine geçerli değerler verin (ör. aria-expanded=\"true\")."),
    "aria-hidden-focus": (
        "Gizlenmiş bir alanda tıklanabilir öğe var",
        "Klavye kullanıcısı görünmeyen bir öğeye odaklanır ve nerede olduğunu kaybeder.",
        "aria-hidden=\"true\" olan alanlardaki bağlantı ve düğmeleri kaldırın ya da tabindex=\"-1\" verin."),
    "select-name": (
        "Açılır listenin etiketi yok",
        "Ekran okuyucu listenin ne için olduğunu söyleyemez.",
        "<select> öğesine bir <label> bağlayın."),
    "input-button-name": (
        "Giriş düğmesinin adı yok",
        "Ekran okuyucu düğmenin ne işe yaradığını söyleyemez.",
        "<input type=\"submit\"> gibi düğmelere value ya da aria-label verin."),
    "link-in-text-block": (
        "Metin içindeki bağlantı yalnızca renkle ayırt ediliyor",
        "Renk körü kullanıcılar bağlantıyı fark edemez.",
        "Metin içi bağlantıların altını çizin ya da renk dışında bir fark ekleyin."),
    "scrollable-region-focusable": (
        "Kaydırılabilir alana klavyeyle ulaşılamıyor",
        "Fare kullanamayanlar bu alandaki içeriği göremez.",
        "Kaydırılabilir alana tabindex=\"0\" verin ya da içine odaklanabilir bir öğe koyun."),
    "nested-interactive": (
        "Tıklanabilir öğe başka bir tıklanabilir öğenin içinde",
        "Ekran okuyucu ve klavye içteki öğeye ulaşamaz.",
        "Bağlantı/düğme içine başka bağlantı ya da düğme koymayın."),
    "target-size": (
        "Dokunma alanı çok küçük",
        "Parmakla ya da titreyen elle doğru öğeye basmak zorlaşır.",
        "Düğme ve bağlantıları en az 24×24 piksel yapın ya da aralarında boşluk bırakın."),
    "video-caption": (
        "Videonun altyazısı yok",
        "İşitme engelli ziyaretçiler videodaki konuşmaları anlayamaz.",
        "Videoya <track kind=\"captions\"> ile altyazı ekleyin."),
    "autocomplete-valid": (
        "Form alanının otomatik doldurma (autocomplete) değeri geçersiz",
        "Tarayıcı ve yardımcı teknolojiler alanı doğru dolduramaz.",
        "Geçerli değerler kullanın: email, name, tel, street-address…"),
}

IMPACT_TR = {"critical": "kritik", "serious": "ciddi", "moderate": "orta", "minor": "küçük"}


_SOURCE: str | None = None


def _axe_run(page) -> dict:
    global _SOURCE
    if _SOURCE is None:
        _SOURCE = AXE_JS.read_text(encoding="utf-8")
    # <script> etiketi eklemek sitenin içerik güvenlik politikasına (CSP) takılabilir; evaluate takılmaz.
    if not page.evaluate("() => typeof window.axe === 'object'"):
        page.evaluate(_SOURCE + "\n;undefined")
    return page.evaluate(
        """async (tags) => {
            const r = await axe.run(document, {runOnly: {type: 'tag', values: tags}, resultTypes: ['violations']});
            const slim = n => ({target: n.target.join(' '), summary: n.failureSummary || ''});
            return {
              violations: r.violations.map(v => ({id: v.id, impact: v.impact, help: v.help,
                description: v.description, helpUrl: v.helpUrl, nodes: v.nodes.map(slim)})),
              incomplete: r.incomplete.map(v => ({id: v.id, help: v.help, count: v.nodes.length})),
              passes: r.passes.length,
            };
        }""",
        TAGS,
    )


@check("accessibility_axe", "Derin erişilebilirlik (WCAG 2.2, axe-core)", "Erişilebilirlik",
       "Açık kaynak axe-core motoruyla sayfayı WCAG 2.2 A/AA kurallarına göre inceler: renk kontrastı, "
       "ARIA kullanımı, klavye erişimi, form ve bağlantı adları, yakınlaştırma ve 90'dan fazla kural daha. "
       "Sayfaya yalnızca bir betik ekler; siteye istek atmaz.")
def accessibility_axe(ctx: CheckContext) -> CheckResult:
    data = _axe_run(ctx.page)
    f: list[Finding] = []
    for v in data["violations"]:
        title, why, fix = TR.get(v["id"], (v["help"], v["description"], "Kuralın ayrıntılı açıklamasına ve örneklerine "
                                                                        "aşağıdaki bağlantıdan bakın."))
        impact = v.get("impact") or "moderate"
        targets = [n["target"] for n in v["nodes"]]
        detail = "\n".join(targets[:MAX_NODES]) + (f"\n… ve {len(targets) - MAX_NODES} öğe daha"
                                                    if len(targets) > MAX_NODES else "")
        f.append(Finding(
            ERR if impact in ("critical", "serious") else WARN,
            f"{title} ({len(targets)} öğe)",
            detail,
            why=f"{why} Etki düzeyi: {IMPACT_TR.get(impact, impact)}.",
            fix=f"{fix}\nAyrıntılı rehber (İngilizce): {v['helpUrl']}",
            targets=targets,
        ))
    if data["incomplete"]:
        f.append(Finding(INFO, "Elle bakılması gereken noktalar",
                         "\n".join(f"{i['help']} ({i['count']} öğe)" for i in data["incomplete"][:MAX_NODES])
                         + "\naxe bu noktalarda kesin karar veremedi (ör. arka plan görseli üzerindeki yazının "
                           "kontrastı). Sayfaya bakarak kontrol edin."))
    f.append(Finding(OK, f"{data['passes']} erişilebilirlik kuralı geçti"))
    n_err = sum(x.level == ERR for x in f)
    n_warn = sum(x.level == WARN for x in f)
    if not n_err and not n_warn:
        summary = "WCAG 2.2 A/AA kurallarında ihlal bulunmadı."
    else:
        summary = f"{n_err + n_warn} kural ihlal ediliyor ({n_err} ciddi, {n_warn} orta/küçük)."
    return CheckResult(summary, f)
