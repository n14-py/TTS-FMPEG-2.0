"""NASA Image and Video Library (API pública, sin clave).

Licencia: política de uso de medios de NASA (generalmente sin copyright en EE. UU.;
uso informativo/editorial permitido, con crédito y sin sugerir respaldo).
"""
from __future__ import annotations

import re

from ..models import License, MediaCandidate, SearchQuery
from .base import DownloadPlan, SearchContext, Source, strip_html

API = "https://images-api.nasa.gov/search"
_DATE = re.compile(r"(\d{4}-\d{2}-\d{2})")


class NasaSource(Source):
    name = "nasa"
    kinds = ("video", "image")
    description = "NASA Image and Video Library"

    def search(self, q: SearchQuery, ctx: SearchContext) -> list[MediaCandidate]:
        media = ",".join("video" if k == "video" else "image" for k in q.kinds if k in ("video", "image"))
        params = {"q": q.text, "media_type": media, "page_size": ctx.settings.max_results_per_query}
        if q.year:
            params.update(year_start=q.year, year_end=q.year)
        data = ctx.http.get_json(API, params=params, label=f"nasa:{q.text[:40]}")
        out = []
        for it in (data.get("collection") or {}).get("items", []):
            d = (it.get("data") or [{}])[0]
            nid = d.get("nasa_id")
            if not nid:
                continue
            kind = "video" if d.get("media_type") == "video" else "image"
            m = _DATE.search(d.get("date_created", ""))
            thumb = next((l["href"] for l in it.get("links", []) if l.get("render") == "image"), "")
            desc = strip_html(d.get("description", ""))
            creator = d.get("secondary_creator") or d.get("photographer") or d.get("center") or "NASA"
            notes = []
            if re.search(r"\b(credit|courtesy|copyright|©)\b", desc, re.I):
                notes.append("la descripción menciona crédito/copyright: posible material de terceros")
            out.append(MediaCandidate(
                id=f"nasa:{nid}", source="nasa", kind=kind, title=d.get("title", nid)[:200],
                page_url=f"https://images.nasa.gov/details/{nid}", description=desc[:600],
                date=m[1] if m else None, date_basis="date_created" if m else "", creator=creator[:160],
                thumb_url=thumb, trust_tier="official",
                license=License(id="nasa", name="NASA Media Usage Guidelines",
                                url="https://www.nasa.gov/nasa-brand-center/images-and-media/",
                                author=creator[:160], source_url=f"https://images.nasa.gov/details/{nid}",
                                verified=True, notes=notes),
                meta={"nasa_id": nid, "collection": it.get("href"), "keywords": d.get("keywords", [])},
            ))
        return out

    def resolve_download(self, c: MediaCandidate, ctx: SearchContext) -> DownloadPlan:
        files = ctx.http.get_json(c.meta["collection"], label=f"nasa:assets:{c.meta['nasa_id']}")
        if c.kind == "video":
            mp4 = [f for f in files if f.lower().endswith(".mp4")]
            pick = lambda tag: next((f for f in mp4 if tag in f.lower()), None)  # noqa: E731
            small = pick("~small") or pick("~mobile") or pick("~medium") or (mp4[0] if mp4 else None)
            best = pick("~orig") or pick("~large") or pick("~medium") or small
            if not small:
                raise ValueError("sin mp4 en el recurso NASA")
            return DownloadPlan(_https(small), _https(best), _https(best))
        jpg = [f for f in files if re.search(r"\.(jpg|jpeg|png)$", f, re.I)]
        pick = lambda tag: next((f for f in jpg if tag in f.lower()), None)  # noqa: E731
        best = pick("~large") or pick("~medium") or (jpg[0] if jpg else None)
        if not best:
            raise ValueError("sin imagen en el recurso NASA")
        return DownloadPlan(_https(best), _https(best), _https(best))


def _https(u: str) -> str:
    from urllib.parse import quote, urlsplit, urlunsplit
    u = u.replace("http://", "https://")
    p = urlsplit(u)
    return urlunsplit((p.scheme, p.netloc, quote(p.path), p.query, p.fragment))
