"""Expediente de investigación: de una noticia a un `Dossier` verificable y consultable."""
from __future__ import annotations

from ..config import Settings
from ..models import Dossier, Entity, EventInfo, NewsItem
from ..util.text import norm, sentences
from . import entities as ner
from . import event as ev_mod
from . import wikidata as W
from .lexicon import NEGATIVE_PROMPTS, VISUAL_PROMPTS
from .queries import build_queries

_MAX_ENTITIES = 14


def _unique(items: list[str]) -> list[str]:
    seen, out = set(), []
    for i in items:
        k = norm(i)
        if k and k not in seen:
            seen.add(k)
            out.append(i)
    return out


def research(news: NewsItem, http, settings: Settings, emit=lambda *a, **k: None) -> Dossier:
    d = Dossier(news_id=news.id, headline=news.title, lang=news.lang)
    langs = [news.lang, "en"]
    cands = ner.extract(news.text)
    emit("research", f"{len(cands)} candidatos a entidad: {', '.join(cands[:12])}")

    resolved: list[Entity] = []
    for text in cands[:_MAX_ENTITIES]:
        try:
            ent = W.resolve(http, text, news.text, news.lang, langs, ner.kind_guess(text))
        except Exception as exc:
            emit("warning", f"Wikidata no resolvió «{text}»: {exc}")
            continue
        if not ent:
            d.notes.append(f"«{text}»: sin entidad notable en Wikidata (se ignora)")
            continue
        resolved.append(ent)
        emit("research", f"«{text}» → {ent.label} ({ent.qid}, {ent.kind}, conf {ent.confidence})"
             + (" [AMBIGUA]" if ent.ambiguous else ""))
    for e in resolved:
        {"person": d.people, "org": d.organizations, "place": d.places}.get(e.kind, d.other_entities).append(e)
    for e in resolved:
        if e.ambiguous:
            d.notes.append(f"«{e.text}» es ambigua ({e.qid}); no se usa para consultas de persona")

    ev = EventInfo()
    ev.kind, _ = ev_mod.classify_kind(news.text)
    if news.format_hint == "internacional" and ev.kind == "other":
        ev.kind = "war"
    ev.title = news.title
    ev_mod.resolve_dates(news, ev)
    d.event = ev
    ev_mod.resolve_event_entity(http, d, ev)
    if ev.kind == "earthquake":
        ev_mod.resolve_usgs(http, news, ev, d)

    # lugar principal y coordenadas
    if not ev.place and d.places:
        ev.place = d.places[0].label or d.places[0].text
    if not ev.coords:
        ev.coords = next((p.coords for p in d.places if p.coords), None)

    # idiomas de investigación: noticia, inglés y oficiales del país del hecho (máx. 3 adicionales)
    country = next((p.country_qid for p in d.places if p.country_qid), None)
    if country:
        try:
            for code in W.official_languages(http, country):
                if code not in langs and len(langs) < 5:
                    langs.append(code)
        except Exception as exc:
            emit("warning", f"Idiomas oficiales no disponibles: {exc}")
    for p in d.places[1:3]:
        if p.country_qid and p.country_qid != country:
            try:
                for code in W.official_languages(http, p.country_qid)[:1]:
                    if code not in langs and len(langs) < 5:
                        langs.append(code)
            except Exception:
                pass
    d.languages = langs
    d.dates = [x for x in (ev.date_start, ev.date_end) if x]

    # léxico para validar contra ASR / OCR / metadatos
    def names(es: list[Entity]) -> list[str]:
        out = []
        for e in es:
            out += [e.text, e.label or ""] + list(e.labels.values())[:30] + e.aliases[:6]
        return _unique([o for o in out if o and len(o) > 2])

    d.lexicon = {"people": names(d.people), "places": names(d.places), "orgs": names(d.organizations),
                 "other": names(d.other_entities), "event_title": [ev.title] if ev.title else []}
    d.keywords = _unique([s for e in d.all_entities() for s in (e.label or e.text,)])[:16]
    d.visual_prompts = VISUAL_PROMPTS.get(ev.kind, VISUAL_PROMPTS["other"]) + ["negative:" + n for n in NEGATIVE_PROMPTS]
    d.context = ev.facts[:]
    d.confidence = round(min(1.0, 0.2 + 0.15 * len([e for e in resolved if not e.ambiguous])
                             + 0.3 * ev.date_confidence + (0.15 if ev.kind != "other" else 0)), 2)
    if ev.date_confidence < 0.5:
        d.notes.append("Fecha del hecho poco fiable: las consultas por fecha exacta pueden omitirse")
    d.queries = build_queries(d)
    emit("research", f"{len(d.queries)} consultas en {', '.join(d.languages)}; tipo={ev.kind}; fecha={ev.date_start} ({ev.date_basis})")
    return d
