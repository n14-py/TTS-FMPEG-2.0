"""Interfaz común de las fuentes de material audiovisual."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from html import unescape
from typing import Any, Callable, Optional

from ..config import Settings
from ..models import Dossier, MediaCandidate, SearchQuery
from ..util.http import Http


def strip_html(s: str) -> str:
    s = re.sub(r"<[^>]+>", " ", s or "")
    return re.sub(r"\s+", " ", unescape(s)).strip()


@dataclass
class SearchContext:
    http: Http
    settings: Settings
    dossier: Optional[Dossier] = None
    emit: Callable[..., None] = lambda *a, **k: None  # emit(kind, message, **data)
    shared: dict[str, Any] = field(default_factory=dict)


@dataclass
class DownloadPlan:
    proxy_url: str  # versión liviana para analizar
    render_url: str  # versión de calidad (se corta por HTTP) o la misma
    original_url: str = ""
    note: str = ""


class Source:
    name = "base"
    kinds: tuple[str, ...] = ("video", "image")
    needs_key: Optional[str] = None  # nombre de la variable de entorno requerida
    description = ""

    def __init__(self, settings: Settings):
        self.settings = settings

    def available(self) -> tuple[bool, str]:
        if self.needs_key and not getattr(self.settings, self.needs_key.lower(), ""):
            return False, f"requiere {self.needs_key.upper()}"
        return True, ""

    def applies(self, ctx: SearchContext) -> bool:
        return True

    def search(self, q: SearchQuery, ctx: SearchContext) -> list[MediaCandidate]:  # pragma: no cover
        raise NotImplementedError

    def resolve_download(self, c: MediaCandidate, ctx: SearchContext) -> DownloadPlan:
        if not c.proxy_url and not c.original_url:
            raise ValueError("candidato sin URL descargable")
        return DownloadPlan(c.proxy_url or c.original_url, c.render_url or c.original_url, c.original_url)
