"""Kodsuz senaryoların testleri: doğrulama, saklama ve demo uygulamada uçtan uca çalıştırma."""
import json
import subprocess
import sys

import pytest

from autotest.scenarios import ScenarioStore, describe, validate
from demo_app.seed import DEMO_EMAIL, DEMO_PASSWORD


def scenario(base_url: str, *steps: dict) -> dict:
    return {"name": "Demo giriş", "start_url": f"{base_url}/", "steps": list(steps)}


def run(tmp_path, data: dict, browser: str) -> list[dict]:
    path = tmp_path / "s.json"
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    proc = subprocess.run(
        [sys.executable, "-m", "autotest.scenarios", f"--file={path}", "--report-dir", str(tmp_path / "out"),
         "--browser-name", browser],
        capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=180,
    )
    out = json.loads((tmp_path / "out" / "results.json").read_text(encoding="utf-8"))["results"]
    return out if out else pytest.fail(proc.stdout + proc.stderr)


@pytest.fixture(scope="session")
def browser_name(pytestconfig) -> str:
    return pytestconfig.getoption("--browser-name")


def test_giris_senaryosu_basarili(base_url, tmp_path, browser_name):
    results = run(tmp_path, scenario(
        base_url,
        {"action": "fill", "target": "E-posta", "value": DEMO_EMAIL},
        {"action": "fill", "target": "Parola", "value": DEMO_PASSWORD, "secret": True},
        {"action": "click", "target": "Giriş"},
        {"action": "expect_url", "value": "/dashboard"},
        {"action": "expect_text", "value": "Hoş geldin"},
        {"action": "expect_no_text", "value": "parola hatalı"},
        {"action": "expect_title", "value": "Panel"},
        {"action": "click", "target": "Çıkış"},
        {"action": "expect_visible", "target": "Giriş"},
    ), browser_name)
    assert [r["outcome"] for r in results] == ["passed"] * 10, [r["error"] for r in results]
    assert all(r["screenshot"] for r in results)
    names = " ".join(r["name"] for r in results)
    assert DEMO_PASSWORD not in names and "••••••" in names  # gizli değer raporda görünmez
    html = (tmp_path / "out" / "index.html").read_text(encoding="utf-8")
    assert DEMO_PASSWORD not in html


def test_basarisiz_adim_anlasilir_hata_verir_ve_kalanlar_atlanir(base_url, tmp_path, browser_name):
    results = run(tmp_path, scenario(
        base_url,
        {"action": "fill", "target": "E-posta", "value": DEMO_EMAIL},
        {"action": "fill", "target": "Parola", "value": "yanlis-parola", "secret": True},
        {"action": "click", "target": "Giriş"},
        {"action": "expect_text", "value": "Hoş geldin"},
        {"action": "click", "target": "Çıkış"},
    ), browser_name)
    assert [r["outcome"] for r in results] == ["passed", "passed", "passed", "passed", "failed", "skipped"]
    assert "\"Hoş geldin\" yazısı sayfada görünmedi" in results[4]["error"]


def test_bulunamayan_oge(base_url, tmp_path, browser_name):
    results = run(tmp_path, scenario(base_url, {"action": "click", "target": "Böyle bir düğme yok"}), browser_name)
    assert results[1]["outcome"] == "failed"
    assert "bulunamadı" in results[1]["error"] and "CSS seçici" in results[1]["error"]


def test_css_secici_ve_listeden_sec(base_url, tmp_path, browser_name):
    results = run(tmp_path, scenario(
        base_url,
        {"action": "goto", "target": "/contact"},
        {"action": "fill", "target": "#name", "value": "Ayşe"},
        {"action": "fill", "target": "E-posta", "value": "ayse@ornek.test"},
        {"action": "fill", "target": "textarea[name=message]", "value": "Bu bir deneme mesajıdır."},
        {"action": "click", "target": "Gönder"},
        {"action": "expect_text", "value": "Mesajın alındı, Ayşe"},
    ), browser_name)
    assert [r["outcome"] for r in results] == ["passed"] * 7, [r["error"] for r in results]


@pytest.mark.parametrize(
    ("data", "message"),
    [
        ({"name": "", "start_url": "http://a.com", "steps": [{"action": "wait", "value": "1"}]}, "Senaryo adı"),
        ({"name": "x", "start_url": "file:///C:/", "steps": [{"action": "wait", "value": "1"}]}, "http://"),
        ({"name": "x", "start_url": "http://a.com", "steps": []}, "adım olmalı"),
        ({"name": "x", "start_url": "http://a.com", "steps": [{"action": "sil"}]}, "bilinmeyen işlem"),
        ({"name": "x", "start_url": "http://a.com", "steps": [{"action": "click"}]}, "boş olamaz"),
        ({"name": "x", "start_url": "http://a.com", "steps": [{"action": "wait", "value": "60"}]}, "10 saniye"),
        ({"name": "x", "start_url": "http://a.com", "steps": [{"action": "press", "value": "F12"}]}, "tuş"),
        ({"name": "x", "start_url": "http://a.com", "steps": [{"action": "goto", "target": "javascript:alert(1)"}]},
         "http://"),
    ],
)
def test_gecersiz_senaryo_reddedilir(data, message):
    with pytest.raises(ValueError, match=message):
        validate(data)


def test_gizli_deger_yalnizca_yaz_adiminda():
    s = validate({"name": "x", "start_url": "http://a.com",
                  "steps": [{"action": "expect_text", "value": "a", "secret": True}]})
    assert s["steps"][0]["secret"] is False
    assert describe({"action": "fill", "target": "Parola", "value": "gizli", "secret": True}) == \
        "\"Parola\" alanına \"••••••\" yaz"


def test_senaryo_saklama(tmp_path):
    store = ScenarioStore(tmp_path)
    s = store.save({"name": "A", "start_url": "http://a.com", "steps": [{"action": "wait", "value": "1"}]})
    assert store.get(s["id"])["name"] == "A"
    store.save({**s, "name": "B"}, s["id"])
    assert [x["name"] for x in store.list()] == ["B"]
    store.delete(s["id"])
    assert store.list() == []
    with pytest.raises(KeyError):
        store.get("../../etc")
