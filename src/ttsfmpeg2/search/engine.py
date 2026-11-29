"""Búsqueda multi-fuente: ejecuta las consultas del expediente, deduplica, puntúa y aplica la puerta de licencias."""
from __future__ import annotations

import concurrent.futures as cf
import logging

from ..config import Settings
from ..licensing.policy import decide
from ..models import Dossier, MediaCandidate
from ..selection.prescore import prescore
from ..sources.base import SearchContext, Source
from ..sources.registry import load_sources
from ..util.text import norm

log = logging.getLogger(__name__)

_QUERYLESS = {"usgs"}  # fuentes que producen candidatos desde el expediente, no desde consultas


def run_search(dossier: Dossier, http, settings: Settings, emit=lambda *a, **k: None) -> tuple[list[MediaCandidate], list[dict]]:
    """Devuelve (candidatos, registro de búsquedas). Un fallo de una fuente nunca detiene el resto."""
    sources, skipped = load_sources(settings)
    for n, why in skipped.items():
        emit("search", f"fuente «{n}» omitida: {why}")
    ctx = SearchContext(http=http, settings=settings, dossier=dossier, emit=emit, shared={})
    log_rows: list[dict] = []
    found: dict[str, MediaCandidate] = {}

    def do(src: Source, q):
        try:
            res = src.search(q, ctx)
            return src, q, res, None
        except Exception as exc:  # noqa: BLE001
            return src, q, [], str(exc)[:200]

    tasks = []
    for src in sources:
        if not src.applies(ctx):
            log_rows.append({"source": src.name, "query": None, "results": 0, "note": "no aplica a esta noticia"})
            continue
        if src.name in _QUERYLESS:
            tasks.append((src, dossier.queries[0] if dossier.queries else None))
            continue
        if set(src.kinds) & {"video", "image", "audio"}:
            qs = [q for q in dossier.queries if set(src.kinds) & set(q.kinds)]
        else:
            # Artículos y documentos oficiales no dependen del tipo de plano.
            qs = sorted(dossier.queries, key=lambda q: (q.purpose != "documento", q.lang != "en"))
        for q in qs[: settings.max_queries_per_source]:
            tasks.append((src, q))

    # Un hilo por fuente (el límite de ritmo por host lo impone Http): evita ráfagas contra un mismo servicio.
    by_source: dict[str, list] = {}
    for src, q in tasks:
        by_source.setdefault(src.name, []).append((src, q))

    def run_source(items):
        out = []
        for src, q in items:
            if q is None:
                continue
            out.append(do(src, q))
        return out

    with cf.ThreadPoolExecutor(max_workers=max(1, settings.search_threads)) as ex:
        for results in ex.map(run_source, by_source.values()):
            for src, q, res, err in results:
                row = {"source": src.name, "query": q.text, "lang": q.lang, "date": q.date, "purpose": q.purpose,
                       "results": len(res), "error": err}
                log_rows.append(row)
                if err:
                    emit("warning", f"{src.name} «{q.text}»: {err}")
                for c in res:
                    key = c.id
                    if key in found:
                        found[key].found_by.append(f"{src.name}:{q.text}")
                        continue
                    c.found_by.append(f"{src.name}:{q.text}")
                    found[key] = c
    cands = list(found.values())
    # deduplicación por título normalizado + duración (espejos del mismo archivo)
    seen: dict[tuple, MediaCandidate] = {}
    for c in sorted(cands, key=lambda x: -(x.size_bytes or 0)):
        k = (c.kind, norm(c.title)[:60], round(c.duration or 0))
        if k in seen and c.source == seen[k].source:
            c.status, c.status_reasons = "skipped", ["duplicado de " + seen[k].id]
            continue
        seen[k] = c
    for c in cands:
        c.license_decision = decide(c, settings)
        if c.discovery_only:
            c.status = "discovery_only"
            c.status_reasons.append("Solo descubrimiento/corroboración: no se descarga (términos de la fuente)")
        elif c.license_decision.status == "blocked":
            c.status, c.status_reasons = "blocked", c.license_decision.reasons
        elif c.status == "found":
            c.status = "found"
        prescore(c, dossier)
    cands.sort(key=lambda c: (-c.pre_score))
    emit("search", f"{len(cands)} candidatos: " + ", ".join(
        f"{s}={sum(1 for c in cands if c.status == s)}" for s in sorted({c.status for c in cands})))
    return cands, log_rows
