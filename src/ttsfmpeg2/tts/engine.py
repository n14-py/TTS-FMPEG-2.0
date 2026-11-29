"""Voz con Microsoft Edge (edge-tts) y marcas de palabra para los subtítulos."""
from __future__ import annotations

import asyncio
from pathlib import Path

import edge_tts


async def _synth(text: str, voice: str, rate: str, dest: Path) -> list[dict]:
    comm = edge_tts.Communicate(text, voice, rate=rate, boundary="WordBoundary")
    audio = bytearray()
    marks = []
    async for chunk in comm.stream():
        if chunk["type"] == "audio":
            audio += chunk["data"]
        elif chunk["type"] == "WordBoundary":
            marks.append({"t": chunk["offset"] / 1e7, "d": chunk["duration"] / 1e7, "text": chunk["text"]})
    if not audio:
        raise RuntimeError("edge-tts no devolvió audio")
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(audio)
    return marks


def synthesize(text: str, dest: Path, voice: str, rate: str = "+0%") -> list[dict]:
    return asyncio.run(_synth(text, voice, rate, dest))


def cues(marks: list[dict], width: int = 46) -> list[tuple[float, float, str]]:
    """Agrupa palabras en líneas de subtítulo."""
    lines, cur, start, last = [], [], None, 0.0
    for m in marks:
        if start is None:
            start = m["t"]
        piece = " ".join(x["text"] for x in cur + [m])
        if cur and (len(piece) > width or m["t"] - last > 0.45):
            lines.append((start, last + 0.08, " ".join(x["text"] for x in cur)))
            cur, start = [m], m["t"]
        else:
            cur.append(m)
        last = m["t"] + m["d"]
    if cur and start is not None:
        lines.append((start, max(last, start + 0.2), " ".join(x["text"] for x in cur)))
    return lines


def ass_time(t: float) -> str:
    t = max(0.0, t)
    cs = int(round(t * 100))
    s, cs = divmod(cs, 100)
    m, s = divmod(s, 60)
    h, m = divmod(m, 60)
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


def write_ass(path: Path, marks: list[dict], margin_v: int = 150) -> Path:
    body = ["[Script Info]", "ScriptType: v4.00+", "PlayResX: 1280", "PlayResY: 720", "",
            "[V4+ Styles]",
            "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, "
            "Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, "
            "Shadow, Alignment, MarginL, MarginR, MarginV, Encoding",
            f"Style: Default,DejaVu Sans,40,&H00FFFFFF,&H000000FF,&H00000000,&H64000000,0,0,0,0,100,100,0,0,1,2,0,2,40,40,{margin_v},1",
            "", "[Events]", "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text"]
    for a, b, text in cues(marks):
        safe = text.replace("{", "(").replace("}", ")")
        body.append(f"Dialogue: 0,{ass_time(a)},{ass_time(b)},Default,,0,0,0,,{safe}")
    path.write_text("\n".join(body), encoding="utf-8")
    return path
