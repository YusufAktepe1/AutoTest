"""AutoTest kontrol sunucusu: React arayüzünün kullandığı API.

Çalıştırma:
    python -m autotest.server            # http://127.0.0.1:8000

Sunucu bilgisayarda test kodu çalıştırdığı için yalnızca 127.0.0.1'e bağlanır.
"""
from __future__ import annotations

import os
from pathlib import Path
from urllib.parse import urlparse

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, field_validator

from autotest.report import readable
from autotest.runs import BROWSERS, PROJECT_ROOT, AlreadyRunning, RunManager, collect_tests

WEB_DIST = PROJECT_ROOT / "web" / "dist"


class RunRequest(BaseModel):
    tests: list[str] = Field(default_factory=list, description="Boşsa tüm testler")
    browser: str = "chromium"
    target_url: str | None = None
    headed: bool = False

    @field_validator("browser")
    @classmethod
    def _browser(cls, v: str) -> str:
        if v not in BROWSERS:
            raise ValueError(f"Tarayıcı şunlardan biri olmalı: {', '.join(BROWSERS)}")
        return v

    @field_validator("target_url")
    @classmethod
    def _url(cls, v: str | None) -> str | None:
        if v is None or not v.strip():
            return None
        u = urlparse(v.strip())
        if u.scheme not in ("http", "https") or not u.netloc:
            raise ValueError("Hedef adres http:// veya https:// ile başlamalı.")
        return v.strip()


def create_app(runs_dir: Path | None = None) -> FastAPI:
    runs_dir = runs_dir or Path(os.environ.get("AUTOTEST_RUNS_DIR", PROJECT_ROOT / "runs"))
    manager = RunManager(runs_dir)
    app = FastAPI(title="AutoTest API", version="0.2.0")
    app.state.manager = manager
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
    args = parser.parse_args()
    print(f"AutoTest arayüzü: http://127.0.0.1:{args.port}")
    uvicorn.run(create_app(), host="127.0.0.1", port=args.port, log_level="warning")


if __name__ == "__main__":
    main()
