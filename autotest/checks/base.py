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

MAX_DETAILS = 25  # raporda listelenecek en fazla bulgu


@dataclass
class Param:
    name: str
    label: str
    placeholder: str = ""
    required: bool = False
    max_length: int = 200


@dataclass
class CheckResult:
    outcome: str
    summary: str
    details: list[str] = field(default_factory=list)
    screenshot: str = ""  # rapor klasörüne göre göreli yol

    def details_text(self) -> str:
        shown = self.details[:MAX_DETAILS]
        extra = len(self.details) - len(shown)
        lines = [f"• {d}" for d in shown]
        if extra > 0:
            lines.append(f"… ve {extra} bulgu daha")
        return "\n".join(lines)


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


@dataclass
class CheckDef:
    id: str
    title: str
    category: str
    description: str
    func: Callable[[CheckContext], CheckResult]
    params: list[Param] = field(default_factory=list)
    needs_page: bool = True  # ana sayfa yüklenemezse atlanır

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "title": self.title,
            "category": self.category,
            "description": self.description,
            "params": [p.__dict__ for p in self.params],
        }


REGISTRY: dict[str, CheckDef] = {}


def check(id: str, title: str, category: str, description: str, params: list[Param] | None = None,
          needs_page: bool = True):
    def deco(func: Callable[[CheckContext], CheckResult]):
        if id in REGISTRY:
            raise ValueError(f"Aynı kimlikle iki kontrol: {id}")
        REGISTRY[id] = CheckDef(id, title, category, description, func, params or [], needs_page)
        return func

    return deco
