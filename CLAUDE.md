# AutoTest – Claude için proje notları

Playwright tabanlı web test platformu: Python (pytest + FastAPI) arka uç, React + TypeScript (Vite) arayüz.
Kullanıcıyla Türkçe konuş; arayüz metinleri, rapor metinleri ve test adları Türkçe.

## Kesin kurallar

- **Bütçe 0 TL.** Yalnızca ücretsiz ve açık kaynak araçlar. Ücretli API, SaaS, barındırma ya da
  ücretli plan gerektiren bir şey önerme ve ekleme. Yeni bağımlılık eklemeden önce lisansının ücretsiz
  ve açık kaynak olduğunu doğrula; mümkünse bağımlılık eklemek yerine birkaç satır kod yaz.
- **Kontroller saldırgan olmamalı.** Kontrol kataloğu yalnızca bir kullanıcının sayfayı açarken
  yapacağı türden istekler yapar: güvenlik açığı taraması, form doldurup gönderme, kaba kuvvet,
  yük testi yok. Bağlantı kontrolü aynı siteyle ve `MAX_LINKS` ile sınırlı, istekler arasında
  `request_delay` kadar beklenir. Bu sınırları gevşetme.
- **Sunucu yalnızca `127.0.0.1`'e bağlanır.** Kimlik doğrulaması yok ve bilgisayarda kod çalıştırıyor;
  `0.0.0.0`'a açma.
- **Gerçek parola ya da gizli anahtar yok.** Demo kullanıcısı (`demo_app/seed.py`) uydurma bir test
  değeridir. Repo herkese açık (public).

## Komutlar (Windows, proje kökünden)

`AutoTest.bat` kullanıcı içindir: eksikse kurulum yapar, `autotest.server --open` ile arayüzü açar;
sunucu zaten çalışıyorsa yalnızca tarayıcıyı açar. `Demo-Site.bat` demo siteyi 8765'te başlatır.
`.bat` dosyaları CRLF olmalı (`.gitattributes`) ve UTF-8 olduğu için `chcp 65001` ile başlar;
`( … )` blokları içindeki `echo` metinlerinde parantez kullanma.

```powershell
.venv\Scripts\python -m autotest                     # tüm testler (E2E + birim + API)
.venv\Scripts\python -m autotest -k checks            # yalnızca adında "checks" geçenler
.venv\Scripts\python -m autotest.server               # arayüz + API: http://127.0.0.1:8000
.venv\Scripts\python -m autotest.checks --url URL     # site kontrolü (komut satırı)
.venv\Scripts\python -m autotest.checks --list        # kontrol listesi
cd web; npm run build                                 # tip kontrolü + arayüz derlemesi (web/dist)
cd web; npm run dev                                   # geliştirme: http://localhost:5173 (API'yi 8000'e yönlendirir)
```

- Genel Python ortamındaki `flet` eklentisi pytest'i bozuyor; **her zaman `.venv` kullan.**
- Node bu makinede `C:\Program Files\nodejs`. Bash aracında PATH'te olmayabilir:
  `export PATH="/c/Program Files/nodejs:$PATH"`.
- Arayüz değişikliği sonrası `npm run build` çalıştır; sunucu `web/dist`'i sunar.
- Python tarafı değişince çalışan `autotest.server`'ı yeniden başlat.

## Yapı

```
autotest/
  plugin.py      pytest eklentisi: --target-url/--browser-name/--headed/--report-dir, demo sunucu,
                 page fixture'ı, her testte ekran görüntüsü, results.json (canlı) + HTML rapor
  report.py      results.json + index.html; readable() ve strip_ansi() yardımcıları
  runs.py        RunManager: çalıştırmaları alt süreçte başlatır, runs/<id>/ altında saklar
  server.py      FastAPI: /api/tests, /api/runs (+ /pdf), /api/checks, /api/site-runs, /api/scenarios,
                 /api/schedules, /runs/* statik
  compare.py     iki results.json'ın bulgu/puan farkı; visual.py ekran görüntüsü piksel farkı (canvas)
  scenarios.py   kodsuz senaryolar (ACTIONS, validate, ScenarioStore, run_scenario); scenarios/ git'e girmez
  pdf.py         index.html → PDF (Chromium page.pdf), runs/<id>/rapor.pdf önbellek
  schedule.py    Windows Görev Zamanlayıcı (schtasks) ile düzenli kontroller; schedules/ git'e girmez
  fsutil.py      atomic_write_text (Windows'ta dosya kilidine karşı yeniden dener)
  checks/        kontrol kataloğu
    base.py      CheckDef, CheckContext, CheckResult, @check kaydı, sonuç sabitleri
    catalog.py   genel kontroller (yükleme, konsol, bağlantılar, erişilebilirlik, mobil, güvenlik)
    seo.py       6 SEO kontrolü (meta, içerik, görseller, sosyal/JSON-LD, robots/sitemap, hız)
    axe.py       axe-core (autotest/vendor/axe, MPL-2.0) ile WCAG; Türkçe kural metinleri TR sözlüğünde
    mark.py      sorunlu öğeleri numaralı çerçeveyle işaretler: kontrol Finding.targets'a CSS seçici
                 yazar (kendi betiklerinde TAG_JS'in tag(el) yardımcısıyla), runner mark_problems'ı çağırır
                 (ayrı sayfa açan kontrol, ör. mobile, kendisi çağırır); sonuç extra.marked, Finding.marker
    crawl.py     site tarama: Discovery (bağlantı + sitemap, robots), merge_check, site_overview
    runner.py    sayfa(ları) yükler, kontrolleri çalıştırır; --max-pages ile tarar, --baseline ile karşılaştırır
    __main__.py  komut satırı
demo_app/        test edilen örnek site; /ornek-hatali bilerek hatalı sayfa (kontrollerin testi için)
web/src/         pages/SiteCheckPage, ScenarioPage, NewRunPage (test paketi), RunListPage, RunDetailPage;
                 components/SiteReport (site raporu + karşılaştırma), SchedulePanel
tests/           test_login, test_contact_form, test_navigation (E2E), test_report, test_server,
                 test_checks, test_compare, test_scenarios, test_schedule
```

## Sözleşmeler ve tuzaklar

- **Sonuç biçimi ortak.** pytest çalıştırmaları ve site kontrolleri aynı `results.json` şemasını yazar
  (`nodeid, name, module, outcome, duration, error, screenshot, url, extra`). Sonuçlar:
  `passed | warning | failed | error | skipped`. `warning` yalnızca site kontrollerinde kullanılır.
  Şemayı değiştirirsen `report.py`, `web/src/types.ts` ve `RunDetailPage` birlikte güncellenmeli.
- **Yeni kontrol eklemek:** `checks/catalog.py` (genel) ya da `checks/seo.py` (SEO) içinde
  `@check(id, başlık, kategori, açıklama)` ile bir fonksiyon yaz, `CheckResult(özet, [Finding(...)], ekran_görüntüsü)`
  döndür. Sonuç (`outcome`) ve puan (`score`) bulgulardan türetilir: en kötü bulgu `error` → failed,
  `warning` → warning; puan 100 − 30×hata − 10×uyarı. Atlanan/çöken kontroller `forced_outcome` kullanır.
  **Bulgular sade Türkçe yazılır** ve teknik bilgisi olmayan biri için anlaşılır olmalı: `title` (ne bulundu),
  `detail` (kanıt: gerçek değer/adres), `why` (neden önemli), `fix` (nasıl düzeltilir, mümkünse örnek kodla).
  Her `error`/`warning` bulgusunda `why` ve `fix` zorunlu (test ediliyor). İyi olan şeyler de `ok` bulgusu
  olarak eklenir. Arayüz ve HTML rapor aynı başlık+açıklamalı bulguları tek maddede toplar. Hem iyi sayfada
  (`/contact`) hem `/ornek-hatali` sayfasında beklenen sonucu `tests/test_checks.py`'ye ekle;
  `test_tum_kontroller_kayitli` listesini güncelle. Arayüz kontrolleri `/api/checks`'ten okur.
- **Windows dosya kilidi:** Sunucu `results.json`/`meta.json`'u okurken üzerine yazmak `os.replace`
  ile "Erişim engellendi" verir. Bu dosyalara her zaman `atomic_write_text` ile yaz.
- **Test kimlikleri:** pytest Türkçe parametreleri `\u015f` biçiminde kaçışlar. Kimlikleri olduğu gibi
  sakla (yalnızca dosya yolundaki `\` → `/`); görüntülerken `readable()` kullan.
- **Alt süreç argümanları:** Kullanıcı girdisi (URL, test kimliği) alt sürece `--x=değer` biçiminde ya da
  `--` ayırıcısından sonra verilir; kabuk (shell) kullanılmaz. URL'ler yalnızca http/https olabilir.
- Aynı anda tek çalıştırma (`409`). `runs/`, `reports/`, `web/dist/`, `scenarios/`, `schedules/` git'e girmez.
- **Tarama sınırları:** `MAX_PAGES_LIMIT=50`, sayfalar arası `PAGE_DELAY`, tüm sitede `SITE_LINK_BUDGET`
  bağlantı. `scope="site"` kontroller (ör. seo_crawl) yalnızca ilk sayfada çalışır. Gevşetme.
- **Senaryolar** kullanıcının kendi akışını çalıştırır (form doldurma dahil); bu kontrol kataloğu değildir.
  Gizli değerler (`secret`) adım adlarında ve raporda maskelenir; senaryo dosyaları düz metindir.
- **Zamanlama testleri** `schedule._schtasks`'ı taklit eder; testlerde gerçek Windows görevi oluşturma.
  Görev, `schedules/<id>.bat` üzerinden `python -m autotest.schedule run <id>` çalıştırır.

## Doğrulama

Bir değişikliği bitmiş saymadan önce: `python -m autotest` yeşil, `npm run build` hatasız; arayüzü
etkileyen değişikliklerde sunucuyu başlatıp tarayıcıda dene (demo site için:
`python -m uvicorn demo_app.app:app --port 8765`, sonra `http://127.0.0.1:8765/ornek-hatali`).
CI (GitHub Actions, public repoda ücretsiz) aynı adımları Chromium ve Firefox'ta çalıştırır.
