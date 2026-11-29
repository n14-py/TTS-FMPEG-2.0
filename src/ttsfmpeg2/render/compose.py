"""Render de escenas y concatenación. El audio es siempre la narración de Edge."""
from __future__ import annotations

from pathlib import Path

from ..graphics import make, motion
from ..models import Scene, Storyboard
from ..tts.engine import write_ass
from ..util.proc import media_duration, run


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
    _concat(outs, final)
    return final


def _scene(scene: Scene, dest: Path, work: Path, settings) -> None:
    work.mkdir(parents=True, exist_ok=True)
    dur = max(0.8, media_duration(scene.audio_path))
    scene.duration = dur
    vis = scene.visuals[0]
    kind = make.kind_label(vis.params.get("kind") or vis.label or vis.visual_kind)
    cover = bool(vis.params.get("cover"))
    bar = make.overlay(work / "bar.png", settings.brand_name, kind, vis.credit or settings.brand_name, cover)
    margin = 188 if cover else (86 if vis.type in ("graphic", "motion") else 156)
    subs = write_ass(work / "subs.ass", scene.marks or [], margin_v=margin)
    params = vis.params
    if vis.type == "motion":
        plate = motion.render(params, work / "plate.mp4", dur, settings.render_fps)
        _with_bar(plate, scene.audio_path, bar, subs, dur, dest, settings)
    elif vis.type in ("clip", "photo"):
        plate = _plate(vis.type, params, dur, work, cover, settings)
        _with_bar(plate, scene.audio_path, bar, subs, dur, dest, settings)
    else:
        _graphic(params["path"], scene.audio_path, subs, dur, dest, settings)


def _plate(kind: str, params: dict, dur: float, work: Path, cover: bool, settings) -> Path:
    dest = work / "plate.mp4"
    fps = settings.render_fps
    if kind == "clip":
        vf = ("scale=1280:900:force_original_aspect_ratio=increase,crop=1280:900,crop=1280:720:0:0"
              if cover else
              "scale=1280:720:force_original_aspect_ratio=decrease,pad=1280:720:(ow-iw)/2:(oh-ih)/2:color=0x0B1220")
        vf += f",fps={fps},format=yuv420p"
        cmd = ["ffmpeg", "-y", "-ss", f"{float(params.get('ss') or 0):.2f}", "-t", f"{float(params.get('dur') or dur):.2f}",
               "-i", params["path"], "-an", "-vf", vf, "-r", str(fps), "-c:v", "libx264",
               "-preset", settings.render_preset, "-crf", "20", "-pix_fmt", "yuv420p", str(dest)]
    else:
        frames = max(1, int(dur * fps))
        vf = (f"scale=1600:-2,zoompan=z='min(1.1,1+0.0008*on)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'"
              f":d={frames}:s=1280x720:fps={fps},format=yuv420p")
        cmd = ["ffmpeg", "-y", "-i", params["path"], "-vf", vf, "-r", str(fps), "-t", f"{dur:.3f}",
               "-c:v", "libx264", "-preset", settings.render_preset, "-crf", "20", "-pix_fmt", "yuv420p", str(dest)]
    res = run(cmd, timeout=240, label="plate")
    if not res.ok or not dest.exists():
        raise RuntimeError(f"no se pudo preparar el plano: {res.stderr[-400:]}")
    return dest


def _with_bar(plate: Path, audio: str, bar: Path, subs: Path, dur: float, dest: Path, settings) -> None:
    filt = f"[0:v][2:v]overlay=0:0,{_ass(subs)}[v]"
    cmd = ["ffmpeg", "-y", "-stream_loop", "-1", "-i", str(plate), "-i", audio, "-i", str(bar),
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


def _concat(parts: list[Path], dest: Path) -> None:
    lst = dest.with_suffix(".concat.txt")
    # Rutas absolutas: el demuxer concat resuelve las relativas junto al .txt, no junto al cwd.
    lst.write_text("".join(f"file '{p.resolve()}'\n" for p in parts), encoding="utf-8")
    copied = run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy", str(dest)],
                 timeout=180, label="concat")
    if copied.ok and dest.exists() and dest.stat().st_size > 0:
        return
    again = run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(lst), "-c:v", "libx264", "-c:a", "aac",
                 "-pix_fmt", "yuv420p", "-ar", "48000", "-ac", "2", str(dest)], timeout=300, label="concat-encode")
    if not again.ok:
        raise RuntimeError(f"no se pudo unir el video: {again.stderr[-400:]}")
