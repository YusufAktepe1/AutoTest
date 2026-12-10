"""Rapor üreticisinin birim testleri (tarayıcı gerektirmez)."""
import json

import pytest

from autotest.report import readable, render_html, strip_ansi, write_reports

META = {"started_at": "2026-12-10T10:00:00", "duration": 1.5, "browser": "chromium", "target": "demo"}


def result(outcome: str, name: str = "t", error: str = "") -> dict:
    return {"nodeid": f"tests/x.py::{name}", "name": name, "module": "tests/x.py", "outcome": outcome,
            "duration": 0.1, "error": error, "screenshot": "", "url": "", "extra": {}}


def test_ozet_sayilari_ve_basarisizlar_once():
    out = render_html([result("passed", "a"), result("failed", "b", "AssertionError")], META)
    assert "%50" in out
    assert out.index(">b<") < out.index(">a<")


def test_html_kacislari_yapilir():
    out = render_html([result("failed", "<script>x</script>", "<b>")], META)
    assert "<script>x</script>" not in out
    assert "&lt;script&gt;" in out


def test_bos_sonuc_listesi_hata_vermez():
    assert "AutoTest Raporu" in render_html([], META)


def test_turkce_kacislar_okunur_hale_gelir():
    assert readable("test_x[/-Giri\\u015f]") == "test_x[/-Giriş]"
    assert readable("test_x[duz]") == "test_x[duz]"


@pytest.mark.parametrize("value", ["giriş"])
def test_kacisli_parametre(value):
    """API testleri, Türkçe karakterli parametre kimliğiyle seçilebildiğini bu testle doğrular."""
    assert value == "giriş"


def test_renk_kodlari_temizlenir():
    assert strip_ansi("\x1b[31mHata\x1b[39;49m: x\x1b[0m") == "Hata: x"


def test_dosyalar_yazilir(tmp_path):
    path = write_reports(tmp_path, [result("passed")], META)
    assert path.exists()
    data = json.loads((tmp_path / "results.json").read_text(encoding="utf-8"))
    assert data["results"][0]["outcome"] == "passed"
