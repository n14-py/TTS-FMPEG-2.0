"""OCR (RapidOCR/ONNX, CPU) para leer rótulos, logos de cadenas y textos en pantalla."""
from __future__ import annotations

import re
from pathlib import Path

from ..util.text import norm

_engine = None

# Cadenas de terceros: si aparecen, el plano es un reportaje ajeno y se descarta entero.
# No se tapa su marca para reutilizarlo. Un rótulo inferior en material YA autorizado
# (dominio público / CC BY) sí se recorta y se reemplaza por nuestro crédito.
BROADCASTERS = [
    "cnn", "bbc", "fox news", "msnbc", "nbc news", "abc news", "cbs news", "sky news", "al jazeera", "euronews",
    "france 24", "dw news", "telemundo", "univision", "telesur", "c5n", "tve", "nhk", "cctv", "cgtn",
    "bloomberg", "reuters", "associated press", "afp", "newsmax", "cnbc", "globo", "record news", "telefe",
    "canal 13", "tv azteca", "televisa", "noticias caracol", "cnn en espanol", "ntn24", "wion", "i24news",
]
BREAKING = ["breaking news", "breaking", "ultima hora", "en vivo", "live", "alerta", "noticias", "exclusive"]
AD_CUES = ["subscribe", "suscribete", "sponsored", "patrocinado", "oferta", "buy now", "compra", "descuento",
           "free shipping", "shop now", "advertisement", "publicidad", "download the app"]


def _get():
    global _engine
    if _engine is None:
        from rapidocr_onnxruntime import RapidOCR
        _engine = RapidOCR()
    return _engine


def available() -> bool:
    try:
        import rapidocr_onnxruntime  # noqa: F401
        return True
    except Exception:
        return False


def read(path: Path) -> list[dict]:
    res, _ = _get()(str(path))
    out = []
    for box, text, conf in (res or []):
        try:
            conf = float(conf)
        except (TypeError, ValueError):
            continue
        if conf >= 0.55 and text.strip():
            ys = [p[1] for p in box]
            out.append({"text": text.strip(), "conf": round(conf, 2), "y": round(min(ys), 1), "y2": round(max(ys), 1)})
    return out


def flags(items: list[dict], frame_h: float = 360.0) -> dict:
    """Marca marcas de medios, textos de última hora, publicidad y densidad de texto."""
    joined = " " + norm(" ".join(i["text"] for i in items)) + " "
    brands = [b for b in BROADCASTERS if (" " + b + " ") in joined]
    brk = [b for b in BREAKING if (" " + b + " ") in joined]
    ad = [a for a in AD_CUES if a in joined]
    url = bool(re.search(r"\b(www\.|\.com\b|\.net\b|\.tv\b)", " ".join(i["text"].lower() for i in items)))
    lower_third = any(i["y"] > frame_h * 0.62 and len(i["text"]) >= 6 for i in items)
    chars = sum(len(i["text"]) for i in items)
    return {"brands": brands, "breaking": brk, "ad": ad, "url": url, "lower_third": lower_third, "chars": chars}
