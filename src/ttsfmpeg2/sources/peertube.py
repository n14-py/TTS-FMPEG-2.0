"""PeerTube vía SepiaSearch: videos con licencia abierta y descarga habilitada por el autor.

Solo entran CC BY, CC BY-SA y CC0. Una licencia desconocida o «todos los derechos
reservados» no se descarga. La instancia tiene que marcar downloadEnabled.
"""
from __future__ import annotations

from urllib.parse import urlparse

from ..models import License, MediaCandidate, SearchQuery
from .base import DownloadPlan, SearchContext, Source

SEARCH = "https://sepiasearch.org/api/v1/search/videos"
_LIC = {
    1: ("cc-by", "CC BY", "https://creativecommons.org/licenses/by/4.0/"),
    2: ("cc-by-sa", "CC BY-SA", "https://creativecommons.org/licenses/by-sa/4.0/"),
    7: ("cc0", "CC0 1.0", "https://creativecommons.org/publicdomain/zero/1.0/"),
}


class PeerTubeSource(Source):
    name = "peertube"
    kinds = ("video",)
    description = "PeerTube / SepiaSearch (solo licencias abiertas con descarga habilitada)"

    def search(self, q: SearchQuery, ctx: SearchContext) -> list[MediaCandidate]:
        if "video" not in q.kinds or not q.text:
            return []
        n = ctx.shared.get("peertube_n", 0)
        if n >= 4:
            return []
        ctx.shared["peertube_n"] = n + 1
        data = ctx.http.get_json(SEARCH, params={"search": q.text, "count": min(10, ctx.settings.max_results_per_query),
                                                 "nsfw": "false", "sort": "-match"},
                                 label=f"peertube:{q.text[:40]}")
        out = []
        for v in data.get("data") or []:
            lic = v.get("licence") or {}
            mapped = _LIC.get(lic.get("id"))
            if not mapped or v.get("isLive"):
                continue
            priv = v.get("privacy") or {}
            plabel = (priv.get("label") if isinstance(priv, dict) else str(priv or ""))
            if plabel and "public" not in plabel.lower():
                continue
            account = v.get("account") or {}
            host = account.get("host") or urlparse(v.get("url") or "").netloc
            uuid = v.get("uuid")
            if not uuid or not host:
                continue
            published = (v.get("publishedAt") or v.get("originallyPublishedAt") or "")[:10]
            lid, lname, lurl = mapped
            out.append(MediaCandidate(
                id=f"peertube:{host}:{uuid}", source="peertube", kind="video",
                title=(v.get("name") or uuid)[:200], page_url=v.get("url") or "",
                description=(v.get("truncatedDescription") or v.get("description") or "")[:500],
                date=published or None, date_basis="publishedAt" if published else "",
                duration=float(v["duration"]) if v.get("duration") else None,
                thumb_url=v.get("thumbnailUrl") or "", creator=(account.get("displayName") or account.get("name") or "")[:160],
                trust_tier="community",
                license=License(id=lid, name=lname, url=lurl,
                                author=(account.get("displayName") or "")[:160], source_url=v.get("url") or "",
                                verified=True),
                meta={"uuid": uuid, "host": host},
            ))
        return out

    def resolve_download(self, c: MediaCandidate, ctx: SearchContext) -> DownloadPlan:
        origin = f"https://{c.meta['host']}"
        detail = ctx.http.get_json(f"{origin}/api/v1/videos/{c.meta['uuid']}", label=f"peertube:{c.meta['uuid'][:8]}")
        if (detail.get("licence") or {}).get("id") not in _LIC:
            raise ValueError("la instancia no confirma una licencia abierta")
        if not detail.get("downloadEnabled"):
            raise ValueError("el autor no habilitó la descarga en PeerTube")
        files = list(detail.get("files") or [])
        for pl in detail.get("streamingPlaylists") or []:
            files += pl.get("files") or []
        usable = [f for f in files if f.get("fileUrl")]
        if not usable:
            raise ValueError("sin archivo de video público")

        def height(f: dict) -> int:
            res = f.get("resolution") or {}
            return int(res.get("id") or 0)

        ranked = sorted(usable, key=lambda f: (abs((height(f) or 480) - 480), height(f) or 9999))
        small = ranked[0]["fileUrl"]
        hd = [f for f in usable if 0 < height(f) <= 1080]
        best = (sorted(hd, key=height)[-1]["fileUrl"] if hd else small)
        return DownloadPlan(small, best, best, "descarga habilitada por el autor en PeerTube")
