"""Puntaje previo (solo metadatos) para decidir QUÉ descargar y analizar.

No sustituye al puntaje final (que usa el análisis del contenido real del video).
La licencia NO suma ni resta puntos: es una puerta independiente.
"""
from __future__ import annotations

from ..models import Dossier, MediaCandidate
from ..research.queries import mentions_topic
from ..util.text import date_distance_days, norm

TRUST = {"official": 1.0, "agency": 0.8, "institutional": 0.7, "community": 0.5, "unknown": 0.3}


def _hay(c: MediaCandidate) -> str:
    return " " + norm(" ".join([c.title, c.description, " ".join(c.categories), c.creator])) + " "


def _present(term: str, hay: str) -> bool:
    t = norm(term)
    return len(t) > 2 and (" " + t + " ") in hay


def match_entities(d: Dossier, hay: str) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for group in ("people", "places", "orgs", "other"):
        found = []
        for term in d.lexicon.get(group, []):
            if _present(term, hay):
                found.append(term)
        out[group] = found[:6]
    return out


def date_score(c: MediaCandidate, d: Dossier) -> tuple[float, str]:
    ev = d.event
    if not ev.date_start:
        return 0.4, "la noticia no tiene fecha fiable"
    if not c.date or "poco fiable" in (c.date_basis or "") or "subida" in (c.date_basis or ""):
        return 0.3, "el material no tiene fecha de captura verificable"
    dist = date_distance_days(c.date[:10] if len(c.date) >= 10 else c.date + "-01", ev.date_start[:10] if len(ev.date_start) >= 10 else ev.date_start + "-01")
    if dist is None:
        return 0.3, "fecha no comparable"
    if ev.date_end:
        d2 = date_distance_days(c.date, ev.date_end)
        dist = min(dist, d2 if d2 is not None else dist)
    if dist == 0:
        return 1.0, f"misma fecha ({c.date}; {c.date_basis})"
    if dist <= 1:
        return 0.85, f"a {dist} día de la fecha del hecho"
    if dist <= 7:
        return 0.55, f"a {dist} días del hecho"
    if dist <= 60:
        return 0.2, f"a {dist} días del hecho (probable contexto/archivo)"
    return 0.0, f"a {dist} días del hecho (otra época)"


def prescore(c: MediaCandidate, d: Dossier) -> MediaCandidate:
    hay = _hay(c)
    m = match_entities(d, hay)
    n_people, n_places, n_other = len(m["people"]), len(m["places"]) + len(m["orgs"]), len(m["other"])
    text = min(1.0, 0.45 * min(n_people, 1) + 0.25 * min(n_places, 1) + 0.3 * min(n_other, 1)
               + 0.1 * (n_people > 1))
    ev_terms = [t for t in d.lexicon.get("event_title", [])]
    kind_hit = any(norm(w) in hay for w in _kind_words(d))
    if kind_hit:
        text = min(1.0, text + 0.2)
    ds, dwhy = date_score(c, d)
    h = c.height or 0
    quality = 1.0 if h >= 720 else 0.65 if h >= 480 else 0.4 if h else 0.5
    trust = TRUST.get(c.trust_tier, 0.3)
    score = 0.40 * text + 0.30 * ds + 0.15 * quality + 0.15 * trust
    if text == 0:
        score = min(score, 0.2)
    on_topic = mentions_topic(hay, d.headline)
    c.meta["topic_match"] = on_topic
    if not on_topic:
        score = min(score, 0.24)
    c.pre_score = round(score, 3)
    c.pre_breakdown = {"texto": round(text, 2), "fecha": round(ds, 2), "calidad": round(quality, 2),
                       "confianza_fuente": round(trust, 2)}
    c.meta["match"] = m
    c.meta["date_reason"] = dwhy
    return c


def _kind_words(d: Dossier) -> list[str]:
    from ..research.lexicon import KIND_TERMS
    out = []
    for words in KIND_TERMS.get(d.event.kind, {}).values():
        out += words
    return out
