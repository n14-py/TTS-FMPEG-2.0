"""YouTube: SOLO descubrimiento y corroboración. Jamás se descarga.

Los Términos de YouTube y sus Developer Policies prohíben descargar, almacenar
en caché o reproducir offline contenido audiovisual sin autorización escrita,
incluso con licencia CC BY. Estos candidatos son `discovery_only`; el sistema
intenta encontrar un espejo con licencia abierta (`find_commons_mirror`).
"""
from __future__ import annotations

import os
import re
import xml.etree.ElementTree as ET
from pathlib import Path

import yaml

from ..models import License, MediaCandidate, SearchQuery
from ..util.text import norm, tokens
from .base import SearchContext, Source

NS = {"a": "http://www.w3.org/2005/Atom", "yt": "http://www.youtube.com/xml/schemas/2015",
      "m": "http://search.yahoo.com/mrss/"}
FEED = "https://www.youtube.com/feeds/videos.xml"
API_SEARCH = "https://www.googleapis.com/youtube/v3/search"


def _channels(settings) -> list[dict]:
    path = os.environ.get("OFFICIAL_CHANNELS_FILE") or str(Path(__file__).resolve().parent.parent / "data" / "official_channels.yml")
    try:
        return (yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}).get("channels", [])
    except OSError:
        return []


def _yt_license() -> License:
    return License(id="platform-tos", name="YouTube (Términos del servicio: sin descarga)",
                   url="https://www.youtube.com/t/terms", verified=True)


class YouTubeOfficialSource(Source):
    name = "youtube_official"
    kinds = ("video",)
    description = "Canales oficiales de YouTube vía RSS (solo descubrimiento)"

    def search(self, q: SearchQuery, ctx: SearchContext) -> list[MediaCandidate]:
        if "video" not in q.kinds:
            return []
        qtok = set(tokens(q.text))
        out: list[MediaCandidate] = []
        for ch in _channels(self.settings):
            cache_key = f"yt_feed_{ch['id']}"
            if cache_key not in ctx.shared:
                try:
                    ctx.shared[cache_key] = ctx.http.get_text(FEED, params={"channel_id": ch["id"]},
                                                              label=f"youtube-rss:{ch['name']}")
                except Exception as exc:
                    ctx.emit("warning", f"RSS {ch['name']}: {exc}")
                    ctx.shared[cache_key] = ""
            xml = ctx.shared[cache_key]
            if not xml:
                continue
            root = ET.fromstring(xml)
            for e in root.findall("a:entry", NS):
                title = (e.findtext("a:title", "", NS) or "").strip()
                vid = e.findtext("yt:videoId", "", NS)
                pub = (e.findtext("a:published", "", NS) or "")[:10]
                desc = e.findtext("m:group/m:description", "", NS) or ""
                overlap = qtok & set(tokens(title + " " + desc))
                if len(overlap) < max(2, len(qtok) // 3):
                    continue
                out.append(MediaCandidate(
                    id=f"youtube:{vid}", source="youtube_official", kind="video", title=title,
                    page_url=f"https://www.youtube.com/watch?v={vid}", description=desc[:400], date=pub,
                    date_basis="fecha de publicación en YouTube", creator=ch["name"], trust_tier="official",
                    thumb_url=e.find("m:group/m:thumbnail", NS).get("url") if e.find("m:group/m:thumbnail", NS) is not None else "",
                    license=_yt_license(), discovery_only=True,
                    meta={"video_id": vid, "channel": ch["name"], "license_hint": ch.get("license_hint", "")},
                ))
        return out


class YouTubeSearchSource(Source):
    name = "youtube_search"
    kinds = ("video",)
    needs_key = "YOUTUBE_API_KEY"
    description = "YouTube Data API v3 search.list con videoLicense=creativeCommon (solo descubrimiento)"

    def search(self, q: SearchQuery, ctx: SearchContext) -> list[MediaCandidate]:
        if "video" not in q.kinds:
            return []
        params = {"part": "snippet", "q": q.text, "type": "video", "videoLicense": "creativeCommon",
                  "maxResults": 10, "key": self.settings.youtube_api_key}
        if q.date:
            params["publishedAfter"] = q.date + "T00:00:00Z"
        data = ctx.http.get_json(API_SEARCH, params=params, label=f"youtube-api:{q.text[:40]}")
        out = []
        for it in data.get("items", []):
            sn = it["snippet"]
            vid = it["id"]["videoId"]
            out.append(MediaCandidate(
                id=f"youtube:{vid}", source="youtube_search", kind="video", title=sn["title"],
                page_url=f"https://www.youtube.com/watch?v={vid}", description=sn.get("description", "")[:400],
                date=sn.get("publishedAt", "")[:10], date_basis="publishedAt", creator=sn.get("channelTitle", ""),
                thumb_url=(sn.get("thumbnails", {}).get("medium") or {}).get("url", ""),
                license=License(id="platform-tos", name="CC BY declarado en YouTube; descarga prohibida por ToS",
                                url="https://www.youtube.com/t/terms", verified=True),
                discovery_only=True, meta={"video_id": vid, "channel_id": sn.get("channelId")},
            ))
        return out


def find_commons_mirror(video_id: str, ctx: SearchContext) -> dict | None:
    """Busca en Commons un archivo cuyo origen sea este video de YouTube.
    Devuelve {title, page_url, pageid} solo si la descripción/crédito contiene el id."""
    from .commons import API
    params = {"action": "query", "format": "json", "list": "search", "srnamespace": 6, "srlimit": 5,
              "srsearch": f'insource:"{video_id}"'}
    data = ctx.http.get_json(API, params=params, label=f"commons-mirror:{video_id}")
    hits = (data.get("query") or {}).get("search", [])
    for h in hits:
        info = ctx.http.get_json(API, params={"action": "query", "format": "json", "pageids": h["pageid"],
                                              "prop": "revisions", "rvprop": "content", "rvslots": "main"},
                                 label="commons-mirror:verify")
        page = next(iter(info["query"]["pages"].values()))
        text = page.get("revisions", [{}])[0].get("slots", {}).get("main", {}).get("*", "")
        if video_id in text:
            return {"title": h["title"], "pageid": h["pageid"]}
    return None
