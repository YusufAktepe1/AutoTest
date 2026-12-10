"""İki site kontrolünü karşılaştırır: puan değişimi, düzelen ve yeni çıkan sorunlar.

Yalnızca iki çalıştırmada da bulunan kontroller karşılaştırılır; böylece farklı kontroller
seçildiğinde sahte "yeni sorun"lar çıkmaz.
"""
from __future__ import annotations

import re

_NUMBER = re.compile(r"\d+(?:[.,]\d+)?")

PROBLEM_LEVELS = ("error", "warning")
LIST_LIMIT = 50


def _scores(results: list[dict], ids: set[str]) -> dict[str, int]:
    return {r["extra"]["check_id"]: r["extra"]["score"] for r in results
            if r["extra"].get("check_id") in ids and isinstance(r["extra"].get("score"), (int, float))}


def _problems(results: list[dict], ids: set[str]) -> dict[tuple, dict]:
    out: dict[tuple, dict] = {}
    for r in results:
        cid = r["extra"].get("check_id")
        if cid not in ids:
            continue
        for f in r["extra"].get("findings", []):
            if f["level"] in PROBLEM_LEVELS:
                # Sayılar (süre, boyut, kelime sayısı) her ölçümde değişir; aynı sorun sayılsın diye yok sayılır.
                key = (cid, f["level"], f["title"], f.get("page", ""), _NUMBER.sub("#", f.get("detail", "")))
                out[key] = {"check_id": cid, "check": r["name"], "level": f["level"], "title": f["title"],
                            "page": f.get("page", ""), "detail": f.get("detail", "")}
    return out


def _avg(values) -> int | None:
    values = list(values)
    return round(sum(values) / len(values)) if values else None


def compare(previous: list[dict], current: list[dict], previous_id: str = "", previous_started_at: str = "") -> dict:
    def ids(results):
        return {r["extra"].get("check_id") for r in results if (r.get("extra") or {}).get("findings") is not None}

    common = ids(previous) & ids(current)
    old_scores, new_scores = _scores(previous, common), _scores(current, common)
    scored = old_scores.keys() & new_scores.keys()
    old_p, new_p = _problems(previous, common), _problems(current, common)
    fixed = [v for k, v in old_p.items() if k not in new_p]
    new = [v for k, v in new_p.items() if k not in old_p]
    names = {r["extra"]["check_id"]: r["name"] for r in current if r["extra"].get("check_id") in common}
    checks = [
        {"check_id": cid, "name": names.get(cid, cid), "before": old_scores[cid], "after": new_scores[cid]}
        for cid in names if cid in scored and old_scores[cid] != new_scores[cid]
    ]
    return {
        "previous_id": previous_id,
        "previous_started_at": previous_started_at,
        "compared_checks": len(common),
        "score_before": _avg(old_scores[c] for c in scored),
        "score_after": _avg(new_scores[c] for c in scored),
        "fixed_count": len(fixed),
        "new_count": len(new),
        "still_count": len(new_p) - len(new),
        "fixed": fixed[:LIST_LIMIT],
        "new": new[:LIST_LIMIT],
        "checks": sorted(checks, key=lambda c: c["after"] - c["before"]),
    }
