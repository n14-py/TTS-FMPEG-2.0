"""Narración solo con el texto de la noticia y los hechos ya citados del expediente."""
from __future__ import annotations

import re

from ..models import Dossier, NewsItem
from ..util.text import sentences


def chunks(news: NewsItem, dossier: Dossier) -> list[dict]:
    raw = sentences(news.body.strip() or news.title) or [news.title]
    parts, buf = [], ""
    limit = 220 if news.format_hint == "urgente" else 200
    for sent in raw:
        if buf and len(buf) + len(sent) > limit:
            parts.append(buf)
            buf = sent
        else:
            buf = (buf + " " + sent).strip()
    if buf:
        parts.append(buf)
    cap = 2 if news.format_hint == "urgente" else 5
    parts = parts[:cap] or [news.title]
    out = [{"role": "gancho" if i == 0 else "desarrollo", "text": p} for i, p in enumerate(parts)]
    for fact in dossier.event.facts[:1]:
        if fact.text and fact.text not in (news.body or ""):
            src = f" Según {fact.source_name}." if fact.source_name else ""
            out.append({"role": "datos", "text": fact.text.rstrip(".") + "." + src})
    if news.format_hint == "cronologia" and dossier.event.date_start:
        out.append({"role": "cronologia",
                    "text": f"La fecha de referencia es el {dossier.event.date_start}. {dossier.event.date_basis}."})
    return out[:6]


def indicator(news: NewsItem) -> tuple[str, str] | None:
    """Cifra que ya está escrita en la noticia, para una placa. No calcula nada nuevo."""
    text = f"{news.title}. {news.body}"
    for sent in sentences(text) or [text]:
        m = re.search(r"(\d+(?:[.,]\d+)?)\s*%", sent)
        if m:
            return m[1].replace(".", ",") + "%", sent.strip()[:110]
        m = re.search(r"magnitud(?:\s+de)?\s+(\d+(?:[.,]\d+)?)", sent, re.I)
        if m:
            return "M " + m[1].replace(".", ","), sent.strip()[:110]
    return None
