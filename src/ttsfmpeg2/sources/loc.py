"""Biblioteca del Congreso (loc.gov): película y video en dominio público.

La API JSON es pública. Solo se descarga un archivo si el registro dice que
está en dominio público (o sin restricciones conocidas) y canDownload es true.
"""
from __future__ import annotations

import re
from urllib.parse import urlparse

from ..models import License, MediaCandidate, SearchQuery
from .base import DownloadPlan, SearchContext, Source, strip_html

_PD = ("public domain", "no known restrictions", "free to use and reuse", "no copyright")


def _rights(value) -> str:
    if isinstance(value, list):
        value = " ".join(str(v) for v in value)
    return strip_html(str(value or ""))


def _is_pd(text: str) -> bool:
    t = text.lower()
    return any(s in t for s in _PD)


def _walk(node, acc: list[dict]) -> None:
    if isinstance(node, dict):
        if node.get("download") and node.get("canDownload"):
            acc.append(node)
        for v in node.values():
            _walk(v, acc)
    elif isinstance(node, list):
        for v in node:
            _walk(v, acc)


def _video_file(resources) -> dict | None:
    files: list[dict] = []
    _walk(resources, files)
    videos = [f for f in files if "video" in str(f.get("mimetype") or "").lower()
              or str(f.get("download") or "").lower().endswith((".mp4", ".mov", ".mpeg", ".webm"))]
    if not videos:
        return None
    mp4 = [f for f in videos if str(f.get("download")).lower().endswith(".mp4")]
    return (mp4 or videos)[0]


class LocSource(Source):
    name = "loc"
    kinds = ("video",)
    description = "Library of Congress (solo ítems en dominio público descargables)"

    def search(self, q: SearchQuery, ctx: SearchContext) -> list[MediaCandidate]:
        if "video" not in q.kinds or not q.text:
            return []
        n = ctx.shared.get("loc_n", 0)
        if n >= 3:
            return []
        ctx.shared["loc_n"] = n + 1
        data = ctx.http.get_json("https://www.loc.gov/film-and-videos/",
                                 params={"q": q.text, "fo": "json", "c": 5},
                                 label=f"loc:{q.text[:40]}")
        out = []
        details = 0
        for item in data.get("results") or []:
            rights = _rights(item.get("rights"))
            resources = item.get("resources")
            if (not rights or not _is_pd(rights) or not _video_file(resources)) and details < 3:
                details += 1
                try:
                    full = ctx.http.get_json(_item_json(item.get("id") or ""), label="loc:item")
                except Exception:
                    continue
                rights = rights or _rights((full.get("item") or {}).get("rights") or full.get("rights"))
                resources = full.get("resources") or resources
                item = {**item, **(full.get("item") or {})}
            if not _is_pd(rights):
                continue
            vid = _video_file(resources)
            if not vid:
                continue
            title = item.get("title") or "Library of Congress"
            if isinstance(title, list):
                title = title[0]
            date = _date(item.get("date"))
            page = (item.get("id") or vid.get("detailUrl") or "").replace("http://", "https://")
            key = urlparse(page).path.strip("/").split("/")[-1] or title[:24]
            out.append(MediaCandidate(
                id=f"loc:{key}", source="loc", kind="video", title=str(title)[:200], page_url=page,
                description=_rights(item.get("description"))[:400], date=date,
                date_basis="registro de la Biblioteca del Congreso" if date else "",
                original_url=vid["download"], proxy_url=vid["download"], render_url=vid["download"],
                thumb_url=item.get("image_url") or "", creator="Library of Congress", trust_tier="institutional",
                license=License(id="pd", name="Public domain", url="https://www.loc.gov/legal/",
                                author="Library of Congress", credit=rights[:240], source_url=page, verified=True),
                meta={"download": vid["download"]},
            ))
        return out

    def resolve_download(self, c: MediaCandidate, ctx: SearchContext) -> DownloadPlan:
        url = c.meta.get("download") or c.original_url
        if not url:
            raise ValueError("sin archivo descargable")
        return DownloadPlan(url, url, url, "dominio público, Library of Congress")


def _item_json(item_id: str) -> str:
    u = (item_id or "").replace("http://", "https://")
    if not u:
        raise ValueError("sin id")
    if not u.endswith("/"):
        u += "/"
    return u + "?fo=json"


def _date(value) -> str | None:
    text = " ".join(value) if isinstance(value, list) else str(value or "")
    m = re.search(r"\d{4}-\d{2}-\d{2}", text)
    if m:
        return m[0]
    m = re.search(r"\b(18|19|20)\d{2}\b", text)
    return f"{m[0]}-01-01" if m else None
