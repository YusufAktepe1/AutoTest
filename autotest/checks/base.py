"""Kontrol kataloğunun temel tipleri ve kayıt sistemi.

Yeni bir kontrol eklemek için bir fonksiyonu `@check(...)` ile işaretleyin.
Fonksiyon bir `CheckContext` alır ve `CheckResult` döndürür.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable

from playwright.sync_api import Browser, Page, Response

# Bir kontrolün sonucu: passed | warning | failed | skipped | error
PASSED, WARNING, FAILED, SKIPPED, ERROR = "passed", "warning", "failed", "skipped", "error"

# Tek bir bulgunun önemi. "ok" = iyi durumda olan şey (kullanıcıya neyin doğru olduğunu da gösterir).
OK, INFO, WARN, ERR = "ok", "info", "warning", "error"
LEVEL_ORDER = [OK, INFO, WARN, ERR]

# Puanlama: her kontrol 100'den başlar; hata ve uyarılar puan düşürür.
ERROR_PENALTY = 30
WARNING_PENALTY = 10

MAX_DETAILS = 25  # düz metin çıktısında listelenecek en fazla bulgu


@dataclass
class Param:
    name: str
    label: str
    placeholder: str = ""
    required: bool = False
    max_length: int = 200


@dataclass
class Finding:
    """Kullanıcıya gösterilen tek bir bulgu; teknik bilgisi olmayan biri de anlayabilmeli."""

    level: str  # ok | info | warning | error
    title: str  # ne bulundu (kısa, sade)
    detail: str = ""  # kanıt: gerçek değer, adres, öğe
    why: str = ""  # neden önemli
    fix: str = ""  # nasıl düzeltilir
    page: str = ""  # çok sayfalı taramada bulgunun bulunduğu sayfa (yol)
    targets: list[str] = field(default_factory=list)  # sorunlu öğelerin CSS seçicileri (işaretleme için)
    marker: int = 0  # işaretli ekran görüntüsündeki numara (0: işaret yok)


@dataclass
class CheckResult:
    summary: str
    findings: list[Finding] = field(default_factory=list)
    screenshot: str = ""  # rapor klasörüne göre göreli yol
    forced_outcome: str | None = None  # skipped / error gibi bulgudan türemeyen sonuçlar için
    marked: str = ""  # sorunlu öğelerin numaralı çerçeveyle işaretlendiği ekran görüntüsü

    @property
    def outcome(self) -> str:
        if self.forced_outcome:
            return self.forced_outcome
        worst = max((f.level for f in self.findings), key=LEVEL_ORDER.index, default=OK)
        return {ERR: FAILED, WARN: WARNING}.get(worst, PASSED)

    @property
    def score(self) -> int | None:
        if self.forced_outcome in (SKIPPED, ERROR):
            return None
        errors = sum(f.level == ERR for f in self.findings)
        warnings = sum(f.level == WARN for f in self.findings)
        return max(0, 100 - errors * ERROR_PENALTY - warnings * WARNING_PENALTY)

    def details_text(self) -> str:
        """Komut satırı ve eski istemciler için düz metin; sorunlar önce."""
        icons = {ERR: "✗", WARN: "!", INFO: "i", OK: "✓"}
        ordered = sorted(self.findings, key=lambda f: -LEVEL_ORDER.index(f.level))
        shown = ordered[:MAX_DETAILS]
        lines = [f"{icons[f.level]} {f.title}" + (f" — {f.detail}" if f.detail else "") for f in shown]
        if len(ordered) > len(shown):
            lines.append(f"… ve {len(ordered) - len(shown)} bulgu daha")
        return "\n".join(lines)


def skipped(reason: str) -> CheckResult:
    return CheckResult(reason, forced_outcome=SKIPPED)


@dataclass
class CheckContext:
    """Kontrollerin paylaştığı durum. Ana sayfa bir kez yüklenir, kontroller onu kullanır."""

    url: str
    browser: Browser
    page: Page | None
    response: Response | None
    load_error: str | None
    load_seconds: float | None
    console_errors: list[str]
    page_errors: list[str]
    failed_resources: list[str]
    report_dir: str
    params: dict[str, str]
    request_delay: float = 0.15  # hedef siteye art arda istekler arasındaki bekleme (sn)
    cache: dict = field(default_factory=dict)  # bu sayfadaki kontrollerin paylaştığı ölçümler (ör. SEO sayfa verisi)
    site: dict = field(default_factory=dict)  # çok sayfalı taramada tüm sayfaların paylaştığı durum
    slug: str = ""  # ekran görüntüsü adlarının öneki (çok sayfalı taramada sayfa numarası)


@dataclass
class CheckDef:
    id: str
    title: str
    category: str
    description: str
    func: Callable[[CheckContext], CheckResult]
    params: list[Param] = field(default_factory=list)
    needs_page: bool = True  # ana sayfa yüklenemezse atlanır
    scope: str = "page"  # page: her sayfada çalışır; site: taramada yalnızca başlangıç sayfasında bir kez

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "title": self.title,
            "category": self.category,
            "description": self.description,
            "params": [p.__dict__ for p in self.params],
            "scope": self.scope,
        }


REGISTRY: dict[str, CheckDef] = {}


def check(id: str, title: str, category: str, description: str, params: list[Param] | None = None,
          needs_page: bool = True, scope: str = "page"):
    def deco(func: Callable[[CheckContext], CheckResult]):
        if id in REGISTRY:
            raise ValueError(f"Aynı kimlikle iki kontrol: {id}")
        REGISTRY[id] = CheckDef(id, title, category, description, func, params or [], needs_page, scope)
        return func

    return deco
