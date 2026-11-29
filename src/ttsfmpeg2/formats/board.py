"""Arma el storyboard: metraje verificado, fotos con licencia y gráficos propios."""
from __future__ import annotations

from pathlib import Path

from ..graphics import make
from ..models import ClipChoice, Dossier, NewsItem, Scene, Storyboard, VisualItem
from ..script.narration import chunks, indicator


def build(news: NewsItem, dossier: Dossier, clips: list[ClipChoice], images: list[ClipChoice],
          gfx: Path, http, settings) -> Storyboard:
    gfx.mkdir(parents=True, exist_ok=True)
    brand = settings.brand_name
    parts = chunks(news, dossier)
    clips_v: list[VisualItem] = []
    for c in clips:
        if not c.path:
            continue
        clips_v.append(VisualItem("clip", c.id, {
            "path": c.path, "ss": c.start, "dur": max(0.5, c.end - c.start), "cover": c.treatment == "cover_lower",
            "kind": c.label or "evento",
        }, c.visual_kind or "evento", c.label, c.credit))
    # Cada tramo es un video: metraje con licencia, o un video propio con movimiento.
    # Una foto quieta no entra en el corte: eso es lo que las plataformas tratan como pase de diapositivas.
    scenes = []
    for i, part in enumerate(parts):
        if clips_v:
            vis = clips_v.pop(0)
        else:
            vis = _motion(i, news, dossier, part["text"], brand)
        scenes.append(Scene(id=f"s{i:02d}", role=part["role"], narration=part["text"], visuals=[vis],
                            lower_third=news.title if i == 0 else ""))
    while sum(s.visuals[0].type in ("clip", "motion") for s in scenes) < 2:
        vis = _motion(len(scenes), news, dossier, news.title, brand)
        scenes.append(Scene(id=f"s{len(scenes):02d}", role="desarrollo", narration=news.title, visuals=[vis]))
    lines = _credit_lines(scenes)
    card = make.credits_card(gfx / "creditos.png", brand, lines)
    own = not any(s.visuals[0].type == "clip" for s in scenes)
    cierre = ("Este video está hecho con piezas propias. No hay imágenes del acontecimiento."
              if own else
              "Estas son las fuentes de las imágenes. La atribución se mantiene.")
    scenes.append(Scene(id=f"s{len(scenes):02d}", role="cierre", narration=cierre,
                        visuals=[VisualItem("graphic", "creditos", {"path": str(card)}, "grafico", "grafico",
                                            "Gráfico propio de Noticias.lat")]))
    fmt = news.format_hint or "informe"
    return Storyboard(news_id=news.id, format=fmt, theme="noticias", title=news.title, scenes=scenes,
                      credits=[{"line": ln} for ln in lines],
                      notes=["Los gráficos propios no se presentan como fotografías del acontecimiento."])


def _motion(i: int, news: NewsItem, dossier: Dossier, line: str, brand: str) -> VisualItem:
    styles = ("apertura", "puntos", "fecha")
    people = []
    for person in dossier.people:
        if person.ambiguous:
            continue
        name = person.label or person.text
        if name and name not in people:
            people.append(name)
    ind = indicator(news)
    return VisualItem(
        "motion", f"motion-{i}", {
            "style": styles[i % 3],
            "brand": brand,
            "kicker": _kicker(news),
            "title": news.title,
            "line": line,
            "value": ind[0] if ind else "",
            "people": people[:3],
            "place": dossier.event.place or "",
            "date": dossier.event.date_start or "",
            "kind": "motion",
        }, "grafico", "motion", "Video propio de Noticias.lat. No es una imagen del acontecimiento.",
    )


def _graphics(news, dossier: Dossier, gfx: Path, http, brand: str) -> list[VisualItem]:
    out = []
    ind = indicator(news)
    if ind and news.format_hint != "urgente":
        path = make.indicator_card(gfx / "dato.png", brand, ind[0], ind[1])
        out.append(VisualItem("graphic", "dato", {"path": str(path)}, "grafico", "grafico",
                              "Cifra del texto de la noticia"))
    if _wants_map(news, dossier) and dossier.event.coords:
        lat, lon = dossier.event.coords
        zoom = 8 if dossier.event.kind == "earthquake" else 5
        path = make.map_card(gfx / "mapa.png", http, lat, lon, dossier.event.place or news.title, brand, zoom)
        if path:
            out.append(VisualItem("map", "mapa", {"path": str(path)}, "grafico", "grafico", "© OpenStreetMap"))
    if news.format_hint == "cronologia" and dossier.event.date_start:
        path = make.timeline_card(gfx / "tiempo.png", brand, dossier.event.date_start, news.title,
                                  dossier.event.date_basis)
        out.append(VisualItem("graphic", "tiempo", {"path": str(path)}, "grafico", "grafico", "Gráfico propio"))
    return out


def _wants_map(news: NewsItem, dossier: Dossier) -> bool:
    return news.format_hint in ("internacional", "cronologia") or dossier.event.kind in ("earthquake", "war", "disaster")


def _map_line(dossier: Dossier) -> str:
    where = dossier.event.place or "el lugar del acontecimiento"
    return f"El lugar de referencia es {where}."


def _kicker(news: NewsItem) -> str:
    return {"urgente": "URGENTE", "cronologia": "CRONOLOGÍA", "explicativo": "CLAVES",
            "internacional": "INTERNACIONAL", "datos": "DATOS"}.get(news.format_hint or "", "INFORME")


def _credit_lines(scenes: list[Scene]) -> list[str]:
    """Solo lo que el video muestra. Un candidato descartado no aparece en los créditos."""
    lines, seen = [], set()
    for scene in scenes:
        for vis in scene.visuals:
            if vis.type == "graphic" or not vis.credit or vis.credit in seen:
                continue
            seen.add(vis.credit)
            lines.append(vis.credit)
    return lines or ["Sin material externo: solo gráficos propios de Noticias.lat."]
