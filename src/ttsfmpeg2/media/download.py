"""Elección y descarga de material AUTORIZADO (solo lo que pasó la puerta de licencias)."""
from __future__ import annotations

import concurrent.futures as cf
import hashlib
import time
from pathlib import Path
from urllib.parse import urlparse

from ..config import Settings
from ..models import MediaCandidate
from ..sources.base import SearchContext
from ..sources.registry import ALL
from ..storage.resources import Resources
from ..util.http import Http
from ..util.proc import ffprobe
from ..util.text import norm

OK_LICENSE = ("allowed", "allowed_with_conditions")


def eligible(c: MediaCandidate) -> tuple[bool, str]:
    if c.discovery_only:
        return False, "solo descubrimiento"
    if c.kind not in ("video", "image"):
        return False, f"tipo {c.kind} no se descarga para análisis visual"
    st = c.license_decision.status
    if st == "review" and c.meta.get("user_approved"):
        return True, "licencia en revisión aprobada manualmente"
    if st not in OK_LICENSE:
        return False, f"licencia: {st}"
    if c.status in ("blocked", "skipped"):
        return False, c.status
    return True, ""


def choose_for_download(cands: list[MediaCandidate], s: Settings, max_videos: int | None = None,
                        max_images: int = 8) -> list[MediaCandidate]:
    max_videos = max_videos or s.max_candidates_to_download
    videos, images, seen = [], [], set()
    for c in sorted(cands, key=lambda x: -x.pre_score):
        ok, why = eligible(c)
        if not ok:
            continue
        if c.pre_breakdown.get("texto", 0) <= 0 and not c.meta.get("user_approved"):
            c.status_reasons.append("sin coincidencia textual con el expediente: no se descarga")
            continue
        if c.pre_score < 0.35 and not c.meta.get("user_approved"):
            continue
        if c.kind == "video":
            cap = min(s.max_analysis_minutes, s.max_video_minutes) * 60
            if c.duration and c.duration > cap:
                c.status_reasons.append(f"duración {c.duration/60:.0f} min > tope de {cap/60:.0f} min")
                continue
            key = norm(c.title)[:40]
            if key in seen:
                continue
            seen.add(key)
            if len(videos) < max_videos:
                videos.append(c)
        elif len(images) < max_images:
            images.append(c)
    return videos + images


def _ext(url: str, default: str) -> str:
    suf = Path(urlparse(url).path).suffix.lower()
    return suf if suf and len(suf) <= 6 else default


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def download_all(chosen: list[MediaCandidate], http: Http, s: Settings, res: Resources, cache_dir: Path,
                 ctx: SearchContext, emit=lambda *a, **k: None) -> list[dict]:
    """Descarga en paralelo acotado. Devuelve el registro (también por fallos)."""
    cache_dir.mkdir(parents=True, exist_ok=True)
    max_bytes = s.max_download_mb * 1024 * 1024
    records: list[dict] = []

    def one(c: MediaCandidate) -> dict:
        t0 = time.time()
        rec = {"id": c.id, "source": c.source, "title": c.title, "license": c.license.id,
               "license_url": c.license.url, "page_url": c.page_url}
        try:
            src = ALL[c.source](s)
            plan = src.resolve_download(c, ctx)
            url = plan.proxy_url if c.kind == "video" else (plan.render_url or plan.proxy_url)
            key = hashlib.sha1(url.encode()).hexdigest()[:16]
            dest = cache_dir / f"{key}{_ext(url, '.webm' if c.kind == 'video' else '.jpg')}"
            with res.slot("download"):
                http.download(url, dest, max_bytes, label=f"download:{c.id}")
            info = {}
            try:
                info = ffprobe(str(dest))
            except Exception as exc:  # archivo corrupto
                dest.unlink(missing_ok=True)
                raise RuntimeError(f"archivo descargado ilegible: {exc}") from exc
            rec.update(url=url, path=str(dest), bytes=dest.stat().st_size, sha256=_sha256(dest), ok=True,
                       seconds=round(time.time() - t0, 1), note=plan.note,
                       duration=float(info.get("format", {}).get("duration") or 0))
            c.local_proxy = str(dest)
            c.status = "downloaded"
            if c.kind == "video" and rec["duration"]:
                c.duration = c.duration or rec["duration"]
            emit("download", f"{c.id}: {rec['bytes']/1e6:.1f} MB en {rec['seconds']}s")
        except Exception as exc:  # noqa: BLE001
            rec.update(ok=False, error=str(exc)[:300])
            c.status, c.status_reasons = "error", c.status_reasons + [f"descarga fallida: {str(exc)[:160]}"]
            emit("warning", f"descarga {c.id} falló: {str(exc)[:160]}")
        return rec

    with cf.ThreadPoolExecutor(max_workers=max(1, s.max_parallel_downloads)) as ex:
        records = list(ex.map(one, chosen))
    return records
