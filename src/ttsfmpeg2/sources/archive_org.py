"""Internet Archive: solo se considera reutilizable lo que tiene `licenseurl`
estructurado (Creative Commons / dominio público). El resto se lista como
bloqueado: el TV News Archive, por ejemplo, ofrece consulta/streaming, no licencia.
"""
from __future__ import annotations

import re

from ..licensing.policy import normalize_license, trust_tier
from ..models import License, MediaCandidate, SearchQuery
from .base import DownloadPlan, SearchContext, Source, strip_html

SEARCH = "https://archive.org/advancedsearch.php"
META = "https://archive.org/metadata/{id}"
_DATE = re.compile(r"(\d{4}-\d{2}-\d{2})")
# Colecciones institucionales cuya licencia sí es verificada por el propietario de la colección.
CURATED_COLLECTIONS = {"nasa", "nasa_audio", "usgs", "smithsonian", "library_of_congress", "prelinger"}


class ArchiveOrgSource(Source):
    name = "archive_org"
    kinds = ("video", "image")
    description = "Internet Archive (solo ítems con licenseurl estructurado)"

    def search(self, q: SearchQuery, ctx: SearchContext) -> list[MediaCandidate]:
        out: list[MediaCandidate] = []
        for kind in q.kinds:
            mt = "movies" if kind == "video" else "image"
            text = re.sub(r'["\\]', " ", q.text)
            query = f'({text}) AND mediatype:{mt} AND licenseurl:*'
            params = {"q": query, "rows": ctx.settings.max_results_per_query, "output": "json", "sort[]": "downloads desc"}
            params["fl[]"] = ["identifier", "title", "description", "licenseurl", "creator", "date", "mediatype",
                              "downloads", "runtime", "collection"]
            data = ctx.http.get_json(SEARCH, params=params, label=f"archive:{kind}:{q.text[:40]}")
            for d in (data.get("response") or {}).get("docs", []):
                c = self._to_candidate(d, kind)
                if c:
                    out.append(c)
        return out

    def _to_candidate(self, d: dict, kind: str) -> MediaCandidate | None:
        ident = d.get("identifier")
        if not ident:
            return None
        lic_id, lic_name = normalize_license("", _first(d.get("licenseurl")))
        creator = _first(d.get("creator")) or ""
        date = None
        m = _DATE.search(_first(d.get("date")) or "")
        if m:
            date = m[1]
        page = f"https://archive.org/details/{ident}"
        cols = d.get("collection") or []
        cols = cols if isinstance(cols, list) else [cols]
        curated = any(c in CURATED_COLLECTIONS for c in cols)
        desc = strip_html(_first(d.get("description")) or "")[:600]
        return MediaCandidate(
            id=f"archive:{ident}", source="archive_org", kind=kind, title=(_first(d.get("title")) or ident)[:200],
            page_url=page, description=desc, date=date, date_basis="metadato date" if date else "",
            duration=_runtime(_first(d.get("runtime"))), creator=creator[:160],
            thumb_url=f"https://archive.org/services/img/{ident}",
            license=License(id=lic_id, name=lic_name, url=_first(d.get("licenseurl")) or "", author=creator[:160],
                            source_url=page, verified=curated,
                            notes=[] if curated else ["licenseurl declarada por quien sube el ítem; Internet Archive no la verifica"]),
            trust_tier=trust_tier(creator, "", page, []),
            meta={"identifier": ident, "needs_resolve": True, "collections": d.get("collection")},
        )

    def resolve_download(self, c: MediaCandidate, ctx: SearchContext) -> DownloadPlan:
        ident = c.meta["identifier"]
        meta = ctx.http.get_json(META.format(id=ident), label=f"archive:meta:{ident}")
        files = meta.get("files", [])
        vids = [f for f in files if str(f.get("name", "")).lower().endswith((".mp4", ".webm", ".ogv", ".mpeg", ".mpg", ".mov"))]
        imgs = [f for f in files if str(f.get("name", "")).lower().endswith((".jpg", ".jpeg", ".png"))
                and f.get("source") == "original"]
        base = f"https://archive.org/download/{ident}/"
        if c.kind == "video":
            if not vids:
                raise ValueError("el ítem no tiene archivos de video reproducibles")
            sized = sorted(vids, key=lambda f: int(f.get("size") or 0))
            small = next((f for f in sized if "512kb" in str(f.get("format", "")).lower()), sized[0])
            best = sized[-1]
            return DownloadPlan(base + _q(small["name"]), base + _q(best["name"]), base + _q(best["name"]))
        if not imgs:
            raise ValueError("el ítem no tiene imágenes originales")
        big = sorted(imgs, key=lambda f: int(f.get("size") or 0))[-1]
        return DownloadPlan(base + _q(big["name"]), base + _q(big["name"]), base + _q(big["name"]))


def _first(v):
    if isinstance(v, list):
        return v[0] if v else None
    return v


def _q(name: str) -> str:
    from urllib.parse import quote
    return quote(name)


def _runtime(v) -> float | None:
    if not v:
        return None
    try:
        parts = [float(x) for x in str(v).split(":")]
        sec = 0.0
        for p in parts:
            sec = sec * 60 + p
        return sec
    except ValueError:
        return None
