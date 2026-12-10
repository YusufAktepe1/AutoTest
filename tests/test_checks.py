"""Kontrol kataloğunun testleri.

Kontroller ayrı bir süreçte (`python -m autotest.checks`) demo uygulamaya karşı çalıştırılır;
hem komut satırı girişi hem de her kontrolün sonucu doğrulanır.
"""
import json
import subprocess
import sys

import pytest

from autotest.checks import REGISTRY


def run_cli(url: str, out_dir, browser: str, *extra: str) -> dict[str, dict]:
    proc = subprocess.run(
        [sys.executable, "-m", "autotest.checks", f"--url={url}", "--report-dir", str(out_dir),
         "--browser-name", browser, *extra],
        capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=180,
    )
    data = json.loads((out_dir / "results.json").read_text(encoding="utf-8"))
    results = {r["extra"]["check_id"]: r for r in data["results"]}
    results["_exit"] = proc.returncode  # type: ignore[assignment]
    results["_log"] = proc.stdout + proc.stderr  # type: ignore[assignment]
    results["_dir"] = out_dir  # type: ignore[assignment]
    return results


@pytest.fixture(scope="session")
def browser_name(pytestconfig) -> str:
    """Kontroller, test oturumunun kullandığı tarayıcıyla çalışır (CI'da her işte yalnızca biri kurulu)."""
    return pytestconfig.getoption("--browser-name")


@pytest.fixture(scope="module")
def good(base_url, tmp_path_factory, browser_name):
    return run_cli(f"{base_url}/contact", tmp_path_factory.mktemp("good"), browser_name, "--text", "İletişim")


@pytest.fixture(scope="module")
def bad(base_url, tmp_path_factory, browser_name):
    return run_cli(f"{base_url}/ornek-hatali", tmp_path_factory.mktemp("bad"), browser_name,
                   "--text", "olmayan-metin-123")


def outcomes(results: dict) -> dict[str, str]:
    return {k: v["outcome"] for k, v in results.items() if not k.startswith("_")}


GENERAL = {"page_load", "console_errors", "broken_links", "accessibility", "accessibility_axe", "mobile", "security",
           "text_present"}
SEO = {"seo_meta", "seo_content", "seo_images", "seo_social", "seo_crawl", "seo_speed"}


def test_tum_kontroller_kayitli():
    assert set(REGISTRY) == GENERAL | SEO
    for c in REGISTRY.values():
        assert c.title and c.description and c.category
    assert {c.category for c in REGISTRY.values() if c.id in SEO} == {"SEO"}


def test_saglam_sayfa_temiz_cikar(good):
    expected = {cid: "passed" for cid in GENERAL | SEO}
    expected["security"] = "warning"  # yerel demo HTTPS kullanmıyor; yerel adreste bu uyarıdır, hata değil
    assert outcomes(good) == expected, good["_log"]
    assert good["_exit"] == 0
    assert good["page_load"]["screenshot"] and good["mobile"]["screenshot"]


def test_hatali_sayfadaki_sorunlar_yakalanir(bad):
    assert outcomes(bad) == {
        "page_load": "passed",
        "console_errors": "failed",
        "broken_links": "failed",
        "accessibility": "failed",
        "accessibility_axe": "failed",
        "mobile": "failed",
        "security": "warning",
        "text_present": "failed",
        "seo_meta": "failed",
        "seo_content": "failed",
        "seo_images": "failed",
        "seo_social": "warning",
        "seo_crawl": "failed",
        "seo_speed": "passed",
    }, bad["_log"]
    assert bad["_exit"] == 1


def test_html_rapor_site_duzeninde(bad, tmp_path_factory):
    from autotest.report import render_site_html  # noqa: PLC0415

    results = [v for k, v in bad.items() if not k.startswith("_")]
    html = render_site_html(results, {"target": "http://x", "started_at": "2026-01-01T10:00:00",
                                      "browser": "chromium", "duration": 1})
    for fragment in ["Site Kontrol Raporu", "Önce bunları düzeltin", "Neden önemli?", "Nasıl düzeltilir?",
                     "JavaScript hatası (2)", "2026-01-01 10:00:00"]:
        assert fragment in html, fragment


def findings(result: dict) -> list[dict]:
    return result["extra"]["findings"]


def test_bulgular_yapisal_ve_anlasilir(bad, good):
    """Her sorun bulgusu: ne bulundu + neden önemli + nasıl düzeltilir. Sorunlar listenin başında gelir."""
    order = ["error", "warning", "info", "ok"]
    for results in (bad, good):
        for cid, r in results.items():
            if cid.startswith("_"):
                continue
            fs = findings(r)
            assert fs, cid
            assert [order.index(f["level"]) for f in fs] == sorted(order.index(f["level"]) for f in fs), cid
            for f in fs:
                assert f["title"], cid
                if f["level"] in ("error", "warning") and cid != "text_present":
                    assert f["why"] and f["fix"], f"{cid}: '{f['title']}' açıklamasız"
            assert r["extra"]["description"]
            score = r["extra"]["score"]
            assert score is None or 0 <= score <= 100


def test_puanlar(good, bad):
    assert good["seo_meta"]["extra"]["score"] == 100
    assert bad["seo_meta"]["extra"]["score"] < 50
    assert bad["seo_social"]["extra"]["score"] == 70  # 3 uyarı × 10


@pytest.mark.parametrize(
    ("check_id", "expected"),
    [
        ("console_errors", ["2 JavaScript hatası", "Örnek konsol hatası", "undefinedFunction"]),
        ("broken_links", ["/olmayan-sayfa → HTTP 404", "/yok.png"]),
        ("accessibility", ["Sayfa dili belirtilmemiş", "alt metni", "Etiketi olmayan form alanı",
                           "Düğme: button", "Bağlantı: a[href=\"/ornek-hatali\"]", "h2 → h4"]),
        ("mobile", ["yana taşıyor", "div", "viewport"]),
        ("accessibility_axe", ["kontrast yetersiz", "Görselin açıklaması (alt metni) yok", "Form alanının etiketi yok",
                               "Düğmenin okunabilir bir adı yok", "Sayfa dili belirtilmemiş"]),
        ("security", ["HTTPS", "CSP"]),
        ("seo_meta", ["Sayfa başlığı çok kısa", "\"X\" (1 karakter)", "meta description", "canonical",
                      "viewport"]),
        ("seo_content", ["ana başlık (H1) yok", "H2 → H4", "çok az yazı", "Metni olmayan bağlantılar"]),
        ("seo_images", ["yüklenemiyor", "alt metni", "width/height"]),
        ("seo_social", ["Open Graph", "og:image", "favicon", "JSON-LD"]),
        ("seo_crawl", ["robots.txt ile engellenmiş", "Disallow: /ornek-hatali"]),
    ],
)
def test_bulgular_ayrintida_gorunur(bad, check_id, expected):
    text = "\n".join(f"{f['title']} {f['detail']}" for f in findings(bad[check_id])) + "\n" + bad[check_id]["error"] + "\n" + bad[check_id]["extra"]["summary"]
    for fragment in expected:
        assert fragment in text, f"{check_id}: '{fragment}' bulunamadı:\n{text}"


def test_saglam_sayfada_seo_iyi_yanlar_gorunur(good):
    titles = {f["title"] for cid in SEO for f in findings(good[cid]) if f["level"] == "ok"}
    for t in ["Sayfa başlığı uygun uzunlukta", "Asıl adres (canonical) etiketi doğru", "Tek bir ana başlık (H1) var",
              "Paylaşım görseli erişilebilir", "Yapılandırılmış veri var", "Site haritası var",
              "robots.txt var ve bu sayfayı engellemiyor", "Sayfa sıkıştırılarak gönderiliyor"]:
        assert t in titles, t


def test_axe_bulgulari_rehber_baglantisi_icerir(bad):
    problems = [f for f in findings(bad["accessibility_axe"]) if f["level"] in ("error", "warning")]
    assert problems and all("dequeuniversity.com" in f["fix"] for f in problems)


def test_calisan_baglanti_kirik_sayilmaz(bad):
    assert "/contact" not in bad["broken_links"]["error"]


def test_acilamayan_sayfa(tmp_path, browser_name):
    results = run_cli("http://127.0.0.1:9/", tmp_path, browser_name, "--checks", "page_load,seo_meta,mobile")
    assert outcomes(results) == {"page_load": "failed", "seo_meta": "skipped", "mobile": "skipped"}
    assert results["seo_meta"]["extra"]["score"] is None
    assert findings(results["page_load"])[0]["fix"]
    assert (tmp_path / "index.html").exists()


def test_bilinmeyen_kontrol_reddedilir(tmp_path):
    proc = subprocess.run(
        [sys.executable, "-m", "autotest.checks", "--url=http://127.0.0.1:9", "--checks", "yok_boyle",
         "--report-dir", str(tmp_path)],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    assert proc.returncode == 2
    assert "Bilinmeyen kontrol" in proc.stderr


# ---------------------------------------------------------------- birim testleri (tarayıcısız)
from autotest.checks.base import CheckResult, Finding  # noqa: E402
from autotest.checks.seo import robots_blocks, robots_rules  # noqa: E402


def test_sonuc_en_kotu_bulgudan_turer():
    assert CheckResult("", [Finding("ok", "a")]).outcome == "passed"
    assert CheckResult("", [Finding("ok", "a"), Finding("info", "b")]).outcome == "passed"
    assert CheckResult("", [Finding("warning", "a")]).outcome == "warning"
    r = CheckResult("", [Finding("warning", "a"), Finding("error", "b"), Finding("error", "c")])
    assert r.outcome == "failed" and r.score == 100 - 10 - 30 - 30
    assert CheckResult("", [Finding("error", "x")] * 9).score == 0


@pytest.mark.parametrize(
    ("robots", "path", "blocked"),
    [
        ("User-agent: *\nDisallow: /", "/", True),
        ("User-agent: *\nDisallow:", "/", False),
        ("User-agent: *\nDisallow: /admin", "/admin/giris", True),
        ("User-agent: *\nDisallow: /admin", "/urunler", False),
        ("User-agent: *\nDisallow: /\nAllow: /blog", "/blog/yazi", False),
        ("User-agent: *\nDisallow: /*.pdf$", "/belge.pdf", True),
        ("User-agent: *\nDisallow: /*.pdf$", "/belge.pdf.html", False),
        ("User-agent: Googlebot\nDisallow:\n\nUser-agent: *\nDisallow: /", "/", False),
        ("User-agent: BadBot\nDisallow: /", "/", False),
    ],
)
def test_robots_kurallari(robots, path, blocked):
    rules, _ = robots_rules(robots)
    assert (robots_blocks(rules, path) is not None) == blocked


def test_robots_sitemap_satiri():
    _, sitemaps = robots_rules("User-agent: *\nAllow: /\nSitemap: https://a.com/sitemap.xml  # not")
    assert sitemaps == ["https://a.com/sitemap.xml"]


# ---------------------------------------------------------------- çok sayfalı tarama
@pytest.fixture(scope="module")
def crawl(base_url, tmp_path_factory, browser_name):
    return run_cli(f"{base_url}/", tmp_path_factory.mktemp("crawl"), browser_name, "--max-pages", "10",
                   "--checks", "page_load,broken_links,seo_meta,seo_crawl")


def test_tarama_sayfalari_bulur(crawl):
    overview = crawl["site_overview"]
    paths = [p["path"] for p in overview["extra"]["pages"]]
    # /dashboard giriş sayfasına yönlendirdiği için tekrar sayılmaz; /ornek-hatali robots.txt ile kapalı
    assert sorted(paths) == ["/", "/contact", "/hakkinda"], crawl["_log"]
    assert overview["outcome"] == "passed"
    assert {f["title"] for f in overview["extra"]["findings"]} >= {"Her sayfanın başlığı farklı",
                                                                  "Her sayfanın açıklaması farklı"}
    assert crawl["seo_meta"]["extra"]["pages_checked"] == 3
    assert crawl["seo_crawl"]["extra"]["pages_checked"] == 1  # site geneli kontrol bir kez çalışır
    assert {f["page"] for f in findings(crawl["seo_meta"])} == {"/", "/contact", "/hakkinda"}
    assert crawl["_exit"] == 0


def test_tarama_html_raporu(crawl, tmp_path_factory):
    from autotest.report import render_site_html  # noqa: PLC0415

    results = [v for k, v in crawl.items() if not k.startswith("_")]
    html = render_site_html(results, {"target": "x", "started_at": "2026-01-01T10:00:00", "browser": "c", "duration": 1})
    assert "Taranan sayfalar (3)" in html and "/hakkinda" in html


def test_tarama_adresleri():
    from autotest.checks.crawl import crawlable, normalize  # noqa: PLC0415

    host = "site.com"
    assert normalize("https://site.com#ust") == "https://site.com/"
    assert crawlable("https://site.com/urunler?sayfa=2", host)
    assert not crawlable("https://baska.com/", host)
    assert not crawlable("https://site.com/katalog.pdf", host)
    assert not crawlable("https://site.com/logout", host)
    assert not crawlable("mailto:a@site.com", host)


@pytest.mark.parametrize("check_id", ["accessibility", "accessibility_axe", "mobile"])
def test_sorunlu_ogeler_ekran_goruntusunde_isaretlenir(bad, check_id):
    extra = bad[check_id]["extra"]
    assert extra["marked"], "işaretli ekran görüntüsü yok"
    assert (bad["_dir"] / extra["marked"][0]["path"]).read_bytes().startswith(b"\x89PNG")
    markers = [f["marker"] for f in extra["findings"] if f["marker"]]
    assert markers and sorted(markers) == list(range(1, len(markers) + 1))  # 1'den başlayıp ardışık
    assert all(f["level"] in ("error", "warning") for f in extra["findings"] if f["marker"])


def test_sorunsuz_sayfada_isaret_yok(good):
    assert all(not r["extra"]["marked"] for k, r in good.items() if not k.startswith("_"))
