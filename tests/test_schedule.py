"""Zamanlanmış kontrollerin testleri. Windows Görev Zamanlayıcı (schtasks) taklit edilir;
testler bilgisayarda gerçek bir görev oluşturmaz."""
import subprocess

import pytest
from fastapi.testclient import TestClient

import autotest.schedule as schedule
from autotest.runs import RunManager
from autotest.schedule import ScheduleStore, SchedulerUnavailable, run_now
from autotest.server import create_app


@pytest.fixture
def calls(monkeypatch):
    recorded: list[list[str]] = []

    def fake(args):
        recorded.append(args)
        return subprocess.CompletedProcess(args, 0, "BAŞARILI", "")

    monkeypatch.setattr(schedule, "_schtasks", fake)
    return recorded


SETTINGS = {"name": "Sabah kontrolü", "url": "http://127.0.0.1:9/", "checks": ["page_load"], "params": {},
            "browser": "chromium", "max_pages": 1, "frequency": "weekly", "time": "09:30", "weekday": "MON",
            "pdf": True}


def test_gorev_olusturma_ve_silme(tmp_path, calls):
    store = ScheduleStore(tmp_path / "schedules", tmp_path)
    s = store.create(SETTINGS)
    assert s["description"] == "Her Pazartesi 09:30"
    args = calls[0]
    assert args[:4] == ["/Create", "/F", "/TN", f"AutoTest\\{s['id']}"]
    assert args[args.index("/SC") + 1] == "WEEKLY" and args[args.index("/D") + 1] == "MON"
    assert args[args.index("/ST") + 1] == "09:30"
    bat = (tmp_path / "schedules" / f"{s['id']}.bat").read_text(encoding="utf-8")
    assert f"-m autotest.schedule run {s['id']}" in bat and "chcp 65001" in bat
    assert [x["id"] for x in store.list()] == [s["id"]]

    store.delete(s["id"])
    assert calls[1] == ["/Delete", "/F", "/TN", f"AutoTest\\{s['id']}"]
    assert store.list() == [] and not list((tmp_path / "schedules").iterdir())


def test_gorev_olusturulamazsa_dosya_kalmaz(tmp_path, monkeypatch):
    monkeypatch.setattr(schedule, "_schtasks", lambda args: subprocess.CompletedProcess(args, 1, "", "Erişim engellendi"))
    store = ScheduleStore(tmp_path / "schedules", tmp_path)
    with pytest.raises(SchedulerUnavailable, match="Erişim engellendi"):
        store.create(SETTINGS)
    assert not list((tmp_path / "schedules").iterdir())


@pytest.mark.parametrize("bad", [{"time": "25:00"}, {"frequency": "monthly"}, {"weekday": "XYZ"}])
def test_gecersiz_zamanlama(tmp_path, calls, bad):
    with pytest.raises(ValueError):
        ScheduleStore(tmp_path / "s", tmp_path).create({**SETTINGS, **bad})
    assert calls == []


def test_zamanlanmis_kontrol_calisir_ve_gecmise_yazilir(tmp_path, calls, base_url, pytestconfig):
    store = ScheduleStore(tmp_path / "schedules", tmp_path)
    s = store.create({**SETTINGS, "url": f"{base_url}/contact", "pdf": False,
                      "browser": pytestconfig.getoption("--browser-name")})
    manager = RunManager(tmp_path / "runs", mark_interrupted=False)
    meta = run_now(store, manager, s["id"])  # görev zamanlayıcının yaptığı gibi: bitene kadar bekler
    assert meta["status"] == "passed" and meta["kind"] == "site"
    assert store.get(s["id"])["last_run_id"] == meta["id"]
    assert (tmp_path / "runs" / meta["id"] / "index.html").exists()


def test_zamanlama_api(tmp_path, calls):
    client = TestClient(create_app(tmp_path / "runs"))
    body = {**SETTINGS, "frequency": "daily"}
    created = client.post("/api/schedules", json=body)
    assert created.status_code == 201, created.text
    sid = created.json()["id"]
    assert calls[0][calls[0].index("/SC") + 1] == "DAILY"
    listed = client.get("/api/schedules").json()
    assert listed["schedules"][0]["description"] == "Her gün 09:30"
    assert client.post("/api/schedules", json={**body, "time": "9:30"}).status_code == 422
    assert client.post("/api/schedules", json={**body, "name": ""}).status_code == 422
    assert client.delete(f"/api/schedules/{sid}").status_code == 204
    assert client.delete(f"/api/schedules/{sid}").status_code == 404
