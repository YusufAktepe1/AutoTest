"""Önceki kontrolle karşılaştırmanın birim testleri (tarayıcı gerekmez)."""
from autotest.compare import compare


def result(cid: str, score: int, *findings: tuple[str, str, str]) -> dict:
    return {"name": cid.title(), "extra": {"check_id": cid, "score": score, "findings": [
        {"level": lvl, "title": title, "detail": detail, "why": "", "fix": "", "page": ""}
        for lvl, title, detail in findings]}}


def test_duzelen_ve_yeni_sorunlar():
    before = [result("seo", 40, ("error", "Başlık yok", ""), ("warning", "Açıklama kısa", "50 karakter")),
              result("hiz", 100)]
    after = [result("seo", 90, ("warning", "Açıklama kısa", "58 karakter")),
             result("hiz", 70, ("error", "Sayfa yavaş", "11.2 sn"))]
    c = compare(before, after, "eski", "2026-01-01T10:00:00")
    assert (c["score_before"], c["score_after"]) == (70, 80)
    assert [p["title"] for p in c["fixed"]] == ["Başlık yok"]
    assert [p["title"] for p in c["new"]] == ["Sayfa yavaş"]
    # yalnızca sayısı değişen bulgu ("50" → "58 karakter") aynı sorun sayılır
    assert c["fixed_count"] == 1 and c["new_count"] == 1
    assert {x["check_id"]: (x["before"], x["after"]) for x in c["checks"]} == {"seo": (40, 90), "hiz": (100, 70)}


def test_yalnizca_ortak_kontroller_karsilastirilir():
    before = [result("seo", 100)]
    after = [result("seo", 100), result("guvenlik", 40, ("error", "HTTPS yok", ""))]
    c = compare(before, after)
    assert c["compared_checks"] == 1
    assert c["new_count"] == 0  # önceki kontrolde seçilmemiş bir kontrolün bulguları "yeni" sayılmaz


def test_gorsel_fark(browser, tmp_path):
    from autotest.visual import compare_images  # noqa: PLC0415

    page = browser.new_page(viewport={"width": 200, "height": 100})
    page.set_content("<body style='margin:0;background:#fff'><div style='width:50px;height:50px;background:#000'></div>")
    page.screenshot(path=str(tmp_path / "a.png"))
    page.screenshot(path=str(tmp_path / "a2.png"))
    page.set_content("<body style='margin:0;background:#fff'><div style='width:100px;height:50px;background:#000'></div>")
    page.screenshot(path=str(tmp_path / "b.png"))
    page.close()

    same = compare_images(browser, tmp_path / "a.png", tmp_path / "a2.png", tmp_path / "fark1.png")
    assert same["changed_pct"] == 0 and not same["significant"]
    diff = compare_images(browser, tmp_path / "a.png", tmp_path / "b.png", tmp_path / "fark2.png")
    assert diff["changed_pct"] == 12.5 and diff["significant"]  # 50×50 kutu eklendi: 2500 / 20000 piksel
    assert diff["box"] == [50, 0, 99, 49]
    assert (tmp_path / "fark2.png").read_bytes().startswith(b"\x89PNG")


def test_ayni_saniyede_baslayan_calistirmalar_dogru_siralanir(tmp_path):
    """Kimliğin sonu rastgele: aynı saniyede başlayan ikinci çalıştırma alfabetik olarak önce gelebilir."""
    import json  # noqa: PLC0415

    from autotest.runs import RunManager  # noqa: PLC0415

    url = "http://127.0.0.1:1/"
    for run_id, created in (("20261210-120000-ffff", 1.0), ("20261210-120000-0000", 2.0),
                            ("20261210-120000-8888", 3.0)):
        d = tmp_path / run_id
        d.mkdir()
        (d / "meta.json").write_text(json.dumps({
            "id": run_id, "status": "passed", "started_at": "2026-12-10T12:00:00", "browser": "chromium",
            "target_url": url, "headed": False, "tests": [], "kind": "site", "created": created}),
            encoding="utf-8")
        (d / "results.json").write_text("{}", encoding="utf-8")
    manager = RunManager(tmp_path, mark_interrupted=False)
    assert [m["id"] for m in manager.list()] == ["20261210-120000-8888", "20261210-120000-0000",
                                                  "20261210-120000-ffff"]
    assert manager.previous_site_run(url, "20261210-120000-8888") == "20261210-120000-0000"
    assert manager.previous_site_run(url, "20261210-120000-0000") == "20261210-120000-ffff"
    assert manager.previous_site_run(url, "20261210-120000-ffff") is None
