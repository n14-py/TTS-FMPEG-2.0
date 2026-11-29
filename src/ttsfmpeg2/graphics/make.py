"""Gráficos propios (nunca se presentan como una foto del acontecimiento) y la barra de crédito."""
from __future__ import annotations

import math
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

W, H = 1280, 720
BG = (14, 21, 37)
PANEL = (22, 32, 54)
INK = (244, 247, 251)
MUTED = (154, 166, 189)
GOLD = (232, 185, 49)
RED = (200, 29, 37)
_BUNDLED = Path(__file__).resolve().parent / "fonts"


def font_dir() -> Path | None:
    """Carpeta con DejaVu, para las placas y para los subtítulos de ffmpeg."""
    if (_BUNDLED / "DejaVuSans.ttf").is_file():
        return _BUNDLED
    return None


def font_path(bold: bool = False) -> Path:
    name = "DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf"
    bundled = _BUNDLED / name
    if bundled.is_file():
        return bundled
    windows = Path("C:/Windows/Fonts") / ("arialbd.ttf" if bold else "arial.ttf")
    linux = Path("/usr/share/fonts/truetype/dejavu") / name
    mac = Path("/System/Library/Fonts/Supplemental") / ("Arial Bold.ttf" if bold else "Arial.ttf")
    for candidate in (linux, windows, mac):
        if candidate.is_file():
            return candidate
    raise OSError(f"no hay fuente para dibujar el texto ({name})")


def font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(font_path(bold)), size)


def _wrap(draw: ImageDraw.ImageDraw, text: str, fnt, width: int) -> list[str]:
    lines, cur = [], ""
    for word in (text or "").split():
        trial = (cur + " " + word).strip()
        if draw.textlength(trial, font=fnt) <= width:
            cur = trial
        else:
            if cur:
                lines.append(cur)
            cur = word
    if cur:
        lines.append(cur)
    return lines


def _base(brand: str) -> tuple[Image.Image, ImageDraw.ImageDraw]:
    im = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(im)
    d.rectangle((0, 0, W, 8), fill=RED)
    d.text((64, 36), brand, font=font(22, True), fill=GOLD)
    return im, d


def title_card(path: Path, brand: str, headline: str, kicker: str = "") -> Path:
    im, d = _base(brand)
    d.text((64, 160), (kicker or "INFORME").upper(), font=font(28, True), fill=GOLD)
    y = 210
    for line in _wrap(d, headline, font(54, True), W - 128)[:3]:
        d.text((64, y), line, font=font(54, True), fill=INK)
        y += 68
    d.text((64, 548), "Gráfico propio · no es una imagen del acontecimiento", font=font(22), fill=MUTED)
    path.parent.mkdir(parents=True, exist_ok=True)
    im.save(path)
    return path


def indicator_card(path: Path, brand: str, value: str, caption: str) -> Path:
    im, d = _base(brand)
    d.text((64, 150), "DATO DE LA NOTICIA", font=font(28, True), fill=GOLD)
    d.text((64, 230), value, font=font(140, True), fill=INK)
    y = 400
    for line in _wrap(d, caption, font(32), W - 128)[:2]:
        d.text((64, y), line, font=font(32), fill=MUTED)
        y += 42
    d.text((64, 548), "Cifra tomada del texto de la noticia · gráfico propio", font=font(22), fill=MUTED)
    path.parent.mkdir(parents=True, exist_ok=True)
    im.save(path)
    return path


def timeline_card(path: Path, brand: str, when: str, headline: str, basis: str) -> Path:
    im, d = _base(brand)
    d.text((64, 150), "LÍNEA DE TIEMPO", font=font(28, True), fill=GOLD)
    d.line((80, 360, W - 80, 360), fill=GOLD, width=4)
    d.ellipse((W // 2 - 16, 344, W // 2 + 16, 376), fill=RED)
    d.text((64, 230), when or "fecha no precisada", font=font(54, True), fill=INK)
    y = 420
    for line in _wrap(d, headline, font(32), W - 128)[:2]:
        d.text((64, y), line, font=font(32), fill=MUTED)
        y += 42
    if basis:
        d.text((64, 548), basis[:110], font=font(22), fill=MUTED)
    path.parent.mkdir(parents=True, exist_ok=True)
    im.save(path)
    return path


def credits_card(path: Path, brand: str, lines: list[str]) -> Path:
    im, d = _base(brand)
    d.text((64, 110), "CRÉDITOS", font=font(28, True), fill=GOLD)
    y = 168
    for line in lines[:6]:
        wrapped = _wrap(d, line, font(24), W - 128)[:2]
        if y + 34 * len(wrapped) > 520:
            break
        for part in wrapped:
            d.text((64, y), part, font=font(24), fill=INK)
            y += 34
        y += 8
    d.text((64, 548), "Las marcas de agua de origen no se eliminan.", font=font(22), fill=MUTED)
    path.parent.mkdir(parents=True, exist_ok=True)
    im.save(path)
    return path


def map_card(path: Path, http, lat: float, lon: float, label: str, brand: str, zoom: int = 5) -> Path | None:
    """Mapa con teselas de OpenStreetMap y atribución. None si las teselas no llegan."""
    n = 2 ** zoom
    xf = (lon + 180.0) / 360.0 * n
    lat_r = math.radians(max(-85, min(85, lat)))
    yf = (1 - math.log(math.tan(lat_r) + 1 / math.cos(lat_r)) / math.pi) / 2 * n
    cx, cy = int(xf), int(yf)
    canvas = Image.new("RGB", (256 * 3, 256 * 3), PANEL)
    try:
        for dy in range(3):
            for dx in range(3):
                tx, ty = cx - 1 + dx, cy - 1 + dy
                if not (0 <= tx < n and 0 <= ty < n):
                    continue
                dest = path.parent / f"tile_{zoom}_{tx}_{ty}.png"
                http.download(f"https://tile.openstreetmap.org/{zoom}/{tx}/{ty}.png", dest, 2_000_000,
                              label="osm-tile")
                canvas.paste(Image.open(dest).convert("RGB"), (dx * 256, dy * 256))
    except Exception:
        return None
    px, py = int((xf - (cx - 1)) * 256), int((yf - (cy - 1)) * 256)
    d = ImageDraw.Draw(canvas)
    d.ellipse((px - 14, py - 14, px + 14, py + 14), fill=RED, outline=INK, width=3)
    im, top = _base(brand)
    map_im = canvas.resize((W - 128, 430))
    im.paste(map_im, (64, 110))
    top.text((64, 560), label[:80], font=font(28, True), fill=INK)
    top.text((64, H - 70), "Mapa © OpenStreetMap · gráfico propio, no es una foto del hecho", font=font(22), fill=MUTED)
    path.parent.mkdir(parents=True, exist_ok=True)
    im.save(path)
    return path


def overlay(path: Path, brand: str, kind: str, credit: str, cover: bool = False) -> Path:
    """Barra transparente. Si cover, la franja inferior tapa el rótulo ajeno y muestra el crédito."""
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((36, 28, 36 + 18 + int(d.textlength(brand, font=font(20, True))) + 18, 68), radius=6, fill=(*RED, 230))
    d.text((54, 36), brand, font=font(20, True), fill=(*INK, 255))
    bar_h = 118 if cover else 96
    d.rectangle((0, H - bar_h, W, H), fill=(8, 12, 24, 220 if cover else 180))
    d.rectangle((0, H - bar_h, 8, H), fill=(*RED, 255))
    d.text((28, H - bar_h + 12), kind[:28], font=font(22, True), fill=(*GOLD, 255))
    y = H - bar_h + (48 if cover else 36)
    for line in _wrap(d, credit, font(18), W - 56)[:2]:
        d.text((28, y), line, font=font(18), fill=(*INK, 255))
        y += 24
    path.parent.mkdir(parents=True, exist_ok=True)
    im.save(path)
    return path


_KIND = {
    "event_footage": "EVENTO", "official_speech": "DISCURSO OFICIAL", "evento": "EVENTO",
    "archivo": "ARCHIVO", "ilustrativo": "ILUSTRATIVO", "grafico": "GRÁFICO", "documento": "DOCUMENTO",
    "motion": "VIDEO PROPIO",
}


def kind_label(label: str) -> str:
    return _KIND.get(label or "", (label or "EVENTO").upper())
