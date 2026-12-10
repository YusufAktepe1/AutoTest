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


def test_tum_kontroller_kayitli():
    assert set(REGISTRY) == {"page_load", "console_errors", "broken_links", "accessibility",
                             "seo", "mobile", "security", "text_present"}
    for c in REGISTRY.values():
        assert c.title and c.description and c.category


def test_saglam_sayfa_temiz_cikar(good):
    assert outcomes(good) == {
        "page_load": "passed",
        "console_errors": "passed",
        "broken_links": "passed",
        "accessibility": "passed",
        "seo": "passed",
        "mobile": "passed",
        "security": "warning",  # yerel demo HTTPS kullanmıyor; yerel adreste bu uyarıdır, hata değil
        "text_present": "passed",
    }, good["_log"]
    assert good["_exit"] == 0
    assert good["page_load"]["screenshot"] and good["mobile"]["screenshot"]


def test_hatali_sayfadaki_sorunlar_yakalanir(bad):
    assert outcomes(bad) == {
        "page_load": "passed",
        "console_errors": "failed",
        "broken_links": "failed",
        "accessibility": "failed",
        "seo": "warning",
        "mobile": "failed",
        "security": "warning",
        "text_present": "failed",
    }, bad["_log"]
    assert bad["_exit"] == 1


@pytest.mark.parametrize(
    ("check_id", "expected"),
    [
        ("console_errors", ["2 konsol hatası", "Örnek konsol hatası", "undefinedFunction"]),
        ("broken_links", ["/olmayan-sayfa → HTTP 404", "/yok.png"]),
        ("accessibility", ["lang", "Alt metni olmayan görsel", "Etiketi (label) olmayan form alanı",
                           "Erişilebilir adı olmayan düğme", "Erişilebilir adı olmayan bağlantı", "h2 → h4"]),
        ("seo", ["Başlık uzunluğu 1", "meta description", "H1", "Viewport"]),
        ("mobile", ["yana taşıyor", "div"]),
        ("security", ["HTTPS", "Content-Security-Policy"]),
    ],
)
def test_bulgular_ayrintida_gorunur(bad, check_id, expected):
    text = bad[check_id]["extra"]["summary"] + "\n" + bad[check_id]["error"]
    for fragment in expected:
        assert fragment in text, f"{check_id}: '{fragment}' bulunamadı:\n{text}"


def test_calisan_baglanti_kirik_sayilmaz(bad):
    assert "/contact" not in bad["broken_links"]["error"]


def test_acilamayan_sayfa(tmp_path, browser_name):
    results = run_cli("http://127.0.0.1:9/", tmp_path, browser_name, "--checks", "page_load,seo,mobile")
    assert outcomes(results) == {"page_load": "failed", "seo": "skipped", "mobile": "skipped"}
    assert (tmp_path / "index.html").exists()


def test_bilinmeyen_kontrol_reddedilir(tmp_path):
    proc = subprocess.run(
        [sys.executable, "-m", "autotest.checks", "--url=http://127.0.0.1:9", "--checks", "yok_boyle",
         "--report-dir", str(tmp_path)],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    assert proc.returncode == 2
    assert "Bilinmeyen kontrol" in proc.stderr
