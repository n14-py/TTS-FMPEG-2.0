"""Federal Register (EE. UU.): documentos oficiales (proclamas, órdenes ejecutivas,
reglas). Obras del gobierno federal: dominio público. API pública sin clave.
"""
from __future__ import annotations

from ..models import License, MediaCandidate, SearchQuery
from .base import SearchContext, Source

API = "https://www.federalregister.gov/api/v1/documents.json"


class FederalRegisterSource(Source):
    name = "federal_register"
    kinds = ("document",)
    description = "Federal Register (documentos oficiales de EE. UU.)"

    def applies(self, ctx: SearchContext) -> bool:
        d = ctx.dossier
        if not d:
            return False
        blob = " ".join([d.headline, d.event.title, d.event.summary] + [e.text for e in d.all_entities()]).lower()
        return any(k in blob for k in ("estados unidos", "ee.uu", "casa blanca", "white house", "united states",
                                       "trump", "biden", "arancel", "tariff", "proclam", "orden ejecutiva"))

    def search(self, q: SearchQuery, ctx: SearchContext) -> list[MediaCandidate]:
        if q.lang != "en" or not q.text or ctx.shared.get("fedreg_n", 0) >= 2:
            return []
        ctx.shared["fedreg_n"] = ctx.shared.get("fedreg_n", 0) + 1
        dated = bool(q.date and len(q.date) == 10)
        out = self._rows(q, ctx, dated)
        if dated and not out:
            out = self._rows(q, ctx, False)
        return out

    def _rows(self, q: SearchQuery, ctx: SearchContext, dated: bool) -> list[MediaCandidate]:
        params = {"conditions[term]": q.text, "per_page": 6, "order": "relevance",
                  "fields[]": ["title", "document_number", "publication_date", "type", "pdf_url", "html_url",
                               "abstract", "agencies", "signing_date"]}
        if q.year:
            params["conditions[publication_date][gte]"] = f"{q.year}-01-01"
            params["conditions[publication_date][lte]"] = f"{q.year + 1}-12-31"
        if dated:
            params["conditions[signing_date][gte]"] = q.date
            params["conditions[signing_date][lte]"] = q.date
        data = ctx.http.get_json(API, params=params, label=f"fedreg:{q.text[:40]}")
        out = []
        for d in data.get("results", []):
            if not d.get("pdf_url"):
                continue
            agencies = ", ".join(a.get("name", "") for a in d.get("agencies", [])[:2])
            out.append(MediaCandidate(
                id=f"fedreg:{d['document_number']}", source="federal_register", kind="document",
                title=d["title"][:240], page_url=d["html_url"], description=(d.get("abstract") or "")[:500],
                date=d.get("signing_date") or d.get("publication_date"), date_basis="Federal Register",
                original_url=d["pdf_url"], proxy_url=d["pdf_url"], render_url=d["pdf_url"],
                creator=agencies or "Federal Register", trust_tier="official",
                license=License(id="pd", name="Dominio público (gobierno federal de EE. UU.)",
                                url="https://www.federalregister.gov/reader-aids/policy/copyright",
                                author=agencies or "Gobierno de EE. UU.", source_url=d["html_url"], verified=True),
                meta={"document_number": d["document_number"], "type": d.get("type")},
            ))
        return out
