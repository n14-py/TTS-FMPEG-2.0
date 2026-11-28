"""Pexels / Pixabay: material de stock GENÉRICO. Último recurso y solo ilustrativo.

Nunca se presenta como prueba del acontecimiento: el render lo etiqueta
«IMAGEN ILUSTRATIVA». Requiere clave (ver .env.example).
"""
from __future__ import annotations

from ..models import License, MediaCandidate, SearchQuery
from .base import SearchContext, Source


class PexelsSource(Source):
    name = "pexels"
    kinds = ("video", "image")
    needs_key = "PEXELS_API_KEY"
    description = "Pexels (stock genérico, solo ilustrativo)"

    def search(self, q: SearchQuery, ctx: SearchContext) -> list[MediaCandidate]:
        if q.purpose != "generico":
            return []
        hdr = {"Authorization": self.settings.pexels_api_key}
        out = []
        if "video" in q.kinds:
            data = ctx.http.get_json("https://api.pexels.com/videos/search", params={"query": q.text, "per_page": 6,
                                     "orientation": "landscape"}, headers=hdr, label=f"pexels:{q.text[:30]}")
            for v in data.get("videos", []):
                files = sorted([f for f in v.get("video_files", []) if f.get("file_type") == "video/mp4"],
                               key=lambda f: f.get("width") or 0)
                if not files:
                    continue
                small = next((f for f in files if (f.get("width") or 0) >= 640), files[0])
                best = next((f for f in reversed(files) if (f.get("width") or 0) <= 1920), files[-1])
                out.append(MediaCandidate(
                    id=f"pexels:{v['id']}", source="pexels", kind="video", title=f"Pexels {v['id']}",
                    page_url=v.get("url", ""), duration=v.get("duration"), width=v.get("width"), height=v.get("height"),
                    proxy_url=small["link"], render_url=best["link"], original_url=best["link"],
                    thumb_url=v.get("image", ""), creator=(v.get("user") or {}).get("name", ""), trust_tier="community",
                    license=License(id="platform-free", name="Pexels License", url="https://www.pexels.com/license/",
                                    author=(v.get("user") or {}).get("name", ""), source_url=v.get("url", ""), verified=True),
                ))
        return out
