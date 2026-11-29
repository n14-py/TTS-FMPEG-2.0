"""Registro de fuentes habilitadas."""
from __future__ import annotations

from ..config import Settings
from .archive_org import ArchiveOrgSource
from .base import Source
from .commons import CommonsSource
from .federal_register import FederalRegisterSource
from .gdelt import GdeltSource
from .nasa import NasaSource
from .loc import LocSource
from .openverse import OpenverseSource
from .peertube import PeerTubeSource
from .stock import PexelsSource
from .usgs import UsgsSource
from .youtube import YouTubeOfficialSource, YouTubeSearchSource

ALL: dict[str, type[Source]] = {
    "commons": CommonsSource,
    "archive_org": ArchiveOrgSource,
    "nasa": NasaSource,
    "openverse": OpenverseSource,
    "usgs": UsgsSource,
    "federal_register": FederalRegisterSource,
    "gdelt": GdeltSource,
    "youtube_official": YouTubeOfficialSource,
    "youtube_search": YouTubeSearchSource,
    "pexels": PexelsSource,
    "peertube": PeerTubeSource,
    "loc": LocSource,
}


def load_sources(settings: Settings) -> tuple[list[Source], dict[str, str]]:
    """Devuelve (fuentes activas, {nombre: motivo de omisión})."""
    active, skipped = [], {}
    for name in settings.sources():
        cls = ALL.get(name)
        if not cls:
            skipped[name] = "fuente desconocida"
            continue
        src = cls(settings)
        ok, why = src.available()
        if ok:
            active.append(src)
        else:
            skipped[name] = why
    return active, skipped
