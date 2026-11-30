"""Render de escenas y concatenación. El audio es siempre la narración de Edge.

La foto y el video conservan su proporción. Los créditos no se dibujan:
quedan en la descripción del MP4.
"""
from __future__ import annotations

from pathlib import Path

from ..graphics import make
from ..models import Scene, Storyboard
from ..tts.engine import write_ass
from ..util.proc import media_duration, run

# 1280×720 sin estirar: el plano entra entero y lo que sobra es fondo, no recorte.
FRAME_FIT = (
    "scale=1280:720:force_original_aspect_ratio=decrease:force_divisible_by=2:flags=lanczos,"
    "pad=1280:720:(ow-iw)/2:(oh-ih)/2:color=0x0E1525,setsar=1"
)


def _esc(path: Path) -> str:
    # Barras normales: en Windows ffmpeg acepta C:/... y así no se come la contrabarra.
    return str(path).replace("\\", "/").replace(":", "\\:").replace("'", r"\'")


def _ass(path: Path) -> str:
    filt = f"ass='{_esc(path)}'"
    fonts = make.font_dir()
    if fonts is not None:
        filt += f":fontsdir='{_esc(fonts)}'"
    return filt


def _encode(settings) -> list[str]:
    return ["-r", str(settings.render_fps), "-c:v", "libx264", "-preset", settings.render_preset,
            "-crf", str(settings.render_crf), "-pix_fmt", "yuv420p", "-c:a", "aac", "-ar", "48000",
            "-ac", "2", "-b:a", "128k", "-video_track_timescale", "30000", "-movflags", "+faststart"]


def video_description(board: Storyboard) -> str:
    """Atribución para la descripción del archivo. No se pinta en la imagen."""
    lines = []
    for item in board.credits or []:
        line = item.get("line", "") if isinstance(item, dict) else str(item)
        line = " ".join((line or "").split())
        if line and line not in lines:
            lines.append(line)
    if not lines:
        lines.append("Sin material externo: solo gráficos propios de Noticias.lat.")
    return "Créditos\n" + "\n".join(lines)


def render(board: Storyboard, job: Path, settings) -> Path:
    scene_dir = job / "scenes"
    scene_dir.mkdir(parents=True, exist_ok=True)
    outs = []
    for scene in board.scenes:
        if not scene.audio_path:
            raise RuntimeError(f"la escena {scene.id} no tiene audio")
        out = scene_dir / f"{scene.id}.mp4"
        _scene(scene, out, job / "work" / scene.id, settings)
        outs.append(out)
    final = job / "final.mp4"
    _concat(outs, final, title=board.title, description=video_description(board))
    return final


def _scene(scene: Scene, dest: Path, work: Path, settings) -> None:
    work.mkdir(parents=True, exist_ok=True)
    dur = max(0.8, media_duration(scene.audio_path))
    scene.duration = dur
    vis = scene.visuals[0]
    subs = write_ass(work / "subs.ass", scene.marks or [], margin_v=48)
    if vis.type in ("clip", "photo"):
        plate = _plate(vis.type, vis.params, dur, work, settings)
        mark = make.brand_mark(work / "brand.png", settings.brand_name)
        _with_mark(plate, scene.audio_path, mark, subs, dur, dest, settings)
    else:
        _graphic(vis.params["path"], scene.audio_path, subs, dur, dest, settings)


def _plate(kind: str, params: dict, dur: float, work: Path, settings) -> Path:
    dest = work / "plate.mp4"
    fps = settings.render_fps
    vf = f"{FRAME_FIT},fps={fps},format=yuv420p"
    if kind == "clip":
        cmd = ["ffmpeg", "-y", "-ss", f"{float(params.get('ss') or 0):.2f}",
               "-t", f"{float(params.get('dur') or dur):.2f}", "-i", params["path"], "-an",
               "-vf", vf, "-r", str(fps), "-c:v", "libx264", "-preset", settings.render_preset,
               "-crf", "20", "-pix_fmt", "yuv420p", str(dest)]
    else:
        cmd = ["ffmpeg", "-y", "-loop", "1", "-framerate", str(fps), "-i", params["path"],
               "-vf", vf, "-r", str(fps), "-t", f"{dur:.3f}", "-c:v", "libx264",
               "-preset", settings.render_preset, "-crf", "20", "-pix_fmt", "yuv420p", str(dest)]
    res = run(cmd, timeout=240, label="plate")
    if not res.ok or not dest.exists():
        raise RuntimeError(f"no se pudo preparar el plano: {res.stderr[-400:]}")
    return dest


def _with_mark(plate: Path, audio: str, mark: Path, subs: Path, dur: float, dest: Path, settings) -> None:
    filt = f"[0:v][2:v]overlay=0:0,{_ass(subs)}[v]"
    cmd = ["ffmpeg", "-y", "-stream_loop", "-1", "-i", str(plate), "-i", audio, "-i", str(mark),
           "-filter_complex", filt, "-map", "[v]", "-map", "1:a", "-t", f"{dur:.3f}", *_encode(settings), str(dest)]
    res = run(cmd, timeout=240, label="scene")
    if not res.ok:
        raise RuntimeError(f"no se pudo renderizar la escena: {res.stderr[-400:]}")


def _graphic(png: str, audio: str, subs: Path, dur: float, dest: Path, settings) -> None:
    cmd = ["ffmpeg", "-y", "-loop", "1", "-i", png, "-i", audio, "-vf", f"fps={settings.render_fps},format=yuv420p,{_ass(subs)}",
           "-t", f"{dur:.3f}", *_encode(settings), str(dest)]
    res = run(cmd, timeout=180, label="graphic")
    if not res.ok:
        raise RuntimeError(f"no se pudo renderizar el gráfico: {res.stderr[-400:]}")


def _esc_meta(value: str) -> str:
    value = (value or "").replace("\\", "\\\\")
    value = value.replace("\r\n", "\n").replace("\r", "\n").replace("\n", "\\\n")
    for ch in ("=", ";", "#"):
        value = value.replace(ch, "\\" + ch)
    return value


def write_ffmetadata(path: Path, title: str, description: str) -> Path:
    path.write_text(
        ";FFMETADATA1\n"
        f"title={_esc_meta(title)}\n"
        f"comment={_esc_meta(description)}\n"
        f"description={_esc_meta(description)}\n"
        f"synopsis={_esc_meta(description)}\n",
        encoding="utf-8",
    )
    return path


def _concat(parts: list[Path], dest: Path, title: str = "", description: str = "") -> None:
    lst = dest.with_suffix(".concat.txt")
    meta = dest.with_suffix(".ffmeta")
    raw = dest.with_suffix(".raw.mp4")
    # Rutas absolutas: el demuxer concat resuelve las relativas junto al .txt, no junto al cwd.
    lst.write_text("".join(f"file '{p.resolve()}'\n" for p in parts), encoding="utf-8")
    write_ffmetadata(meta, title, description)
    copied = run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy", str(raw)],
                 timeout=180, label="concat")
    if not (copied.ok and raw.exists() and raw.stat().st_size > 0):
        again = run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(lst), "-c:v", "libx264",
                     "-c:a", "aac", "-pix_fmt", "yuv420p", "-ar", "48000", "-ac", "2", str(raw)],
                    timeout=300, label="concat-encode")
        if not again.ok:
            raise RuntimeError(f"no se pudo unir el video: {again.stderr[-400:]}")
    stamped = run(["ffmpeg", "-y", "-i", str(raw), "-f", "ffmetadata", "-i", str(meta),
                   "-map", "0", "-map_metadata", "1", "-c", "copy", "-movflags", "+faststart", str(dest)],
                  timeout=180, label="metadata")
    if not stamped.ok or not dest.exists() or dest.stat().st_size == 0:
        raise RuntimeError(f"no se pudo guardar la descripción del video: {stamped.stderr[-400:]}")
