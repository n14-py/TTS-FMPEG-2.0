"""La imagen no se deforma, el crédito no se pinta y al final solo queda el mp4."""
from __future__ import annotations

import shutil
import subprocess

import pytest
from PIL import Image

from ttsfmpeg2.formats.board import build
from ttsfmpeg2.graphics.make import brand_mark, map_card
from ttsfmpeg2.models import ClipChoice, Dossier, NewsItem, Scene, VisualItem
from ttsfmpeg2.render.compose import FRAME_FIT, _plate, video_description, write_ffmetadata
from ttsfmpeg2.storage.workspace import keep_only_final
from ttsfmpeg2.util.proc import ffprobe


class _Brand:
    brand_name = "NOTICIAS.LAT"


class _Render:
    render_fps = 10
    render_preset = "ultrafast"
    render_crf = 28
    brand_name = "NOTICIAS.LAT"


def test_el_filtro_no_estira_ni_hace_zoom():
    assert "force_original_aspect_ratio=decrease" in FRAME_FIT
    assert "zoompan" not in FRAME_FIT
    assert "increase" not in FRAME_FIT


def test_la_marca_no_trae_credito(tmp_path):
    im = Image.open(brand_mark(tmp_path / "brand.png", "NOTICIAS.LAT"))
    assert im.mode == "RGBA"
    assert im.getpixel((50, 40))[3] > 200
    assert im.getpixel((640, 680))[3] == 0
    assert im.getpixel((28, 700))[3] == 0


def test_el_mapa_no_se_estira(tmp_path):
    class Http:
        def download(self, url, dest, max_bytes, label=""):
            Image.new("RGB", (256, 256), (10, 120, 200)).save(dest)

    out = map_card(tmp_path / "mapa.png", Http(), -34.6, -58.4, "Buenos Aires", "NOTICIAS.LAT", zoom=5)
    assert out is not None
    im = Image.open(out)
    assert im.size == (1280, 720)
    # El mapa cuadrado queda centrado: el borde izquierdo es fondo, no tesela estirada.
    assert im.getpixel((80, 300))[2] < 80
    assert im.getpixel((640, 300))[2] > 120


def test_los_creditos_no_son_una_escena(tmp_path):
    news = NewsItem(id="n", title="Un título", body="Una frase corta sobre el hecho de prueba.")
    images = [ClipChoice(
        id="p1", candidate_id="p1", kind="image", path=str(tmp_path / "foto.jpg"),
        credit="«Foto del hecho» · Ana Pérez · vía commons.wikimedia.org",
        visual_kind="evento", label="evento",
    )]
    board = build(news, Dossier(news_id="n", headline=news.title), [], images, tmp_path / "gfx", None, _Brand())
    assert all(scene.role != "cierre" for scene in board.scenes)
    assert all(vis.ref != "creditos" for scene in board.scenes for vis in scene.visuals)
    text = video_description(board)
    assert text.startswith("Créditos\n")
    assert "Ana Pérez" in text
    assert "commons.wikimedia.org" in text


def test_la_limpieza_deja_solo_el_video(tmp_path):
    job = tmp_path / "job"
    (job / "audio").mkdir(parents=True)
    (job / "audio" / "s00.mp3").write_bytes(b"audio")
    (job / "scenes").mkdir()
    (job / "storyboard.json").write_text("{}", encoding="utf-8")
    video = job / "final.mp4"
    video.write_bytes(b"video-final")
    media = tmp_path / "cache" / "media"
    media.mkdir(parents=True)
    (media / "clip.webm").write_bytes(b"fuente")
    keep_only_final(job, video, media)
    assert [p.name for p in job.iterdir()] == ["final.mp4"]
    assert video.read_bytes() == b"video-final"
    assert not media.exists()


def test_no_borra_si_el_video_esta_fuera(tmp_path):
    job = tmp_path / "job"
    job.mkdir()
    (job / "audio.txt").write_text("conservar", encoding="utf-8")
    outside = tmp_path / "final.mp4"
    outside.write_bytes(b"v")
    with pytest.raises(RuntimeError):
        keep_only_final(job, outside, tmp_path / "media")
    assert (job / "audio.txt").read_text(encoding="utf-8") == "conservar"


def test_los_metadatos_escapan_saltos_e_igual(tmp_path):
    path = write_ffmetadata(tmp_path / "m.txt", "Título = 1", "Créditos\nEVENTO · a=b")
    raw = path.read_text(encoding="utf-8")
    assert raw.startswith(";FFMETADATA1\n")
    assert "title=Título \\= 1\n" in raw
    assert "comment=Créditos\\\nEVENTO · a\\=b\n" in raw


def _ffmpeg() -> bool:
    return shutil.which("ffmpeg") is not None and shutil.which("ffprobe") is not None


@pytest.mark.skipif(not _ffmpeg(), reason="hace falta ffmpeg")
def test_una_foto_vertical_no_llena_el_cuadro_estirada(tmp_path):
    src = tmp_path / "alta.png"
    Image.new("RGB", (200, 800), (240, 0, 0)).save(src)
    work = tmp_path / "work"
    work.mkdir()
    dest = _plate("photo", {"path": str(src)}, 0.4, work, _Render())
    frame = tmp_path / "frame.png"
    subprocess.check_call(["ffmpeg", "-y", "-i", str(dest), "-frames:v", "1", str(frame)],
                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    im = Image.open(frame)
    assert im.size == (1280, 720)
    assert im.getpixel((8, 360))[0] < 40
    assert im.getpixel((640, 360))[0] > 150
    info = ffprobe(str(dest))
    video = next(s for s in info["streams"] if s["codec_type"] == "video")
    assert video["width"] == 1280 and video["height"] == 720
    assert str(video.get("sample_aspect_ratio", "1:1")) in ("1:1", "0:1")


@pytest.mark.skipif(not _ffmpeg(), reason="hace falta ffmpeg")
def test_el_plano_no_tapa_la_foto_con_creditos(tmp_path):
    src = tmp_path / "verde.png"
    Image.new("RGB", (1280, 720), (0, 180, 40)).save(src)
    audio = tmp_path / "voz.wav"
    subprocess.check_call(
        ["ffmpeg", "-y", "-f", "lavfi", "-i", "sine=frequency=440:duration=0.8", "-c:a", "pcm_s16le", str(audio)],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    scene = Scene(
        id="s00", role="gancho", narration="Hola.", audio_path=str(audio),
        visuals=[VisualItem("photo", "p", {"path": str(src)}, "evento", "evento",
                            "«Foto» · Ana · vía commons.wikimedia.org")],
    )
    from ttsfmpeg2.render.compose import _concat, _scene

    out = tmp_path / "escena.mp4"
    _scene(scene, out, tmp_path / "work", _Render())
    frame = tmp_path / "frame.png"
    subprocess.check_call(["ffmpeg", "-y", "-i", str(out), "-frames:v", "1", str(frame)],
                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    im = Image.open(frame)
    # El verde llega hasta abajo: no hay barra de crédito. La marca queda arriba.
    assert im.getpixel((640, 700))[1] > 100
    assert im.getpixel((50, 40))[0] > 100

    final = tmp_path / "final.mp4"
    description = "Créditos\nEVENTO · «Foto» · Ana · vía commons.wikimedia.org"
    _concat([out], final, title="Un título", description=description)
    tags = {k.lower(): v for k, v in (ffprobe(str(final)).get("format", {}).get("tags") or {}).items()}
    note = "\n".join(str(tags.get(k) or "") for k in ("comment", "description", "synopsis"))
    assert "Créditos" in note
    assert "commons.wikimedia.org" in note
    assert "Un título" in (tags.get("title") or "")
