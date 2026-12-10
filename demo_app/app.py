"""Test edilen örnek web uygulaması (system under test).

Giriş, panel ve iletişim formu sayfaları içerir. Testlerin dış bir siteye
bağımlı olmaması için uygulama, test sırasında yerelde ayağa kaldırılır.
"""
from __future__ import annotations

import base64
import html
import json
import re
import secrets

from fastapi import FastAPI, Form, Request
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import HTMLResponse, PlainTextResponse, RedirectResponse, Response

from demo_app.seed import DEMO_USERS

app = FastAPI(title="AutoTest Demo App")
app.add_middleware(GZipMiddleware, minimum_size=500)

# Basit, bellek içi oturum deposu: token -> e-posta
SESSIONS: dict[str, str] = {}
SESSION_COOKIE = "session"
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

STYLE = """
body{font-family:system-ui,sans-serif;max-width:480px;margin:40px auto;padding:0 16px;color:#1f2937}
label{display:block;margin-top:12px;font-weight:600}
input,textarea{width:100%;padding:8px;margin-top:4px;box-sizing:border-box}
button{margin-top:16px;padding:8px 16px}
.error{color:#b91c1c;margin-top:12px}
.field-error{color:#b91c1c;font-size:.9em}
.success{color:#15803d}
nav a{display:inline-block;padding:8px 12px 8px 0}
footer{margin-top:32px;color:#6b7280;font-size:.9em}
"""


SITE_NAME = "AutoTest Örnek Test Sitesi"
DESCRIPTION = "AutoTest için örnek uygulama: giriş, panel ve iletişim formu içeren küçük bir test sitesi."

# SEO kontrollerinin "iyi sayfa" örneği olabilmesi için her sayfada yeterli açıklayıcı metin bulunur.
FOOTER = (
    "<footer><p>Bu site, AutoTest test platformunun kendi testlerinde kullandığı örnek bir uygulamadır. "
    "Gerçek bir hizmet sunmaz ve girilen bilgiler hiçbir yere kaydedilmez. Giriş sayfası, kullanıcı paneli "
    "ve iletişim formu; otomatik tarayıcı testlerinin doğru çalıştığını göstermek için hazırlanmıştır. "
    "Testler formu doldurur, hata mesajlarını kontrol eder, sayfalar arasında gezinir ve her adımda ekran "
    "görüntüsü alır. Site kontrolü özelliği ise bu sayfaları erişilebilirlik, arama motoru uyumu, mobil "
    "görünüm, hız ve güvenlik başlıkları açısından inceler. Bilerek hatalı yazılmış örnek sayfa, aynı "
    "kontrollerin sorunları nasıl raporladığını gösterir. Uygulama yalnızca kendi bilgisayarınızda çalışır, "
    "internete açılmaz ve herhangi bir ücretli hizmete ihtiyaç duymaz.</p></footer>"
)

# Paylaşım önizlemesi için küçük bir PNG (1×1, mavi). Gerçek sitelerde 1200×630 önerilir.
SHARE_PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkaPhfDwAFAQJ/0Hc1wAAAAABJRU5ErkJggg=="
)
FAVICON_SVG = (
    "<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 32 32'>"
    "<rect width='32' height='32' rx='6' fill='#1d4ed8'/>"
    "<text x='16' y='22' font-size='16' text-anchor='middle' fill='#fff' font-family='sans-serif'>AT</text></svg>"
)


# Her sayfanın kendi açıklaması var; site taraması aynı açıklamayı kullanan sayfaları uyarı olarak bildirir.
DESCRIPTIONS = {
    "Giriş": "AutoTest örnek sitesine giriş yapın: e-posta ve parola ile oturum açarak test edilen panel sayfasına ulaşın.",
    "Hakkında": "AutoTest örnek sitesi hakkında: çok sayfalı site taramasının ve otomatik testlerin nasıl çalıştığını öğrenin.",
    "İletişim": "AutoTest örnek sitesinin iletişim formu: ad, e-posta ve mesaj alanlarıyla form doğrulamasını deneyin.",
}


def page(title: str, body: str, request: Request | None = None) -> HTMLResponse:
    full_title = f"{title} · {SITE_NAME}"
    description = DESCRIPTIONS.get(title, DESCRIPTION)
    head_extra = ""
    if request is not None:
        url = str(request.url.replace(query=None, fragment=None))
        base = str(request.base_url).rstrip("/")
        jsonld = json.dumps({"@context": "https://schema.org", "@type": "WebSite", "name": SITE_NAME,
                             "url": base + "/"}, ensure_ascii=False)
        head_extra = (
            f"<link rel='canonical' href='{html.escape(url)}'>"
            f"<link rel='icon' href='/favicon.svg' type='image/svg+xml'>"
            f"<meta property='og:title' content='{html.escape(full_title)}'>"
            f"<meta property='og:description' content='{description}'>"
            f"<meta property='og:image' content='{base}/paylasim.png'>"
            f"<meta property='og:url' content='{html.escape(url)}'>"
            f"<meta property='og:type' content='website'>"
            f"<meta name='twitter:card' content='summary_large_image'>"
            f"<script type='application/ld+json'>{jsonld}</script>"
        )
    return HTMLResponse(
        f"<!DOCTYPE html><html lang='tr'><head><meta charset='utf-8'>"
        f"<meta name='viewport' content='width=device-width, initial-scale=1'>"
        f"<meta name='description' content='{description}'>"
        f"<title>{html.escape(full_title)}</title>{head_extra}<style>{STYLE}</style></head>"
        f"<body>{body}{FOOTER}</body></html>"
    )


@app.get("/robots.txt", response_class=PlainTextResponse)
def robots(request: Request):
    base = str(request.base_url).rstrip("/")
    # Hatalı örnek sayfa arama motorlarına kapalı: SEO taranabilirlik kontrolü bunu yakalamalı.
    return f"User-agent: *\nAllow: /\nDisallow: /ornek-hatali\nSitemap: {base}/sitemap.xml\n"


@app.get("/sitemap.xml")
def sitemap(request: Request):
    base = str(request.base_url).rstrip("/")
    urls = "".join(f"<url><loc>{base}{p}</loc></url>" for p in ("/", "/hakkinda", "/contact"))
    return Response(
        f"<?xml version='1.0' encoding='UTF-8'?>"
        f"<urlset xmlns='http://www.sitemaps.org/schemas/sitemap/0.9'>{urls}</urlset>",
        media_type="application/xml",
    )


@app.get("/paylasim.png")
def share_image():
    return Response(SHARE_PNG, media_type="image/png")


@app.get("/favicon.svg")
def favicon():
    return Response(FAVICON_SVG, media_type="image/svg+xml")

SECURITY_HEADERS = {
    "Content-Security-Policy": "default-src 'self'; style-src 'self' 'unsafe-inline'",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "same-origin",
}


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    if not request.url.path.startswith("/ornek-hatali"):
        response.headers.update(SECURITY_HEADERS)
    return response


# Kontrol kataloğunun sorunları yakaladığını göstermek için bilerek hatalı yazılmış sayfa.
BAD_PAGE = """<!DOCTYPE html>
<html><head><meta charset="utf-8"><title>X</title></head>
<body>
  <h2>Hatalı örnek sayfa</h2>
  <h4>Başlık seviyesi atlanmış</h4>
  <img src="/yok.png">
  <a href="/olmayan-sayfa">Kırık bağlantı</a>
  <a href="/contact">Çalışan bağlantı</a>
  <a href="/ornek-hatali"><span></span></a>
  <input type="text" name="arama">
  <button></button>
  <div style="width:1200px;background:#eee">Mobilde taşan geniş kutu</div>
  <p style="color:#cfcfcf;background:#fff">Zor okunan açık gri yazı</p>
  <script>console.error("Örnek konsol hatası"); undefinedFunction();</script>
</body></html>"""


@app.get("/ornek-hatali", response_class=HTMLResponse)
def bad_page():
    return HTMLResponse(BAD_PAGE)


def current_user(request: Request) -> str | None:
    return SESSIONS.get(request.cookies.get(SESSION_COOKIE, ""))


def nav(user: str | None) -> str:
    links = "<a href='/dashboard'>Panel</a><a href='/hakkinda'>Hakkında</a><a href='/contact'>İletişim</a>"
    if user:
        links += "<a href='/logout' data-testid='logout'>Çıkış</a>"
    return f"<nav>{links}</nav>"


def login_form(error: str = "", email: str = "") -> str:
    err = f"<p class='error' role='alert' data-testid='login-error'>{html.escape(error)}</p>" if error else ""
    return f"""
    <h1>Giriş yap</h1>
    <form method="post" action="/login" data-testid="login-form">
      <label for="email">E-posta</label>
      <input id="email" name="email" type="email" value="{html.escape(email)}">
      <label for="password">Parola</label>
      <input id="password" name="password" type="password">
      <button type="submit">Giriş</button>
    </form>{err}"""


@app.get("/", response_class=HTMLResponse)
def index(request: Request):
    if current_user(request):
        return RedirectResponse("/dashboard", status_code=303)
    return page("Giriş", nav(None) + login_form(), request)


@app.post("/login", response_class=HTMLResponse)
def login(email: str = Form(""), password: str = Form("")):
    email = email.strip().lower()
    if not email or not password:
        return page("Giriş", login_form("E-posta ve parola zorunludur.", email))
    if DEMO_USERS.get(email) != password:
        return page("Giriş", login_form("E-posta veya parola hatalı.", email))
    token = secrets.token_urlsafe(16)
    SESSIONS[token] = email
    resp = RedirectResponse("/dashboard", status_code=303)
    resp.set_cookie(SESSION_COOKIE, token, httponly=True, samesite="lax")
    return resp


@app.get("/logout")
def logout(request: Request):
    SESSIONS.pop(request.cookies.get(SESSION_COOKIE, ""), None)
    resp = RedirectResponse("/", status_code=303)
    resp.delete_cookie(SESSION_COOKIE)
    return resp


@app.get("/dashboard", response_class=HTMLResponse)
def dashboard(request: Request):
    user = current_user(request)
    if not user:
        return RedirectResponse("/", status_code=303)
    return page(
        "Panel",
        f"{nav(user)}<h1>Panel</h1>"
        f"<p data-testid='welcome'>Hoş geldin, {html.escape(user)}</p>",
        request,
    )


@app.get("/hakkinda", response_class=HTMLResponse)
def about(request: Request):
    return page(
        "Hakkında",
        nav(current_user(request)) + "<h1>Bu örnek site hakkında</h1>"
        "<p>Bu sayfa, AutoTest'in çok sayfalı site taramasını denemek için vardır. Tarama; giriş, hakkında ve "
        "iletişim sayfalarını bağlantılardan ve site haritasından bulur, her birini ayrı ayrı kontrol eder.</p>",
        request,
    )


def contact_form(values: dict[str, str], errors: dict[str, str]) -> str:
    def field(name: str, label: str, tag: str = "input", type_: str = "text") -> str:
        val = html.escape(values.get(name, ""))
        control = (
            f"<textarea id='{name}' name='{name}' rows='4'>{val}</textarea>"
            if tag == "textarea"
            else f"<input id='{name}' name='{name}' type='{type_}' value='{val}'>"
        )
        err = errors.get(name)
        err_html = f"<div class='field-error' data-testid='error-{name}'>{html.escape(err)}</div>" if err else ""
        return f"<label for='{name}'>{label}</label>{control}{err_html}"

    return f"""
    <h1>İletişim</h1>
    <form method="post" action="/contact" data-testid="contact-form" novalidate>
      {field("name", "Ad Soyad")}
      {field("email", "E-posta", type_="email")}
      {field("message", "Mesaj", tag="textarea")}
      <button type="submit">Gönder</button>
    </form>
    <details>
      <summary>Ne kadar sürede yanıt veriyorsunuz?</summary>
      <p>Genellikle iki iş günü içinde. Bizi daha yakından tanımak için <a href="/hakkinda">hakkımızda sayfasına</a> bakın.</p>
    </details>"""


@app.get("/contact", response_class=HTMLResponse)
def contact_page(request: Request):
    return page("İletişim", nav(current_user(request)) + contact_form({}, {}), request)


@app.post("/contact", response_class=HTMLResponse)
def contact_submit(
    request: Request,
    name: str = Form(""),
    email: str = Form(""),
    message: str = Form(""),
):
    values = {"name": name.strip(), "email": email.strip(), "message": message.strip()}
    errors: dict[str, str] = {}
    if not values["name"]:
        errors["name"] = "Ad Soyad zorunludur."
    if not EMAIL_RE.match(values["email"]):
        errors["email"] = "Geçerli bir e-posta adresi girin."
    if len(values["message"]) < 10:
        errors["message"] = "Mesaj en az 10 karakter olmalıdır."
    user = current_user(request)
    if errors:
        return page("İletişim", nav(user) + contact_form(values, errors))
    return page(
        "Teşekkürler",
        f"{nav(user)}<h1>Teşekkürler</h1>"
        f"<p class='success' data-testid='contact-success'>"
        f"Mesajın alındı, {html.escape(values['name'])}.</p>",
    )
