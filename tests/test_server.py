"""Kontrol API'sinin testleri (tarayıcı gerektirmez)."""
import time

import pytest
from fastapi.testclient import TestClient

from autotest.server import create_app

REPORT_TEST = "tests/test_report.py::test_bos_sonuc_listesi_hata_vermez"
# Türkçe karakterli parametre kimliği: pytest bunu "ş" kaçışıyla yazar
UNICODE_PARAM_TEST = "tests/test_report.py::test_kacisli_parametre[giri\\u015f]"


@pytest.fixture(scope="module")
def client(tmp_path_factory):
    app = create_app(tmp_path_factory.mktemp("runs"))
    with TestClient(app) as c:
        yield c


def wait_for(client: TestClient, run_id: str, timeout: float = 60) -> dict:
    deadline = time.time() + timeout
    while time.time() < deadline:
        run = client.get(f"/api/runs/{run_id}").json()
        if run["status"] != "running":
            return run
        time.sleep(0.3)
    raise AssertionError("Çalıştırma zamanında bitmedi")


def test_testler_listelenir(client):
    tests = client.get("/api/tests").json()["tests"]
    ids = {t["id"] for t in tests}
    assert REPORT_TEST in ids
    assert any(t["module"] == "tests/test_login.py" for t in tests)
    item = next(t for t in tests if t["id"] == UNICODE_PARAM_TEST)
    assert item["name"] == "test_kacisli_parametre[giriş]"


def test_turkce_parametreli_test_calistirilabilir(client):
    run_id = client.post("/api/runs", json={"tests": [UNICODE_PARAM_TEST]}).json()["id"]
    run = wait_for(client, run_id)
    assert run["status"] == "passed", run["log"]
    assert run["summary"] == {"total": 1, "passed": 1}


@pytest.mark.parametrize(
    "body",
    [
        {"tests": ["tests/yok.py::test_yok"]},
        {"tests": ["--help"]},
        {"browser": "netscape"},
        {"target_url": "file:///C:/Windows"},
        {"target_url": "javascript:alert(1)"},
    ],
    ids=["bilinmeyen-test", "secenek-enjeksiyonu", "gecersiz-tarayici", "file-url", "javascript-url"],
)
def test_gecersiz_istek_reddedilir(client, body):
    assert client.post("/api/runs", json=body).status_code in (400, 422)


def test_gecersiz_run_id_404(client):
    assert client.get("/api/runs/..%2F..%2Fetc").status_code == 404
    assert client.get("/api/runs/20260101-000000-zzzz").status_code == 404


def test_calistirma_baslatilir_ve_sonuclanir(client):
    resp = client.post("/api/runs", json={"tests": [REPORT_TEST]})
    assert resp.status_code == 201
    run_id = resp.json()["id"]

    run = wait_for(client, run_id)
    assert run["status"] == "passed", run["log"]
    assert run["summary"] == {"total": 1, "passed": 1}
    assert [r["nodeid"] for r in run["results"]] == [REPORT_TEST]
    assert client.get(f"/runs/{run_id}/index.html").status_code == 200

    listed = client.get("/api/runs").json()
    assert listed["active"] is None
    assert listed["runs"][0]["id"] == run_id
