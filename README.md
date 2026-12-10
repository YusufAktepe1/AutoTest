# AutoTest

[![Testler](https://github.com/YusufAktepe1/AutoTest/actions/workflows/tests.yml/badge.svg)](https://github.com/YusufAktepe1/AutoTest/actions/workflows/tests.yml) [![Lisans: MIT](https://img.shields.io/badge/lisans-MIT-blue.svg)](LICENSE)

Web siteleri için Playwright tabanlı test platformu. **Herhangi bir sitenin adresini verip hazır kontrollerden istediklerinizi seçerek** sayfa sağlığını ölçer; ayrıca kodla yazılmış uçtan uca (E2E) test senaryolarını çalıştırır. Her test için ekran görüntüsü alır ve sonuçları filtrelenebilir raporlarda toplar. GitHub Actions'ta birden fazla tarayıcıda koşar.

> Durum: **v0.3.** Site kontrol kataloğu (8 kontrol); E2E test paketi; ekran görüntülü HTML rapor; React arayüzü; CI.
>
> Tamamen ücretsiz ve açık kaynak araçlarla çalışır; ücretli bir hizmete ya da API anahtarına ihtiyaç duymaz.

## Özellikler

- **Site kontrolü:** Adresi girin, kontrolleri işaretleyin, çalıştırın. Sayfa açılışı, konsol hataları, kırık bağlantılar, erişilebilirlik, SEO, mobil görünüm, HTTPS/güvenlik başlıkları ve metin arama. Sonuçlar başarılı / uyarı / başarısız olarak, ayrıntı ve ekran görüntüsüyle gelir.
- **Tüm siteyi tarama:** Bağlantılardan ve site haritasından en fazla 50 sayfa bulunur, her sayfa kontrol edilir; tekrarlanan başlık/açıklama, kırık sayfalar ve site haritasında olup bağlantı verilmeyen sayfalar "Site geneli" başlığında toplanır.
- **Önceki kontrolle karşılaştırma:** Aynı adres yeniden kontrol edilince puan değişimi, düzelen ve yeni çıkan sorunlar, ekran görüntüsünün piksel farkı (değişen yerler kırmızı) gösterilir.
- **Sorunlu yerler işaretli:** Erişilebilirlik ve mobil sorunlarında ilgili öğeler ekran görüntüsünde numaralı kırmızı (sorun) ya da turuncu (öneri) çerçeveyle işaretlenir; bulgu listesindeki numara resimdeki numarayla eşleşir.
- **Derin erişilebilirlik:** axe-core ile WCAG 2.2 AA kuralları; bulgular Türkçe açıklamalı.
- **Kodsuz senaryolar:** "Yaz, tıkla, şu yazı görünmeli" gibi adımlarla kod yazmadan senaryo kurup çalıştırma; her adımın ekran görüntüsü.
- **PDF rapor:** Her çalıştırmanın raporu tek tıkla PDF olarak indirilebilir.
- **Düzenli kontrol:** Seçili kontroller Windows Görev Zamanlayıcı ile her gün ya da her hafta kendiliğinden çalışır.
- **Web arayüzü (React):** Testleri arayıp seçme, tarayıcı ve hedef adres belirleme, çalıştırmayı başlatma. Sonuçlar test bittikçe canlı olarak ekrana düşer. Çalıştırma geçmişi, hata ayrıntısı ve büyütülebilir ekran görüntüleri.
- **Kendi kendine yeten test ortamı:** Hedef adres verilmezse içerideki demo uygulama (FastAPI) boş bir portta otomatik başlatılır. Testler dış bir siteye bağımlı değildir.
- **Herhangi bir siteye yöneltilebilir:** `--target-url` (ya da arayüzdeki "Hedef adres") ile başka bir uygulama test edilebilir.
- **Ekran görüntüsü:** Başarılı ya da başarısız her testin sonunda tam sayfa görüntü alınır.
- **HTML rapor:** Özet kartlar, başarı oranı, durum filtresi; başarısız testler en üstte.
- **Makine tarafından okunabilir çıktı:** `results.json`.
- **Çoklu tarayıcı:** Chromium, Firefox, WebKit.
- **CI:** GitHub Actions'ta Chromium ve Firefox matrisi; arayüz için tip kontrolü ve derleme.

## Hızlı başlangıç (Windows)

Proje klasöründeki **`AutoTest.bat`** dosyasına çift tıklayın. İlk çalıştırmada gerekli her şeyi kurar (Python sanal ortamı, paketler, Chromium, arayüz derlemesi), sonra arayüzü tarayıcınızda açar. Sonraki çalıştırmalar birkaç saniye sürer. Kapatmak için açılan siyah pencerede `Ctrl+C`'ye basın ya da pencereyi kapatın.

Kontrolleri denemek isterseniz **`Demo-Site.bat`** ile örnek siteyi başlatıp arayüzde `http://127.0.0.1:8765/ornek-hatali` adresini kontrol edin.

Gereksinimler: [Python 3.11+](https://www.python.org) (kurulumda "Add python.exe to PATH" işaretli) ve [Node.js LTS](https://nodejs.org). İkisi de ücretsizdir.

## Kurulum (elle)

Gereksinimler: Python 3.11+, Node.js 20+ (yalnızca web arayüzü için).

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate   |   macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
python -m playwright install chromium

# Web arayüzü
cd web
npm install
npm run build
cd ..
```

## Web arayüzü

```bash
python -m autotest.server
```

Ardından tarayıcıda <http://127.0.0.1:8000> adresini açın. Sunucu bilgisayarda test kodu çalıştırdığı için yalnızca `127.0.0.1` adresinden erişilebilir.

Arayüz üzerinde geliştirme yaparken anlık yenileme için iki terminal kullanın:

```bash
python -m autotest.server          # API, 8000 portu
cd web && npm run dev              # arayüz, http://localhost:5173 (API isteklerini 8000'e yönlendirir)
```

Her çalıştırma `runs/<id>/` klasöründe saklanır: `meta.json`, `results.json`, `log.txt`, `index.html` ve `screenshots/`.

## Site kontrolü (kontrol kataloğu)

| Kontrol | Ne yapar |
|---|---|
| Sayfa açılıyor mu | HTTP durum kodu ve yüklenme süresi (3 sn üstü uyarı, 10 sn üstü hata), ekran görüntüsü |
| Konsol hataları | JavaScript hataları ve yakalanmamış istisnalar |
| Kırık bağlantılar | Aynı sitedeki bağlantılar (en fazla 40, istekler arasında beklenir) ve yüklenemeyen görsel/betik/stil dosyaları |
| Temel erişilebilirlik | `lang`, görsel alt metni, form etiketleri, düğme/bağlantı adları, başlık sırası |
| Mobil görünüm | 390×844 ekranda yatay taşma, taşan öğeler, ekran görüntüsü |
| HTTPS ve güvenlik başlıkları | HTTPS, HSTS, CSP, X-Content-Type-Options, Referrer-Policy |
| Metin sayfada var mı | Verdiğiniz metnin sayfada geçip geçmediği |
| SEO: başlık, açıklama ve meta etiketleri | Başlık/açıklama uzunluğu ve tekrarı, `noindex`/`nofollow` (etiket ve `X-Robots-Tag`), canonical, dil, karakter kodlaması, viewport, hreflang, adres (URL) yapısı |
| SEO: başlıklar ve içerik | Tek H1, başlık sırası, kelime sayısı, başlıktaki kelimelerin içerikte geçmesi, site içi bağlantılar, "buraya tıklayın" gibi anlamsız bağlantı metinleri, site içi `nofollow` |
| SEO: görseller | Yüklenmeyen görseller, alt metni (eksik, uzun, dosya adı), dosya boyutu, gereğinden büyük görseller, `width`/`height`, WebP/AVIF, tembel yükleme |
| SEO: sosyal medya önizlemesi ve yapılandırılmış veri | Open Graph ve X kartı, paylaşım görselinin açılması, favicon, JSON-LD (okunabilirlik ve `@type`) |
| SEO: taranabilirlik | `robots.txt` (siteyi ya da sayfayı engelliyor mu), site haritası (`sitemap.xml`), http → https yönlendirmesi |
| SEO: hız ve sayfa ağırlığı | Sunucu yanıtı (TTFB), FCP, LCP, CLS, sayfa ağırlığı, istek sayısı, sıkıştırma, açılışı geciktiren betikler, HTML öğe sayısı |

Her bulgu sade bir dille üç şey söyler: **ne bulundu** (kanıtıyla), **neden önemli**, **nasıl düzeltilir**. Her kontrol 100 puanla başlar; her sorun 30, her öneri 10 puan düşürür. Rapor genel puanı, kategori puanlarını ve "Önce bunları düzeltin" listesini en üstte gösterir. SEO kontrolleri yalnızca tarayıcının kendi ölçümlerini kullanır; ücretli bir hizmete bağlı değildir ve siteye yalnızca birkaç istek atar (robots.txt, site haritası, paylaşım görseli).

Arayüzde **Site kontrolü** sekmesinden ya da komut satırından:

```bash
python -m autotest.checks --list
python -m autotest.checks --url https://ornek.com
python -m autotest.checks --url https://ornek.com --checks page_load,seo,mobile
python -m autotest.checks --url https://ornek.com --checks text_present --text "Hakkımızda"
```

Rapor varsayılan olarak `reports/site/index.html` konumunda oluşur. Başarısız kontrol varsa çıkış kodu `1` olur; CI'da kullanılabilir.

Kontroller sitenin sahibinin göreceği sıradan istekler yapar; güvenlik açığı taraması, form gönderme ya da yük testi yapmaz. Yine de **yalnızca kendi sitelerinizi ya da test etme izniniz olan siteleri** kontrol edin. Bot koruması (CAPTCHA vb.) olan siteler kontrolü engelleyebilir.

**Siteyi tarama:** Arayüzde "Kapsam" seçeneğinden ya da `--max-pages 25` ile. Yalnızca aynı alan adındaki sayfalara gidilir, robots.txt'nin kapattığı ve çıkış/yönetim gibi sayfalar atlanır, sayfalar arasında beklenir.

**Karşılaştırma:** Arayüzden aynı adres yeniden kontrol edildiğinde bir önceki kontrolle otomatik karşılaştırılır. Komut satırında `--baseline runs/<id>/results.json` ile verilir.

**PDF:** Çalıştırma sayfasındaki "PDF indir" düğmesi, komut satırında `--pdf` ya da `python -m autotest.pdf <rapor klasörü>`.

**Düzenli kontrol:** Site kontrolü sayfasındaki "Düzenli kontrol" bölümü seçili ayarları kaydeder ve `AutoTest\<id>` adlı bir Windows görevi oluşturur. Görev yalnızca bilgisayar açık ve oturum açıkken çalışır; sonuçlar Geçmiş'te görünür. Silmek için aynı bölümdeki ✕ düğmesi (Windows görevi de silinir). `python -m autotest.schedule list` kayıtlı zamanlamaları listeler.

Denemek için demo uygulamada bilerek hatalı yazılmış bir sayfa var:

```bash
python -m uvicorn demo_app.app:app --port 8765
python -m autotest.checks --url http://127.0.0.1:8765/ornek-hatali
```

## Kodsuz senaryolar

**Senaryolar** sekmesinde bir başlangıç adresi ve adımlar girilir. Öğeler ekranda görünen yazıyla tarif edilir (düğme yazısı, alan etiketi ya da ipucu yazısı); bulunamazsa CSS seçici (`#arama`) yazılabilir. İşlemler: adrese git, tıkla, yaz, listeden seç, kutuyu işaretle, tuşa bas, bekle, yazı görünmeli / görünmemeli, öğe görünmeli, adres / başlık şunu içermeli, ekran görüntüsü al. Bir adım başarısız olursa kalanlar atlanır ve hata Türkçe açıklanır.

Senaryolar `scenarios/` klasöründe düz metin (JSON) olarak saklanır: **gerçek parolalarınızı kaydetmeyin**, test hesabı kullanın. "Gizli" işaretli değerler raporda `••••••` olarak görünür. "Örnek senaryoyu aç" düğmesi demo sitede giriş/çıkış senaryosunu yükler.

## Komut satırı (test paketi)

```bash
python -m autotest                              # tüm testler, demo uygulamaya karşı
python -m autotest --headed                     # tarayıcıyı görerek
python -m autotest --browser-name firefox       # başka tarayıcı (önce: playwright install firefox)
python -m autotest -k giris                     # yalnızca adında "giris" geçen testler
python -m autotest --target-url http://localhost:3000   # başka bir uygulama
```

Çalışma bitince rapor `reports/index.html` konumunda oluşur.

| Seçenek | Varsayılan | Açıklama |
|---|---|---|
| `--target-url` | – | Test edilecek uygulama. Boşsa demo uygulama başlatılır. |
| `--browser-name` | `chromium` | `chromium`, `firefox` veya `webkit` |
| `--headed` | kapalı | Tarayıcıyı görünür çalıştırır |
| `--report-dir` | `reports` | Rapor ve ekran görüntüsü klasörü |

## API

| Uç nokta | Açıklama |
|---|---|
| `GET /api/checks` | Kontrol kataloğu |
| `POST /api/site-runs` | Site kontrolü başlatır: `{"url": "https://…", "checks": ["page_load", "seo_meta"], "params": {"text_present": {"text": "…"}}, "browser": "chromium", "max_pages": 1}` |
| `GET /api/tests` | Test listesi (`?refresh=true` ile yeniden okur) |
| `POST /api/runs` | Çalıştırma başlatır: `{"tests": [], "browser": "chromium", "target_url": null, "headed": false}`. Boş `tests` tüm testler demektir. Aynı anda tek çalıştırma yapılabilir (sürüyorsa `409`). |
| `GET /api/runs` | Çalıştırma geçmişi ve süren çalıştırma |
| `GET /api/runs/{id}` | Durum, sonuçlar, konsol çıktısı ve (varsa) önceki kontrolle karşılaştırma |
| `GET /api/runs/{id}/pdf` | Raporun PDF'i (ilk istekte oluşturulur) |
| `GET/POST /api/scenarios`, `PUT/DELETE /api/scenarios/{id}`, `POST /api/scenarios/{id}/run` | Kodsuz senaryolar |
| `GET/POST /api/schedules`, `DELETE /api/schedules/{id}`, `POST /api/schedules/{id}/run` | Düzenli kontroller |
| `GET /runs/{id}/...` | HTML rapor ve ekran görüntüleri |

Etkileşimli API belgesi: <http://127.0.0.1:8000/docs>

## Proje yapısı

```
autotest/
  plugin.py     pytest eklentisi: seçenekler, demo sunucu, tarayıcı fixture'ları, sonuç toplama
  report.py     results.json ve HTML rapor üretimi
  runs.py       çalıştırmaları arka planda başlatan ve diskte saklayan yönetici
  server.py     web arayüzünün kullandığı FastAPI sunucusu
  fsutil.py     Windows'ta güvenli dosya yazma
  checks/       kontrol kataloğu: base.py, catalog.py, seo.py, axe.py, crawl.py (site tarama), runner.py
  compare.py    iki çalıştırmanın bulgularını karşılaştırır
  visual.py     ekran görüntüsü piksel farkı (tarayıcının canvas'ı ile)
  scenarios.py  kodsuz senaryolar: doğrulama, saklama, çalıştırma
  pdf.py        HTML raporu PDF'e çevirir
  schedule.py   Windows Görev Zamanlayıcı ile düzenli kontroller
  vendor/axe/   axe-core (MPL-2.0)
  __main__.py   `python -m autotest` girişi
demo_app/
  app.py        test edilen örnek uygulama (giriş, panel, iletişim formu, /ornek-hatali)
  seed.py       demo test kullanıcısı
web/            React + TypeScript + Vite arayüzü
  src/pages/    Site kontrolü, Test paketi, Geçmiş, Çalıştırma ayrıntısı
tests/
  test_login.py         giriş senaryoları
  test_contact_form.py  form doğrulama senaryoları
  test_navigation.py    sayfa başlıkları, yönlendirme, konsol hataları
  test_report.py        rapor üreticisinin birim testleri
  test_server.py        API testleri
  test_checks.py        kontrol kataloğunun testleri (sağlam ve hatalı sayfaya karşı)
  test_compare.py       karşılaştırma ve görsel fark
  test_scenarios.py     kodsuz senaryolar
  test_schedule.py      düzenli kontroller (Görev Zamanlayıcı taklit edilir)
.github/workflows/tests.yml
```

## Yeni test yazmak

`tests/` altına `test_*.py` dosyası ekleyin ve `page` fixture'ını kullanın. Göreli adresler hedef uygulamaya göre çözülür. Yeni testler, arayüzde "Yenile" düğmesine basınca listede görünür.

```python
from playwright.sync_api import Page, expect

def test_ornek(page: Page):
    page.goto("/contact")
    expect(page.get_by_role("heading", name="İletişim")).to_be_visible()
```

## Bilinen kısıtlar ve sonraki adımlar

- Site taraması en fazla 50 sayfa ile sınırlı; JavaScript ile sonradan yüklenen bağlantılar bulunamayabilir.
- Görsel karşılaştırma yalnızca açılış ekran görüntüsüne bakar; tarih, reklam gibi değişen içerikler de fark sayılır.
- Düzenli kontroller yalnızca Windows'ta ve bilgisayar açıkken çalışır.
- Aynı anda tek çalıştırma yapılabiliyor; zamanı gelen bir kontrol, başka çalıştırma sürüyorsa o sefer atlanır.
- Arayüzde kimlik doğrulama yok; bu yüzden sunucu yalnızca yerel adrese bağlanır. İnternete açılmamalıdır.
- Demo uygulamanın oturumları bellek içinde tutulur; yalnızca test amaçlıdır.

## Lisans

[MIT](LICENSE) © 2026 Yusuf Aktepe
