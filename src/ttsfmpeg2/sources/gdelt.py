"""GDELT DOC 2.0: descubrimiento de cobertura periodística mundial (artículos,
idiomas, dominios, fechas). NO aporta material reproducible: sirve para
corroborar el acontecimiento y su fecha. Límite público: ~1 petición / 5 s.
"""
from __future__ import annotations

from ..models import License, MediaCandidate, SearchQuery
from .base import SearchContext, Source

API = "https://api.gdeltproject.org/api/v2/doc/doc"


class GdeltSource(Source):
    name = "gdelt"
    kinds = ("article",)
    description = "GDELT DOC 2.0 (cobertura mundial; corroboración, no material)"

    def search(self, q: SearchQuery, ctx: SearchContext) -> list[MediaCandidate]:
        if q.purpose not in ("evento", "persona") or ctx.shared.get("gdelt_calls", 0) >= 2:
            return []
        ctx.shared["gdelt_calls"] = ctx.shared.get("gdelt_calls", 0) + 1
        params = {"query": q.text, "mode": "artlist", "maxrecords": 20, "format": "json", "sort": "hybridrel"}
        if q.date:
            d = q.date.replace("-", "")
            params.update(startdatetime=d + "000000", enddatetime=d + "235959")
        else:
            params["timespan"] = "3months"
        r = ctx.http.get(API, params=params, label=f"gdelt:{q.text[:40]}", retries=2)
        try:
            if r.status_code != 200 or not r.text.strip().startswith("{"):
                ctx.emit("warning", f"GDELT no devolvió JSON (HTTP {r.status_code})")
                return []
            data = r.json()
        finally:
            r.close()
        out = []
        for a in data.get("articles", []):
            seen = a.get("seendate", "")
            date = f"{seen[:4]}-{seen[4:6]}-{seen[6:8]}" if len(seen) >= 8 else None
            out.append(MediaCandidate(
                id=f"gdelt:{abs(hash(a['url'])) % 10**12}", source="gdelt", kind="article",
                title=a.get("title", "")[:240], page_url=a["url"], date=date, date_basis="GDELT seendate",
                language=a.get("language", ""), creator=a.get("domain", ""), trust_tier="unknown",
                license=License(id="unknown", name="Artículo de terceros (solo referencia)", source_url=a["url"]),
                meta={"domain": a.get("domain"), "country": a.get("sourcecountry")}, discovery_only=True,
            ))
        return out
