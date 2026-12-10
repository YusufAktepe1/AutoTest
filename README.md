# AutoTest

[![Testler](https://github.com/YusufAktepe1/AutoTest/actions/workflows/tests.yml/badge.svg)](https://github.com/YusufAktepe1/AutoTest/actions/workflows/tests.yml) [![Lisans: MIT](https://img.shields.io/badge/lisans-MIT-blue.svg)](LICENSE)

Web uygulamaları için Playwright tabanlı uçtan uca (E2E) test platformu. Testleri komut satırından ya da web arayüzünden çalıştırır. Her test için ekran görüntüsü alır ve sonuçları filtrelenebilir raporlarda toplar. GitHub Actions'ta birden fazla tarayıcıda koşar.

> Durum: **v0.2.** Giriş, form ve sayfa akışı testleri; ekran görüntülü HTML rapor; React yönetim arayüzü; CI.

## Özellikler

- **Web arayüzü (React):** Testleri arayıp seçme, tarayıcı ve hedef adres belirleme, çalıştırmayı başlatma. Sonuçlar test bittikçe canlı olarak ekrana düşer. Çalıştırma geçmişi, hata ayrıntısı ve büyütülebilir ekran görüntüleri.
- **Kendi kendine yeten test ortamı:** Hedef adres verilmezse içerideki demo uygulama (FastAPI) boş bir portta otomatik başlatılır. Testler dış bir siteye bağımlı değildir.
- **Herhangi bir siteye yöneltilebilir:** `--target-url` (ya da arayüzdeki "Hedef adres") ile başka bir uygulama test edilebilir.
- **Ekran görüntüsü:** Başarılı ya da başarısız her testin sonunda tam sayfa görüntü alınır.
- **HTML rapor:** Özet kartlar, başarı oranı, durum filtresi; başarısız testler en üstte.
- **Makine tarafından okunabilir çıktı:** `results.json`.
- **Çoklu tarayıcı:** Chromium, Firefox, WebKit.
- **CI:** GitHub Actions'ta Chromium ve Firefox matrisi; arayüz için tip kontrolü ve derleme.

## Kurulum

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

## Komut satırı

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
| `GET /api/tests` | Test listesi (`?refresh=true` ile yeniden okur) |
| `POST /api/runs` | Çalıştırma başlatır: `{"tests": [], "browser": "chromium", "target_url": null, "headed": false}`. Boş `tests` tüm testler demektir. Aynı anda tek çalıştırma yapılabilir (sürüyorsa `409`). |
| `GET /api/runs` | Çalıştırma geçmişi ve süren çalıştırma |
| `GET /api/runs/{id}` | Durum, sonuçlar ve konsol çıktısı |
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
  __main__.py   `python -m autotest` girişi
demo_app/
  app.py        test edilen örnek uygulama (giriş, panel, iletişim formu)
  seed.py       demo test kullanıcısı
web/            React + TypeScript + Vite arayüzü
  src/pages/    Yeni çalıştırma, Geçmiş, Çalıştırma ayrıntısı
tests/
  test_login.py         giriş senaryoları
  test_contact_form.py  form doğrulama senaryoları
  test_navigation.py    sayfa başlıkları, yönlendirme, konsol hataları
  test_report.py        rapor üreticisinin birim testleri
  test_server.py        API testleri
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

- Test senaryoları kodla yazılıyor; arayüz bunları seçip çalıştırıyor ama düzenlemiyor.
- Görsel regresyon (ekran görüntüsü karşılaştırması) henüz yok; referans görüntü ve piksel farkı eşiği planlanıyor.
- Aynı anda tek çalıştırma yapılabiliyor. Çalışan bir işi arayüzden durdurma, paralel çalıştırma (`pytest-xdist`) ve çalıştırmaları karşılaştırma eklenecek.
- Arayüzde kimlik doğrulama yok; bu yüzden sunucu yalnızca yerel adrese bağlanır. İnternete açılmamalıdır.
- Demo uygulamanın oturumları bellek içinde tutulur; yalnızca test amaçlıdır.

## Lisans

[MIT](LICENSE) © 2026 Yusuf Aktepe
