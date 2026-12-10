"""Her siteye uygulanabilen hazır kontroller (kontrol kataloğu)."""
from autotest.checks import axe, catalog, seo  # noqa: F401  (kontroller içe aktarılınca kaydolur)
from autotest.checks.base import REGISTRY

__all__ = ["REGISTRY"]
