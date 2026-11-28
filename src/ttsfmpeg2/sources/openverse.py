"""Openverse (Automattic/WordPress): metabuscador de imágenes con licencias abiertas.
Se filtra en origen a licencias que permiten uso comercial y modificación.
"""
from __future__ import annotations

from ..licensing.policy import normalize_license, trust_tier
from ..models import License, MediaCandidate, SearchQuery
from .base import SearchContext, Source

API = "https://api.openverse.org/v1/images/"


class OpenverseSource(Source):
    name = "openverse"
    kinds = ("image",)
    description = "Openverse (imágenes con licencias abiertas)"

    def search(self, q: SearchQuery, ctx: SearchContext) -> list[MediaCandidate]:
        if "image" not in q.kinds:
            return []
        params = {"q": q.text, "page_size": min(ctx.settings.max_results_per_query, 20),
                  "license_type": "commercial,modification", "mature": "false"}
        data = ctx.http.get_json(API, params=params, label=f"openverse:{q.text[:40]}")
        out = []
        for r in data.get("results", []):
            lic = r.get("license", "")
            name = f"CC {lic.upper()} {r.get('license_version', '')}".strip() if lic not in ("cc0", "pdm") else lic
            url = r.get("license_url", "")
            lid, lname = normalize_license(name if lic not in ("cc0", "pdm") else ("CC0" if lic == "cc0" else "Public Domain Mark"), url)
            creator = r.get("creator") or ""
            page = r.get("foreign_landing_url") or ""
            out.append(MediaCandidate(
                id=f"openverse:{r['id']}", source="openverse", kind="image", title=(r.get("title") or "sin título")[:200],
                page_url=page, description=" ".join(t.get("name", "") for t in (r.get("tags") or [])[:12]),
                width=r.get("width"), height=r.get("height"), original_url=r.get("url", ""),
                proxy_url=r.get("url", ""), render_url=r.get("url", ""), thumb_url=r.get("thumbnail", ""),
                creator=creator[:160], trust_tier=trust_tier(creator, "", page, []),
                license=License(id=lid, name=lname, url=url, author=creator[:160],
                                credit=(r.get("attribution") or "")[:240], source_url=page, verified=bool(url)),
                meta={"provider": r.get("provider"), "source": r.get("source")},
            ))
        return out
