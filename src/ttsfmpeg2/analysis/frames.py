"""Detección de planos y extracción de fotogramas con FFmpeg (sobre el proxy liviano)."""
from __future__ import annotations

import re
from pathlib import Path

from ..util.proc import run


def detect_shots(video: str, duration: float, threshold: float = 0.32, timeout: float = 600) -> list[float]:
    """Instantes (s) de corte de plano (cambio de escena). Incluye 0 y la duración."""
    r = run(["ffmpeg", "-hide_banner", "-nostats", "-i", video, "-an", "-vf",
             f"select='gt(scene,{threshold})',showinfo", "-f", "null", "-"], timeout=timeout, label="shots")
    cuts = [0.0]
    for m in re.finditer(r"pts_time:([0-9.]+)", r.stderr):
        t = float(m[1])
        if t - cuts[-1] >= 0.8:
            cuts.append(t)
    if duration - cuts[-1] < 0.8 and len(cuts) > 1:
        cuts.pop()
    cuts.append(duration)
    return cuts


def extract_frames(video: str, out_dir: Path, duration: float, interval: float = 4.0, max_frames: int = 240,
                   height: int = 240, timeout: float = 900) -> list[tuple[float, Path]]:
    """Un fotograma cada `interval` s (se alarga el intervalo si superaría `max_frames`)."""
    out_dir.mkdir(parents=True, exist_ok=True)
    interval = max(interval, duration / max_frames) if duration else interval
    for old in out_dir.glob("f_*.jpg"):
        old.unlink()
    r = run(["ffmpeg", "-hide_banner", "-nostats", "-y", "-i", video, "-an", "-vf",
             f"fps=1/{interval:.3f}:start_time=0,scale=-2:{height}", "-q:v", "4", "-frame_pts", "0",
             str(out_dir / "f_%05d.jpg")], timeout=timeout, label="frames")
    files = sorted(out_dir.glob("f_*.jpg"))
    if not files:
        raise RuntimeError(f"sin fotogramas: {r.stderr[-300:]}")
    # fps filter toma la muestra en el centro del intervalo
    return [(min(duration, i * interval + interval / 2), p) for i, p in enumerate(files)]
