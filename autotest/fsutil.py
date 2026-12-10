"""Dosya yardımcıları."""
from __future__ import annotations

import os
import time
from pathlib import Path


def atomic_write_text(path: Path, text: str, attempts: int = 20, delay: float = 0.05) -> None:
    """Metni önce geçici dosyaya yazıp hedefin yerine koyar.

    Windows'ta hedef dosya o anda başka bir süreç tarafından okunuyorsa `os.replace`
    "Erişim engellendi" hatası verir; bu yüzden kısa aralıklarla yeniden denenir.
    """
    tmp = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    tmp.write_text(text, encoding="utf-8")
    for i in range(attempts):
        try:
            os.replace(tmp, path)
            return
        except PermissionError:
            if i == attempts - 1:
                tmp.unlink(missing_ok=True)
                raise
            time.sleep(delay)
