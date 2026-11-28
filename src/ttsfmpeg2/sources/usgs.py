"""USGS Earthquake Catalog (FDSN): datos reales de sismos + ShakeMap y PAGER.

Obra del gobierno de EE. UU.: dominio público. Sirve para (a) confirmar el
acontecimiento con datos instrumentales y (b) generar indicadores y mapas
con cifras verificadas, nunca inventadas.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from ..models import License, MediaCandidate, SearchQuery
from .base import SearchContext, Source

QUERY = "https://earthquake.usgs.gov/fdsnws/event/1/query"


def find_events(http, date: str | None, mag: float | None, coords: list[float] | None = None,
                radius_km: int = 600, window_days: int = 2, limit: int = 20) -> list[dict]:
    """Eventos USGS candidatos para una noticia (por fecha/magnitud/zona)."""
    params: dict = {"format": "geojson", "orderby": "magnitude", "limit": limit}
    if date:
        d = datetime.strptime(date[:10], "%Y-%m-%d").replace(tzinfo=timezone.utc)
        params["starttime"] = (d - timedelta(days=window_days)).strftime("%Y-%m-%d")
        params["endtime"] = (d + timedelta(days=window_days + 1)).strftime("%Y-%m-%d")
    if mag:
        params["minmagnitude"] = max(0.0, mag - 0.6)
        params["maxmagnitude"] = mag + 0.6
    else:
        params["minmagnitude"] = 5.0
    if coords:
        params.update(latitude=coords[0], longitude=coords[1], maxradiuskm=radius_km)
    data = http.get_json(QUERY, params=params, label="usgs:query")
    return data.get("features", [])


def event_detail(http, detail_url: str) -> dict:
    return http.get_json(detail_url, label="usgs:detail")


def summarize(feature: dict) -> dict:
    p = feature["properties"]
    lon, lat, depth = feature["geometry"]["coordinates"][:3]
    t = datetime.fromtimestamp(p["time"] / 1000, tz=timezone.utc)
    return {"id": feature.get("id"), "mag": p.get("mag"), "mag_type": p.get("magType"), "place": p.get("place"),
            "time_utc": t.isoformat(), "date": t.date().isoformat(), "lat": lat, "lon": lon, "depth_km": depth,
            "tsunami": p.get("tsunami"), "alert": p.get("alert"), "felt": p.get("felt"), "sig": p.get("sig"),
            "url": p.get("url"), "detail": p.get("detail"), "title": p.get("title")}


class UsgsSource(Source):
    name = "usgs"
    kinds = ("image", "data", "document")
    description = "USGS: datos instrumentales, ShakeMap y PAGER (dominio público)"

    def applies(self, ctx: SearchContext) -> bool:
        return bool(ctx.dossier and ctx.dossier.event.extra.get("usgs"))

    def search(self, q: SearchQuery, ctx: SearchContext) -> list[MediaCandidate]:
        if ctx.shared.get("usgs_done"):
            return []
        ctx.shared["usgs_done"] = True
        ev = ctx.dossier.event.extra["usgs"]
        lic = License(id="pd", name="Dominio público (obra del gobierno de EE. UU.)",
                      url="https://www.usgs.gov/information-policies-and-instructions/copyrights-and-credits",
                      author="U.S. Geological Survey", source_url=ev["url"], verified=True)
        base = dict(source="usgs", trust_tier="official", creator="U.S. Geological Survey", license=lic,
                    date=ev["date"], date_basis="catálogo USGS")
        out = [MediaCandidate(id=f"usgs:{ev['id']}:data", kind="data", title=ev["title"], page_url=ev["url"],
                              description=f"M{ev['mag']} a {ev['depth_km']:.0f} km de profundidad", meta=ev, **base)]
        try:
            det = event_detail(ctx.http, ev["detail"])
        except Exception as exc:  # el detalle es opcional
            ctx.emit("warning", f"USGS detalle no disponible: {exc}")
            return out
        prods = det.get("properties", {}).get("products", {})
        sm = (prods.get("shakemap") or [None])[0]
        if sm:
            for name, label in (("download/intensity.jpg", "Mapa de intensidad (ShakeMap)"),):
                f = sm["contents"].get(name)
                if f:
                    out.append(MediaCandidate(
                        id=f"usgs:{ev['id']}:shakemap", kind="image", title=f"{label}: {ev['title']}",
                        page_url=ev["url"], original_url=f["url"], proxy_url=f["url"], render_url=f["url"],
                        description="Intensidad instrumental estimada por USGS ShakeMap",
                        meta={"kind": "shakemap"}, **base))
        pg = (prods.get("losspager") or [None])[0]
        if pg and "onepager.pdf" in pg["contents"]:
            out.append(MediaCandidate(
                id=f"usgs:{ev['id']}:pager", kind="document", title=f"PAGER: {ev['title']}", page_url=ev["url"],
                original_url=pg["contents"]["onepager.pdf"]["url"],
                proxy_url=pg["contents"]["onepager.pdf"]["url"], render_url=pg["contents"]["onepager.pdf"]["url"],
                description="Estimación de impacto USGS PAGER (documento oficial)", **base))
        return out
