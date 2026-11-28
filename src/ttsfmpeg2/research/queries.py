"""Construcción de consultas cortas, por idioma, con etiquetas nativas de Wikidata.

Principios (basados en pruebas reales contra Commons):
- Pocas palabras: búsqueda AND, las consultas largas devuelven 0.
- Fecha como categoría («Videos taken on AAAA-MM-DD») en vez de texto libre.
- Idiomas: el de la noticia, inglés y los oficiales del país del acontecimiento.
"""
from __future__ import annotations

import re

from ..models import Dossier, Entity, SearchQuery
from .lexicon import KIND_TERMS


def _label(e: Entity, lang: str) -> str:
    return e.labels.get(lang) or (e.labels.get("en") if lang != "es" else "") or e.label or e.text


def build_queries(d: Dossier, max_queries: int = 18) -> list[SearchQuery]:
    ev = d.event
    qs: list[SearchQuery] = []
    seen: set[tuple] = set()

    def add(text: str, lang: str, purpose: str, date: str | None = None, kinds=("video", "image")):
        text = " ".join(text.split())
        key = (text.lower(), lang, date, kinds)
        if key in seen or (not text and not date):
            return
        seen.add(key)
        qs.append(SearchQuery(text=text, lang=lang, purpose=purpose, date=date,
                              year=int(ev.date_start[:4]) if ev.date_start else None, kinds=kinds))

    people = [p for p in d.people if p.qid and not p.ambiguous][:2]
    places = [p for p in d.places if p.qid][:2]
    orgs = [o for o in d.organizations if o.qid][:1]
    exact_date = ev.date_start if ev.date_start and len(ev.date_start) == 10 else None
    year = ev.date_start[:4] if ev.date_start else ""

    for lang in d.languages:
        terms = KIND_TERMS.get(ev.kind, {}).get(lang, [])
        term = terms[0] if terms else ""
        if ev.qid and ev.labels.get(lang):
            add(ev.labels[lang], lang, "evento")
        for p in people:
            nm = _label(p, lang)
            add(f"{nm} {term}".strip(), lang, "persona")
            if exact_date and lang in ("en", d.lang):
                add(nm, lang, "persona+fecha", date=exact_date)
        for pl in places:
            nm = _label(pl, lang)
            add(f"{nm} {term} {year if ev.kind in ('sports', 'election', 'conference') else ''}".strip(), lang, "lugar")
        for o in orgs if ev.kind != "earthquake" else []:
            add(f"{_label(o, lang)} {term}".strip(), lang, "organización")

    if exact_date:
        add("", "en", "fecha", date=exact_date)
        for pl in places[:1]:
            add(_label(pl, "en"), "en", "lugar+fecha", date=exact_date)
    if ev.kind == "earthquake" and ev.extra.get("usgs"):
        u = ev.extra["usgs"]
        place = re.sub(r"^\d{4}\s+", "", (u.get("place") or "")).split(" of ")[-1].split(",")[0].strip()
        place = re.sub(r"\s*earthquake$", "", place, flags=re.I)
        if place:
            add(f"{u['date'][:4]} {place} earthquake", "en", "evento")
    return qs[:max_queries]
