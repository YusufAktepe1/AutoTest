"""AutoTest pytest eklentisi.

- Komut satırı seçeneklerini tanımlar (hedef URL, tarayıcı, rapor klasörü).
- Hedef URL verilmezse demo uygulamayı yerelde ayağa kaldırır.
- Playwright tarayıcı/sayfa fixture'larını sağlar.
- Her testin sonunda ekran görüntüsü alır ve sonucu kaydeder.
- Oturum bitince results.json ve HTML raporu üretir.
"""
from __future__ import annotations

import json
import re
import socket
import threading
import time
import urllib.request
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path

import pytest
from playwright.sync_api import Browser, Page, sync_playwright

from autotest.fsutil import atomic_write_text
from autotest.report import readable, strip_ansi, write_reports

_RESULTS_KEY = pytest.StashKey[list]()
_STARTED_KEY = pytest.StashKey[float]()


@dataclass
class TestResult:
    __test__ = False  # pytest bunu test sınıfı sanmasın

    nodeid: str
    name: str
    module: str
    outcome: str  # passed | failed | skipped | error
    duration: float
    error: str = ""
    screenshot: str = ""  # rapor klasörüne göre göreli yol
    url: str = ""
    extra: dict = field(default_factory=dict)


# --------------------------------------------------------------------- seçenekler
def pytest_addoption(parser: pytest.Parser) -> None:
    g = parser.getgroup("autotest")
    g.addoption("--target-url", default=None,
                help="Test edilecek uygulamanın adresi. Verilmezse demo uygulama yerelde başlatılır.")
    g.addoption("--browser-name", default="chromium", choices=["chromium", "firefox", "webkit"],
                help="Kullanılacak tarayıcı (varsayılan: chromium).")
    g.addoption("--headed", action="store_true", help="Tarayıcıyı görünür modda çalıştır.")
    g.addoption("--report-dir", default="reports", help="Rapor ve ekran görüntülerinin klasörü.")


def pytest_configure(config: pytest.Config) -> None:
    if config.option.collectonly:  # yalnızca listeleme: rapor üretme, klasöre dokunma
        return
    config.stash[_RESULTS_KEY] = []
    config.stash[_STARTED_KEY] = time.time()
    report_dir = Path(config.getoption("--report-dir"))
    (report_dir / "screenshots").mkdir(parents=True, exist_ok=True)
    for old in (report_dir / "screenshots").glob("*.png"):
        old.unlink()


# --------------------------------------------------------------------- demo uygulama
def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _start_demo_app() -> tuple[str, object]:
    import uvicorn

    from demo_app.app import app

    port = _free_port()
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    url = f"http://127.0.0.1:{port}"
    deadline = time.time() + 15
    while time.time() < deadline:
        try:
            urllib.request.urlopen(url, timeout=1)
            return url, server
        except OSError:
            time.sleep(0.1)
    raise RuntimeError("Demo uygulama 15 saniye içinde başlamadı.")


@pytest.fixture(scope="session")
def base_url(pytestconfig: pytest.Config):
    target = pytestconfig.getoption("--target-url")
    if target:
        yield target.rstrip("/")
        return
    url, server = _start_demo_app()
    yield url
    server.should_exit = True


# --------------------------------------------------------------------- playwright
@pytest.fixture(scope="session")
def browser(pytestconfig: pytest.Config):
    with sync_playwright() as pw:
        launcher = getattr(pw, pytestconfig.getoption("--browser-name"))
        b = launcher.launch(headless=not pytestconfig.getoption("--headed"))
        yield b
        b.close()


@pytest.fixture
def page(browser: Browser, base_url: str):
    context = browser.new_context(base_url=base_url, viewport={"width": 1280, "height": 800}, locale="tr-TR")
    context.set_default_timeout(5000)
    pg = context.new_page()
    yield pg
    context.close()


# --------------------------------------------------------------------- sonuç toplama
def _safe_name(nodeid: str) -> str:
    return re.sub(r"[^A-Za-z0-9_.-]+", "_", nodeid).strip("_")[:150]


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item: pytest.Item, call: pytest.CallInfo):
    outcome = yield
    rep: pytest.TestReport = outcome.get_result()

    # Kurulum hatası ya da testin kendisi -> kaydet. Başarılı kurulum/teardown atlanır.
    if rep.when == "setup" and not (rep.failed or rep.skipped):
        return
    if rep.when == "teardown" and not rep.failed:
        return

    config = item.config
    report_dir = Path(config.getoption("--report-dir"))
    screenshot, url = "", ""
    pg: Page | None = item.funcargs.get("page") if hasattr(item, "funcargs") else None
    if pg is not None and rep.when == "call":
        rel = Path("screenshots") / f"{_safe_name(item.nodeid)}.png"
        try:
            pg.screenshot(path=str(report_dir / rel), full_page=True)
            screenshot = rel.as_posix()
            url = pg.url
        except Exception:  # sayfa kapanmış olabilir; raporu engellemesin
            pass

    if rep.skipped:
        status = "skipped"
    elif rep.failed:
        status = "failed" if rep.when == "call" else "error"
    else:
        status = "passed"

    error = ""
    if rep.failed:
        error = strip_ansi(str(rep.longrepr))
    elif rep.skipped and isinstance(rep.longrepr, tuple):
        error = rep.longrepr[2]

    config.stash[_RESULTS_KEY].append(TestResult(
        nodeid=item.nodeid,
        name=readable(item.name),
        module=item.nodeid.split("::")[0],
        outcome=status,
        duration=round(rep.duration, 3),
        error=error,
        screenshot=screenshot,
        url=url,
    ))
    _write_progress(config, report_dir)


def _write_progress(config: pytest.Config, report_dir: Path) -> None:
    """Her test bittikçe ara sonuçları yaz; arayüz canlı ilerlemeyi buradan okur."""
    data = {"meta": {"partial": True}, "results": [asdict(r) for r in config.stash[_RESULTS_KEY]]}
    try:
        atomic_write_text(report_dir / "results.json", json.dumps(data, ensure_ascii=False))
    except OSError:
        pass  # ara ilerleme yazılamadıysa testleri durdurma; son rapor oturum sonunda yazılır


def pytest_sessionfinish(session: pytest.Session, exitstatus: int) -> None:
    config = session.config
    if not hasattr(config, "stash") or _RESULTS_KEY not in config.stash:
        return
    results = [asdict(r) for r in config.stash[_RESULTS_KEY]]
    meta = {
        "started_at": datetime.fromtimestamp(config.stash[_STARTED_KEY]).isoformat(timespec="seconds"),
        "duration": round(time.time() - config.stash[_STARTED_KEY], 2),
        "browser": config.getoption("--browser-name"),
        "target": config.getoption("--target-url") or "demo uygulama (yerel)",
    }
    path = write_reports(Path(config.getoption("--report-dir")), results, meta)
    tr = config.pluginmanager.get_plugin("terminalreporter")
    if tr:
        tr.write_line(f"AutoTest raporu: {path.resolve()}")
