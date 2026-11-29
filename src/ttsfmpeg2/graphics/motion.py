"""Videos propios con movimiento. No son fotos del acontecimiento ni material de otra cadena."""
from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw

from ..util.proc import run
from . import make

_STYLES = ("apertura", "puntos", "fecha")


def render(params: dict, dest: Path, dur: float, fps: int) -> Path:
    """Escribe un MP4 del largo de la narración. El movimiento está dibujado cuadro a cuadro."""
    gen = 12
    frames = max(gen, int(max(0.8, dur) * gen))
    folder = dest.parent / "motion_frames"
    folder.mkdir(parents=True, exist_ok=True)
    for i in range(frames):
        _frame(params, i / max(1, frames - 1)).save(folder / f"{i:04d}.jpg", quality=82)
    cmd = ["ffmpeg", "-y", "-framerate", str(gen), "-i", str(folder / "%04d.jpg"),
           "-vf", f"fps={fps},format=yuv420p", "-r", str(fps), "-t", f"{dur:.3f}",
           "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
           "-an", str(dest)]
    res = run(cmd, timeout=180, label="motion")
    if not res.ok or not dest.exists():
        raise RuntimeError(f"no se pudo generar el video propio: {res.stderr[-400:]}")
    return dest


def _frame(params: dict, p: float) -> Image.Image:
    brand = params.get("brand") or "NOTICIAS.LAT"
    im, d = make._base(brand)
    style = params.get("style") if params.get("style") in _STYLES else "apertura"
    if style == "puntos":
        _puntos(d, params, p)
    elif style == "fecha":
        _fecha(d, params, p)
    else:
        _apertura(d, params, p)
    d.text((64, 548), "Video propio · no es una imagen del acontecimiento", font=make.font(22), fill=make.MUTED)
    return im


def _ease(p: float) -> float:
    p = min(1.0, max(0.0, p))
    return 1 - (1 - p) ** 3


def _apertura(d: ImageDraw.ImageDraw, params: dict, p: float) -> None:
    d.text((64, 140), (params.get("kicker") or "INFORME").upper(), font=make.font(28, True), fill=make.GOLD)
    lines = make._wrap(d, params.get("title") or "", make.font(48, True), make.W - 140)[:3]
    y = 210
    shown = max(1, round(_ease(p) * len(lines) + 0.49)) if lines else 0
    for line in lines[:shown]:
        d.text((64, y), line, font=make.font(48, True), fill=make.INK)
        y += 64
    d.rectangle((64, y + 16, 64 + int(520 * _ease(p)), y + 22), fill=make.GOLD)


def _puntos(d: ImageDraw.ImageDraw, params: dict, p: float) -> None:
    d.text((64, 120), "EN LA NOTICIA", font=make.font(28, True), fill=make.GOLD)
    if params.get("value") and p > 0.08:
        d.text((64, 160), str(params["value"]), font=make.font(72, True), fill=make.INK)
    bits = _bits(params.get("line") or params.get("title") or "")
    y = 250 if params.get("value") else 200
    for i, bit in enumerate(bits):
        if p < (i + 0.2) / (len(bits) + 0.4):
            continue
        d.rectangle((64, y + 6, 74, y + 38), fill=make.RED)
        d.text((96, y), bit, font=make.font(32), fill=make.INK)
        y += 78


def _fecha(d: ImageDraw.ImageDraw, params: dict, p: float) -> None:
    when = params.get("date") or "Fecha de la noticia"
    d.text((64, 150), "CUÁNDO", font=make.font(28, True), fill=make.GOLD)
    d.text((64, 210), when, font=make.font(64, True), fill=make.INK)
    place = (params.get("place") or "").strip()
    if place:
        d.text((64, 310), place[:48], font=make.font(36), fill=make.GOLD)
    x = 64 + int(_ease(p) * 980)
    d.rectangle((64, 390, x, 398), fill=make.RED)
    y = 430
    for name in (params.get("people") or [])[:3]:
        d.text((64, y), str(name)[:42], font=make.font(30, True), fill=make.INK)
        y += 46


def _bits(text: str) -> list[str]:
    words = (text or "").replace(".", " ").split()
    bits, cur = [], ""
    for word in words:
        trial = (cur + " " + word).strip()
        if cur and len(trial) > 42:
            bits.append(cur)
            cur = word
        else:
            cur = trial
        if len(bits) == 3:
            break
    if cur and len(bits) < 4:
        bits.append(cur)
    return bits or ["La noticia"]
