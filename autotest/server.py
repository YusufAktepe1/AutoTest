"""AutoTest kontrol sunucusu: React arayüzünün kullandığı API.

Çalıştırma:
    python -m autotest.server            # http://127.0.0.1:8000

Sunucu bilgisayarda test kodu çalıştırdığı için yalnızca 127.0.0.1'e bağlanır.
"""
from __future__ import annotations

import json
import os
import socket
import subprocess
import threading
import urllib.request
import webbrowser
from pathlib import Path
from urllib.parse import urlparse

from fastapi import Body, FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, field_validator

from autotest.checks import REGISTRY as CHECKS
from autotest.report import readable
from autotest.runs import BROWSERS, PROJECT_ROOT, AlreadyRunning, RunManager, collect_tests
from autotest.scenarios import ACTIONS, KEYS, MAX_STEPS, ScenarioStore
from autotest.schedule import FREQUENCIES, WEEKDAYS, ScheduleStore, SchedulerUnavailable, run_now

WEB_DIST = PROJECT_ROOT / "web" / "dist"


def _validate_browser(v: str) -> str:
    if v not in BROWSERS:
        raise ValueError(f"Tarayıcı şunlardan biri olmalı: {', '.join(BROWSERS)}")
    return v


def _validate_url(v: str | None) -> str | None:
    """Boşsa None; değilse yalnızca http/https adreslerini kabul eder (file://, javascript: vb. reddedilir)."""
    if v is None or not v.strip():
        return None
    u = urlparse(v.strip())
    if u.scheme not in ("http", "https") or not u.netloc:
        raise ValueError("Adres http:// veya https:// ile başlamalı.")
    return v.strip()


class RunRequest(BaseModel):
    tests: list[str] = Field(default_factory=list, description="Boşsa tüm testler")
    browser: str = "chromium"
    target_url: str | None = None
    headed: bool = False

    @field_validator("browser")
    @classmethod
    def _browser(cls, v: str) -> str:
        return _validate_browser(v)

    @field_validator("target_url")
    @classmethod
    def _url(cls, v: str | None) -> str | None:
        return _validate_url(v)


class SiteRunRequest(BaseModel):
    url: str
    checks: list[str] = Field(min_length=1)
    params: dict[str, dict[str, str]] = Field(default_factory=dict)
    browser: str = "chromium"
    headed: bool = False
    max_pages: int = Field(default=1, ge=1, le=50)

    @field_validator("browser")
    @classmethod
    def _browser(cls, v: str) -> str:
        return _validate_browser(v)

    @field_validator("url")
    @classmethod
    def _url(cls, v: str) -> str:
        url = _validate_url(v)
        if not url:
            raise ValueError("Kontrol edilecek adres zorunludur.")
        return url

    @field_validator("checks")
    @classmethod
    def _checks(cls, v: list[str]) -> list[str]:
        unknown = [c for c in v if c not in CHECKS]
        if unknown:
            raise ValueError(f"Bilinmeyen kontrol: {', '.join(unknown)}")
        return list(dict.fromkeys(v))  # sırayı koruyarak tekrarları at

    @field_validator("params")
    @classmethod
    def _params(cls, v: dict[str, dict[str, str]]) -> dict[str, dict[str, str]]:
        for cid, values in v.items():
            if cid not in CHECKS:
                raise ValueError(f"Bilinmeyen kontrol parametresi: {cid}")
            allowed = {p.name: p for p in CHECKS[cid].params}
            for name, value in values.items():
                if name not in allowed:
                    raise ValueError(f"{cid} için bilinmeyen parametre: {name}")
                if len(value) > allowed[name].max_length:
                    raise ValueError(f"{allowed[name].label} en fazla {allowed[name].max_length} karakter olabilir.")
        return v


class ScheduleRequest(SiteRunRequest):
    name: str = Field(min_length=1, max_length=80)
    frequency: str = "daily"
    time: str = Field(default="09:00", pattern=r"^([01]\d|2[0-3]):[0-5]\d$")
    weekday: str = "MON"
    pdf: bool = False

    @field_validator("frequency")
    @classmethod
    def _freq(cls, v: str) -> str:
        if v not in FREQUENCIES:
            raise ValueError("Sıklık \"daily\" ya da \"weekly\" olmalı.")
        return v

    @field_validator("weekday")
    @classmethod
    def _day(cls, v: str) -> str:
        if v not in WEEKDAYS:
            raise ValueError("Geçersiz gün.")
        return v


class ScenarioRunRequest(BaseModel):
    browser: str = "chromium"
    headed: bool = False

    @field_validator("browser")
    @classmethod
    def _browser(cls, v: str) -> str:
        return _validate_browser(v)


def create_app(runs_dir: Path | None = None) -> FastAPI:
    runs_dir = runs_dir or Path(os.environ.get("AUTOTEST_RUNS_DIR", PROJECT_ROOT / "runs"))
    manager = RunManager(runs_dir)
    app = FastAPI(title="AutoTest API", version="0.3.0")
    app.state.manager = manager
    store = ScenarioStore(runs_dir.parent / "scenarios")
    schedules = ScheduleStore(runs_dir.parent / "schedules", PROJECT_ROOT)
    cache: dict[str, list[str]] = {}

    def tests_cached(refresh: bool = False) -> list[str]:
        if refresh or "tests" not in cache:
            cache["tests"] = collect_tests()
        return cache["tests"]

    @app.get("/api/tests")
    def list_tests(refresh: bool = False):
        try:
            ids = tests_cached(refresh)
        except RuntimeError as exc:
            raise HTTPException(500, str(exc)) from exc
        return {"tests": [{"id": i, "module": i.split("::")[0], "name": readable(i.split("::", 1)[1])} for i in ids]}

    @app.get("/api/checks")
    def list_checks():
        return {"checks": [c.to_dict() for c in CHECKS.values()]}

    @app.post("/api/site-runs", status_code=201)
    def start_site_run(req: SiteRunRequest):
        _check_params(req)
        try:
            return manager.start_checks(req.url, req.checks, req.params, req.browser, req.headed, req.max_pages)
        except AlreadyRunning as exc:
            raise HTTPException(409, f"Zaten bir çalıştırma sürüyor: {exc}") from exc

    # ------------------------------------------------------------ zamanlanmış kontroller
    def _check_params(req: SiteRunRequest) -> None:
        for cid in req.checks:
            for p in CHECKS[cid].params:
                if p.required and not req.params.get(cid, {}).get(p.name, "").strip():
                    raise HTTPException(400, f"\"{CHECKS[cid].title}\" için \"{p.label}\" zorunludur.")

    @app.get("/api/schedules")
    def list_schedules():
        return {"schedules": schedules.list(), "weekdays": WEEKDAYS}

    @app.post("/api/schedules", status_code=201)
    def create_schedule(req: ScheduleRequest):
        _check_params(req)
        try:
            return schedules.create(req.model_dump(exclude={"headed"}))
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from exc
        except SchedulerUnavailable as exc:
            raise HTTPException(501, f"Windows görevi oluşturulamadı: {exc}") from exc

    @app.delete("/api/schedules/{sid}", status_code=204)
    def delete_schedule(sid: str):
        try:
            schedules.delete(sid)
        except KeyError as exc:
            raise HTTPException(404, "Zamanlanmış kontrol bulunamadı.") from exc
        except SchedulerUnavailable as exc:
            raise HTTPException(500, f"Windows görevi silinemedi: {exc}") from exc

    @app.post("/api/schedules/{sid}/run", status_code=201)
    def run_schedule_now(sid: str):
        try:
            return run_now(schedules, manager, sid, wait=False)
        except KeyError as exc:
            raise HTTPException(404, "Zamanlanmış kontrol bulunamadı.") from exc
        except AlreadyRunning as exc:
            raise HTTPException(409, f"Zaten bir çalıştırma sürüyor: {exc}") from exc

    # ------------------------------------------------------------ kodsuz senaryolar
    @app.get("/api/scenario-actions")
    def scenario_actions():
        return {
            "actions": [{"id": k, "label": v[0], "target": v[1], "value": v[2], "hint": v[3]} for k, v in ACTIONS.items()],
            "keys": KEYS,
            "max_steps": MAX_STEPS,
        }

    @app.get("/api/scenarios")
    def list_scenarios():
        return {"scenarios": store.list()}

    def _save(body: dict, sid: str | None = None):
        try:
            return store.save(body, sid)
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from exc
        except KeyError as exc:
            raise HTTPException(404, "Senaryo bulunamadı.") from exc

    @app.post("/api/scenarios", status_code=201)
    def create_scenario(body: dict = Body(...)):
        return _save(body)

    @app.put("/api/scenarios/{sid}")
    def update_scenario(sid: str, body: dict = Body(...)):
        return _save(body, sid)

    @app.delete("/api/scenarios/{sid}", status_code=204)
    def delete_scenario(sid: str):
        try:
            store.delete(sid)
        except KeyError as exc:
            raise HTTPException(404, "Senaryo bulunamadı.") from exc

    @app.post("/api/scenarios/{sid}/run", status_code=201)
    def run_scenario(sid: str, req: ScenarioRunRequest):
        try:
            scenario = store.get(sid)
        except KeyError as exc:
            raise HTTPException(404, "Senaryo bulunamadı.") from exc
        try:
            return manager.start_scenario(scenario, req.browser, req.headed)
        except AlreadyRunning as exc:
            raise HTTPException(409, f"Zaten bir çalıştırma sürüyor: {exc}") from exc

    @app.get("/api/runs")
    def list_runs():
        return {"runs": manager.list(), "active": manager.active}

    @app.post("/api/runs", status_code=201)
    def start_run(req: RunRequest):
        known = set(tests_cached())
        unknown = [t for t in req.tests if t not in known]
        if unknown:
            raise HTTPException(400, f"Bilinmeyen test: {', '.join(unknown[:5])}")
        try:
            return manager.start(req.tests, req.browser, req.target_url, req.headed)
        except AlreadyRunning as exc:
            raise HTTPException(409, f"Zaten bir çalıştırma sürüyor: {exc}") from exc

    @app.get("/api/runs/{run_id}")
    def get_run(run_id: str):
        try:
            return manager.get(run_id)
        except KeyError as exc:
            raise HTTPException(404, "Çalıştırma bulunamadı.") from exc

    @app.get("/api/runs/{run_id}/pdf")
    def get_pdf(run_id: str):
        try:
            path = manager.pdf(run_id)
        except KeyError as exc:
            raise HTTPException(404, "Çalıştırma bulunamadı.") from exc
        except FileNotFoundError as exc:
            raise HTTPException(409, str(exc)) from exc
        except (RuntimeError, subprocess.TimeoutExpired) as exc:
            raise HTTPException(500, f"PDF oluşturulamadı: {exc}") from exc
        return FileResponse(path, media_type="application/pdf", filename=f"autotest-{run_id}.pdf")

    # Ekran görüntüleri ve HTML raporlar
    app.mount("/runs", StaticFiles(directory=runs_dir), name="runs")

    # Derlenmiş React arayüzü (npm run build sonrası)
    if WEB_DIST.exists():
        app.mount("/assets", StaticFiles(directory=WEB_DIST / "assets"), name="assets")

        @app.get("/", include_in_schema=False)
        def index():
            return FileResponse(WEB_DIST / "index.html")

    return app


def main() -> None:
    import argparse

    import uvicorn

    parser = argparse.ArgumentParser(description="AutoTest kontrol sunucusu")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--open", action="store_true", help="Sunucu açılınca arayüzü tarayıcıda aç")
    args = parser.parse_args()
    url = f"http://127.0.0.1:{args.port}"

    if _port_in_use(args.port):
        if _is_autotest(url):
            print(f"AutoTest zaten çalışıyor: {url}")
            if args.open:
                webbrowser.open(url)
            return
        raise SystemExit(f"{args.port} portu başka bir program tarafından kullanılıyor. "
                         f"Başka bir port deneyin: --port 8001")

    print(f"AutoTest arayüzü: {url}")
    print("Kapatmak için bu pencerede Ctrl+C'ye basın.")
    if args.open:
        threading.Timer(1.5, webbrowser.open, args=[url]).start()
    uvicorn.run(create_app(), host="127.0.0.1", port=args.port, log_level="warning")


def _port_in_use(port: int) -> bool:
    with socket.socket() as s:
        return s.connect_ex(("127.0.0.1", port)) == 0


def _is_autotest(url: str) -> bool:
    try:
        with urllib.request.urlopen(f"{url}/api/checks", timeout=2) as resp:
            return "checks" in json.loads(resp.read())
    except (OSError, ValueError):
        return False


if __name__ == "__main__":
    main()
