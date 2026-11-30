"""Comprueba que el archivo final se puede emitir y que cada plano tiene licencia usable."""
from __future__ import annotations

from pathlib import Path

from ..models import Storyboard
from ..util.proc import ffprobe

_OK = {"allowed", "allowed_with_conditions"}


def check(video: Path, board: Storyboard, license_status: dict[str, str]) -> dict:
    problems = []
    if not video.is_file() or video.stat().st_size < 20_000:
        problems.append("el video final no existe o está vacío")
        return {"ok": False, "problems": problems}
    info = ffprobe(str(video))
    streams = info.get("streams") or []
    if not any(s.get("codec_type") == "video" for s in streams):
        problems.append("sin pista de video")
    if not any(s.get("codec_type") == "audio" for s in streams):
        problems.append("sin pista de audio")
    try:
        dur = float(info["format"]["duration"])
    except (KeyError, TypeError, ValueError):
        dur = 0
    if dur < 8:
        problems.append(f"duración demasiado corta ({dur:.1f}s)")
    used = []
    for scene in board.scenes:
        for vis in scene.visuals:
            if vis.type in ("clip", "photo") and vis.ref:
                used.append(vis.ref.split("#")[0])
    for cid in used:
        status = license_status.get(cid)
        if status not in _OK:
            problems.append(f"{cid}: licencia {status or 'ausente'}")
    if not board.credits:
        problems.append("sin créditos")
    tags = {str(k).lower(): str(v) for k, v in ((info.get("format") or {}).get("tags") or {}).items()}
    note = "\n".join(tags.get(k, "") for k in ("comment", "description", "synopsis"))
    folded = note.lower()
    if "crédit" not in folded and "credito" not in folded:
        problems.append("los créditos no quedaron en la descripción del video")
    return {"ok": not problems, "problems": problems, "duration": round(dur, 2),
            "bytes": video.stat().st_size, "used": used}
