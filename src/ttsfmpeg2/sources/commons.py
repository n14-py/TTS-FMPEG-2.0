"""Wikimedia Commons: la fuente más valiosa (licencia estructurada por archivo,
fecha y categorías, versiones transcodificadas ligeras). API oficial, sin clave.

Política de uso: User-Agent identificable, límite de ritmo, caché.
"""
from __future__ import annotations

import re
from urllib.parse import quote

from ..licensing.policy import normalize_license, trust_tier
from ..models import License, MediaCandidate, SearchQuery
from .base import DownloadPlan, SearchContext, Source, strip_html

API = "https://commons.wikimedia.org/w/api.php"
_DATE_CAT = re.compile(r"(?:Videos|Photographs|Images|Audio files|Files) taken on (\d{4}-\d{2}-\d{2})", re.I)
_DATE_ISO = re.compile(r"(\d{4}-\d{2}-\d{2})")


class CommonsSource(Source):
    name = "commons"
    kinds = ("video", "image")
    description = "Wikimedia Commons (licencia, fecha y categorías por archivo)"

    def search(self, q: SearchQuery, ctx: SearchContext) -> list[MediaCandidate]:
        out: list[MediaCandidate] = []
        for kind in q.kinds:
            if kind == "video":
                out += self._search(q, ctx, "video")
            elif kind == "image":
                out += self._search(q, ctx, "bitmap")
        return out

    def _search(self, q: SearchQuery, ctx: SearchContext, ftype: str) -> list[MediaCandidate]:
        text = q.text
        if q.date:
            cat = "Videos" if ftype == "video" else "Photographs"
            text = f'incategory:"{cat} taken on {q.date}" {q.text}'.strip()
        params = {
            "action": "query", "format": "json", "generator": "search",
            "gsrsearch": f"filetype:{ftype} {text}", "gsrnamespace": 6,
            "gsrlimit": ctx.settings.max_results_per_query,
            "prop": "videoinfo|categories" if ftype == "video" else "imageinfo|categories",
            "cllimit": "max",
        }
        if ftype == "video":
            params.update(viprop="url|mime|size|extmetadata|duration|dimensions|derivatives")
        else:
            params.update(iiprop="url|mime|size|extmetadata|dimensions", iiurlwidth=1280)
        data = ctx.http.get_json(API, params=params, label=f"commons:{ftype}:{q.text[:40]}")
        pages = sorted((data.get("query") or {}).get("pages", {}).values(), key=lambda p: p.get("index", 0))
        return [c for c in (self._to_candidate(p, ftype) for p in pages) if c]

    def _to_candidate(self, p: dict, ftype: str) -> MediaCandidate | None:
        info = (p.get("videoinfo") or p.get("imageinfo") or [None])[0]
        if not info:
            return None
        em = info.get("extmetadata", {})

        def val(k: str) -> str:
            return strip_html((em.get(k) or {}).get("value", ""))

        cats = [c["title"].replace("Category:", "") for c in p.get("categories", [])]
        lic_id, lic_name = normalize_license(val("LicenseShortName") or val("UsageTerms"),
                                             (em.get("LicenseUrl") or {}).get("value", ""), val("Copyrighted"))
        author = val("Artist")
        credit = val("Credit")
        title = re.sub(r"\.[A-Za-z0-9]{2,5}$", "", p["title"].replace("File:", "")).replace("_", " ")
        page_url = f"https://commons.wikimedia.org/wiki/{quote(p['title'].replace(' ', '_'))}"

        date, basis = None, ""
        d = _DATE_ISO.search(val("DateTimeOriginal"))
        if d:
            date, basis = d[1], "metadato DateTimeOriginal"
        else:
            for cat in cats:
                m = _DATE_CAT.search(cat)
                if m:
                    date, basis = m[1], f"categoría «{cat}»"
                    break
        if not date:
            d = _DATE_ISO.search(val("DateTime"))
            if d:
                date, basis = d[1], "metadato DateTime (fecha de subida; poco fiable)"

        mime = info.get("mime", "")
        kind = "video" if ftype == "video" else "image"
        if kind == "video" and not mime.startswith(("video", "application/ogg")):
            kind = "audio" if mime.startswith("audio") else "video"
        cand = MediaCandidate(
            id=f"commons:{p['pageid']}", source="commons", kind=kind, title=title, page_url=page_url,
            description=val("ImageDescription")[:600], date=date, date_basis=basis,
            duration=info.get("duration"), width=info.get("width"), height=info.get("height"),
            size_bytes=info.get("size"), mime=mime, original_url=info.get("url", ""),
            thumb_url=info.get("thumburl", ""), categories=cats[:60], creator=author[:160],
            license=License(id=lic_id, name=lic_name, url=(em.get("LicenseUrl") or {}).get("value", ""),
                            author=author[:160], credit=credit[:240], source_url=page_url,
                            verified=bool(val("LicenseShortName") or val("UsageTerms"))),
            trust_tier=trust_tier(author, credit, page_url, cats),
            meta={"pageid": p["pageid"], "attribution_required": val("AttributionRequired"),
                  "credit": credit[:300]},
        )
        if kind == "video":
            derivs = info.get("derivatives") or []
            cand.meta["derivatives"] = [{"w": d.get("width"), "h": d.get("height"), "type": d.get("type"),
                                         "bw": d.get("bandwidth"), "src": d.get("src")} for d in derivs]
            proxy, render = _pick_derivatives(derivs)
            cand.proxy_url = proxy or ""
            cand.render_url = render or cand.original_url
        else:
            cand.proxy_url = cand.thumb_url or cand.original_url
            cand.render_url = cand.thumb_url or cand.original_url
        return cand

    def resolve_download(self, c: MediaCandidate, ctx: SearchContext) -> DownloadPlan:
        if c.kind == "video":
            if not c.proxy_url:
                # Sin transcodificaciones (p. ej. archivos pequeños): descargar el original si es liviano
                return DownloadPlan(c.original_url, c.original_url, c.original_url, "sin derivados; original")
            return DownloadPlan(c.proxy_url, c.render_url or c.original_url, c.original_url)
        return DownloadPlan(c.proxy_url or c.original_url, c.render_url or c.original_url, c.original_url)


def _pick_derivatives(derivs: list[dict]) -> tuple[str | None, str | None]:
    """Proxy: la transcodificación webm más liviana >= 360 px de alto; render: la mejor <= 1080."""
    webm = [d for d in derivs if "webm" in (d.get("type") or "") or "ogg" in (d.get("type") or "")]
    pool = webm or derivs
    pool = [d for d in pool if d.get("src") and d.get("height")]
    if not pool:
        return None, None
    by_h = sorted(pool, key=lambda d: d["height"])
    proxy = next((d for d in by_h if d["height"] >= 360), by_h[-1])
    ok = [d for d in by_h if d["height"] <= 1080] or by_h
    render = ok[-1]
    return proxy["src"], render["src"]
