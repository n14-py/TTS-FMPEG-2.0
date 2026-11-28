"""Resolución del acontecimiento: tipo, fecha(s), lugar y, si aplica, datos instrumentales (USGS)."""
from __future__ import annotations

import math
import re

from ..models import Dossier, EventInfo, Fact, NewsItem
from ..sources import usgs
from ..util.text import extract_dates, norm, parse_iso
from . import wikidata as W
from .lexicon import KIND_CUES

_MAG = [re.compile(r"magnitud(?:\s+de)?\s+(\d{1,2}[.,]\d)", re.I), re.compile(r"(\d{1,2}[.,]\d)\s*(?:grados\s+)?(?:de\s+magnitud|richter|mw|grados)", re.I),
        re.compile(r"magnitude\s+(\d{1,2}(?:\.\d)?)", re.I), re.compile(r"\bM\s?(\d\.\d)\b")]


def classify_kind(text: str) -> tuple[str, dict[str, int]]:
    low = " " + norm(text) + " "
    scores = {k: sum(low.count(" " + cue + " ") + (low.count(cue) > 0 and " " not in cue and len(cue) > 5) for cue in cues)
              for k, cues in KIND_CUES.items()}
    best = max(scores, key=scores.get)
    return (best if scores[best] > 0 else "other"), scores


def find_magnitude(text: str) -> float | None:
    for rx in _MAG:
        m = rx.search(text)
        if m:
            try:
                return float(m[1].replace(",", "."))
            except ValueError:
                pass
    return None


def _km(a: list[float], b: list[float]) -> float:
    r = 6371.0
    p1, p2 = math.radians(a[0]), math.radians(b[0])
    dphi, dl = p2 - p1, math.radians(b[1] - a[1])
    h = math.sin(dphi / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(h))


def resolve_dates(news: NewsItem, ev: EventInfo) -> None:
    ref = parse_iso(news.published_at)
    found = extract_dates(news.text, ref)
    full = [d for d in found if len(d[0]) == 10]
    if full:
        ev.date_start, ev.date_basis = full[0]
        ev.date_confidence = 0.9 if "explícita" in ev.date_basis or "ISO" in ev.date_basis else 0.7
        if len(full) > 1:
            ev.date_end = full[-1][0]
    elif found:
        ev.date_start, ev.date_basis, ev.date_confidence = found[0][0], found[0][1], 0.4
    elif news.published_at:
        ev.date_start, ev.date_basis, ev.date_confidence = news.published_at, "fecha de publicación (sin fecha en el texto)", 0.35


def resolve_usgs(http, news: NewsItem, ev: EventInfo, dossier: Dossier) -> None:
    mag = find_magnitude(news.text)
    place_coords = next((p.coords for p in dossier.places if p.coords), None)
    date = ev.date_start if ev.date_start and len(ev.date_start) == 10 else None
    if not date and not mag:
        dossier.notes.append("Sismo sin fecha ni magnitud: no se pudo consultar USGS de forma fiable")
        return
    try:
        feats = usgs.find_events(http, date, mag, None, window_days=1, limit=30)
    except Exception as exc:
        dossier.notes.append(f"USGS no disponible: {exc}")
        return
    place_terms = set()
    for p in dossier.places:
        for l in ("en", "es"):
            place_terms.update(norm(p.labels.get(l, "")).split())
        place_terms.update(norm(p.text).split())
    place_terms -= {"de", "del", "la", "el", "of", "the", "united", "states", "republic", "estados", "unidos"}
    best, best_s = None, 0.0
    for f in feats:
        s = usgs.summarize(f)
        sc = 0.0
        if mag and s["mag"] is not None:
            sc += max(0.0, 1.0 - abs(s["mag"] - mag) / 0.6)
        else:
            sc += min(1.0, (s["mag"] or 0) / 8.0) * 0.5
        sc += 1.2 * (len(place_terms & set(norm(s["place"] or "").split())) > 0)
        if place_coords:
            sc += max(0.0, 1.0 - _km(place_coords, [s["lat"], s["lon"]]) / 2500.0)
        if sc > best_s:
            best, best_s = s, sc
    if best and best_s >= 1.3:
        ev.extra["usgs"] = best
        ev.coords = [best["lat"], best["lon"]]
        ev.confidence = max(ev.confidence, min(1.0, best_s / 3))
        ev.date_start = best["date"]
        ev.date_basis = "catálogo USGS (hora del sismo, UTC)"
        ev.date_confidence = 0.95
        ev.place = best["place"] or ev.place
        ev.title = best["title"] or ev.title
        ev.facts.append(Fact(f"M {best['mag']} — {best['place']} — {best['time_utc'][:16].replace('T', ' ')} UTC, "
                             f"profundidad {best['depth_km']:.0f} km", best["url"] or "", "USGS"))
    else:
        dossier.notes.append("USGS: ningún sismo del catálogo coincide con magnitud/fecha/lugar de la noticia "
                             f"(mejor puntaje {best_s:.2f}); no se afirma coincidencia")


def resolve_event_entity(http, dossier: Dossier, ev: EventInfo) -> None:
    """Si el texto menciona un evento nombrado resuelto en Wikidata, toma fechas y enlaces de ahí."""
    for e in dossier.other_entities:
        if e.kind != "event" or not e.qid or e.ambiguous:
            continue
        ev.qid, ev.labels, ev.wikipedia, ev.title = e.qid, e.labels, e.wikipedia, e.label or ev.title
        try:
            d = W.event_dates(http, e.qid)
        except Exception:
            d = {}
        if d.get("start") and not ev.date_start:
            ev.date_start, ev.date_basis, ev.date_confidence = d["start"], f"Wikidata {e.qid} (inicio del evento)", 0.6
        elif d.get("point") and not ev.date_start:
            ev.date_start, ev.date_basis, ev.date_confidence = d["point"], f"Wikidata {e.qid} (fecha del evento)", 0.7
        if d.get("end"):
            ev.date_end = d["end"]
        break
