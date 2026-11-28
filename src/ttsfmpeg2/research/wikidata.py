"""Resolución de entidades con Wikidata/Wikipedia (APIs oficiales, sin clave).

Aporta lo que un LLM daría "de memoria" pero de forma verificable: identidad,
etiquetas en varios idiomas (incluida la escritura nativa), coordenadas, país,
idiomas oficiales y enlaces a Wikipedia.
"""
from __future__ import annotations

from ..models import Entity
from ..util.text import norm, tokens

API = "https://www.wikidata.org/w/api.php"

_ORG_WORDS = ("organization", "organisation", "organización", "company", "empresa", "party", "partido", "alliance",
              "alianza", "agency", "agencia", "union", "unión", "committee", "comité", "ministry", "ministerio",
              "government", "gobierno", "army", "ejército", "club", "team", "equipo", "federation", "federación",
              "association", "asociación", "institution", "institución", "council", "consejo", "court", "tribunal")
_EVENT_WORDS = ("war", "guerra", "election", "elección", "elecciones", "summit", "cumbre", "earthquake", "terremoto",
                "sismo", "championship", "campeonato", "cup", "copa", "conference", "conferencia", "battle",
                "batalla", "invasion", "invasión", "tournament", "torneo", "referendum", "protest", "protesta")
_PLACE_WORDS = ("country", "país", "city", "ciudad", "capital", "state", "estado", "province", "provincia",
                "region", "región", "municipality", "municipio", "territory", "territorio", "island", "isla",
                "continent", "continente", "village", "town", "republic", "república", "sovereign")


_NAME_ONLY = {"Q101352", "Q202444", "Q3409032", "Q11879590", "Q12308941", "Q3305213", "Q4167410", "Q13406463",
              "Q16521", "Q4167836", "Q11266439", "Q1114461", "Q110874"}  # apellido, nombre, taxón, desambiguación, lista…


_ORG_WORDS = tuple(norm(w) for w in _ORG_WORDS)
_EVENT_WORDS = tuple(norm(w) for w in _EVENT_WORDS)
_PLACE_WORDS = tuple(norm(w) for w in _PLACE_WORDS)


def search(http, text: str, lang: str = "es", limit: int = 10) -> list[dict]:
    data = http.get_json(API, params={"action": "wbsearchentities", "search": text, "language": lang,
                                      "uselang": lang, "format": "json", "limit": limit, "type": "item"},
                         label=f"wikidata-search:{text[:30]}")
    return data.get("search", [])


def wikipedia_search(http, text: str, lang: str, limit: int = 4) -> list[dict]:
    """Búsqueda en Wikipedia (ordena por relevancia/popularidad; resuelve apellidos como «Trump»)."""
    data = http.get_json(f"https://{lang}.wikipedia.org/w/api.php", params={
        "action": "query", "format": "json", "generator": "search", "gsrsearch": text, "gsrlimit": limit,
        "prop": "pageprops", "ppprop": "wikibase_item"}, label=f"wikipedia-search:{lang}:{text[:30]}")
    pages = sorted((data.get("query") or {}).get("pages", {}).values(), key=lambda p: p.get("index", 99))
    return [{"id": p["pageprops"]["wikibase_item"]} for p in pages if p.get("pageprops", {}).get("wikibase_item")]


def get_entities(http, qids: list[str], langs: list[str]) -> dict[str, dict]:
    if not qids:
        return {}
    out: dict[str, dict] = {}
    for i in range(0, len(qids), 40):
        chunk = qids[i:i + 40]
        data = http.get_json(API, params={
            "action": "wbgetentities", "ids": "|".join(chunk), "format": "json",
            "props": "labels|descriptions|aliases|claims|sitelinks",
            "languages": "|".join(dict.fromkeys(langs + ["en"]))
        }, label="wikidata-entities")
        out.update(data.get("entities", {}))
    return out


def _claim_ids(ent: dict, prop: str) -> list[str]:
    ids = []
    for c in ent.get("claims", {}).get(prop, []):
        v = c.get("mainsnak", {}).get("datavalue", {}).get("value")
        if isinstance(v, dict) and "id" in v:
            ids.append(v["id"])
    return ids


def _coords(ent: dict) -> list[float] | None:
    for c in ent.get("claims", {}).get("P625", []):
        v = c.get("mainsnak", {}).get("datavalue", {}).get("value")
        if isinstance(v, dict) and "latitude" in v:
            return [v["latitude"], v["longitude"]]
    return None


def classify(ent: dict, desc: str) -> str:
    if "Q5" in _claim_ids(ent, "P31"):
        return "person"
    d = norm(desc)
    if any(w in d for w in _EVENT_WORDS):
        return "event"
    if any(w in d for w in _ORG_WORDS):
        return "org"
    if _coords(ent) or any(w in d for w in _PLACE_WORDS):
        return "place"
    return "other"


def resolve(http, text: str, context: str, lang: str, langs: list[str], expected_kind: str | None = None) -> Entity | None:
    """Mejor candidato de Wikidata para `text` dado el contexto de la noticia.

    Se prefiere (a) coincidencia exacta de etiqueta, (b) solapamiento de la descripción con el
    contexto, (c) notoriedad (nº de sitelinks). Si hay empate/ambigüedad se marca `ambiguous`.
    """
    hits = search(http, text, lang)
    rank = {h["id"]: i for i, h in enumerate(hits)}
    if lang != "en":
        for i, h in enumerate(search(http, text, "en", 8)):
            if h["id"] not in rank:
                hits.append(h)
            rank[h["id"]] = min(rank.get(h["id"], 99), i)
    wp_hits = []
    try:
        wp_hits = wikipedia_search(http, text, lang)
    except Exception:
        pass
    for i, h in enumerate(wp_hits):
        if h["id"] not in rank:
            hits.append(h)
        rank[h["id"]] = min(rank.get(h["id"], 99), i)
    if not hits:
        return None
    ents = get_entities(http, [h["id"] for h in hits], sorted(SUPPORTED_LANGS | set(langs)))
    ctx_tokens = set(tokens(context))
    nt = norm(text)
    scored = []
    for h in hits:
        e = ents.get(h["id"])
        if not e:
            continue
        label = (e.get("labels", {}).get(lang) or e.get("labels", {}).get("en") or {}).get("value", "")
        desc = (e.get("descriptions", {}).get(lang) or e.get("descriptions", {}).get("en") or {}).get("value", "")
        kind = classify(e, desc)
        s = 0.0
        if norm(label) == nt:
            s += 2.0
        elif nt in norm(label) or norm(label) in nt:
            s += 0.8
        al = [norm(a["value"]) for a in e.get("aliases", {}).get(lang, [])]
        if nt in al:
            s += 1.2
        s += 0.5 * len(ctx_tokens & set(tokens(desc + " " + label)))
        s += min(3.0, len(e.get("sitelinks", {})) / 60) + 1.5 / (1 + rank[h["id"]])
        if _claim_ids(e, "P31") and set(_claim_ids(e, "P31")) & _NAME_ONLY:
            s -= 2.5
        if expected_kind and kind == expected_kind:
            s += 0.8
        if "disambiguation" in norm(desc) or "desambiguacion" in norm(desc):
            s -= 5
        scored.append((s, e, label, desc, kind))
    if not scored:
        return None
    scored.sort(key=lambda t: -t[0])
    best = scored[0]
    if best[0] < 1.0:
        return None
    second = scored[1][0] if len(scored) > 1 else 0
    ent = _to_entity(best[1], text, best[2], best[3], best[4], langs)
    ent.confidence = round(min(1.0, best[0] / 4.0), 2)
    ent.ambiguous = (best[0] - second) < 0.5 and second >= 0.8 * best[0]
    ent.evidence.append(f"Wikidata {ent.qid}: «{best[2]}» — {best[3]}")
    return ent


def _to_entity(e: dict, text: str, label: str, desc: str, kind: str, langs: list[str]) -> Entity:
    labels = {l: v["value"] for l, v in e.get("labels", {}).items()}
    aliases = [a["value"] for lst in e.get("aliases", {}).values() for a in lst][:12]
    wp = {}
    for k, v in e.get("sitelinks", {}).items():
        l = k[:-4]
        if k.endswith("wiki") and k[:-4] not in langs + ["en"]:
            continue
        if not k.endswith("wiki") or "_" in l:
            continue
        wp[l] = "https://%s.wikipedia.org/wiki/%s" % (l, v["title"].replace(" ", "_"))
    ent = Entity(text=text, kind=kind, qid=e["id"], label=label or text, description=desc, labels=labels, aliases=aliases,
                 coords=_coords(e), wikipedia=wp)
    countries = _claim_ids(e, "P17") or _claim_ids(e, "P27")
    if kind == "place" and "Q6256" in _claim_ids(e, "P31") or kind == "place" and not countries:
        ent.country_qid = e["id"]
    elif countries:
        ent.country_qid = countries[0]
    return ent


SUPPORTED_LANGS = {"es", "en", "pt", "ru", "uk", "fr", "de", "zh", "ja", "ar", "tr", "he", "my", "id", "it", "ko", "fa",
                   "hi", "pl", "nl", "el", "sv"}


def official_languages(http, country_qid: str) -> list[str]:
    """Códigos de idioma oficiales (P37 → P218 código ISO 639-1)."""
    ents = get_entities(http, [country_qid], ["en"])
    c = ents.get(country_qid)
    if not c:
        return []
    lang_ids = _claim_ids(c, "P37")
    if not lang_ids:
        return []
    lents = get_entities(http, lang_ids, ["en"])
    codes = []
    for lid in lang_ids:
        for cl in lents.get(lid, {}).get("claims", {}).get("P218", []):
            v = cl.get("mainsnak", {}).get("datavalue", {}).get("value")
            if isinstance(v, str) and v in SUPPORTED_LANGS:
                codes.append(v)
    return codes


def _time_claim(ent: dict, prop: str) -> str | None:
    for c in ent.get("claims", {}).get(prop, []):
        v = c.get("mainsnak", {}).get("datavalue", {}).get("value")
        if isinstance(v, dict) and v.get("time"):
            t = v["time"].lstrip("+")[:10]
            prec = v.get("precision", 11)
            if prec >= 11:
                return t
            return t[:7] if prec == 10 else t[:4]
    return None


def event_dates(http, qid: str) -> dict:
    """Fechas estructuradas de un evento en Wikidata: inicio (P580), fin (P582), momento (P585)."""
    e = get_entities(http, [qid], ["en"]).get(qid)
    if not e:
        return {}
    return {"start": _time_claim(e, "P580"), "end": _time_claim(e, "P582"), "point": _time_claim(e, "P585")}
