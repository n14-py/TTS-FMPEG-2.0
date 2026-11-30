"""Directorios de trabajo por job, caché de medios con LRU por tamaño y limpieza."""
from __future__ import annotations

import logging
import os
import shutil
import time
from pathlib import Path

from ..config import Settings

log = logging.getLogger(__name__)


def keep_only_final(job: Path, video: Path, media_cache: Path | None = None) -> None:
    """Deja únicamente el mp4 final y borra fotos, clips y el resto del trabajo."""
    video = video.resolve()
    job = job.resolve()
    if not video.is_file() or job not in video.parents:
        raise RuntimeError("el video final no está dentro del trabajo")
    for child in list(job.iterdir()):
        if child.resolve() == video:
            continue
        if child.is_symlink() or child.is_file():
            child.unlink(missing_ok=True)
        else:
            shutil.rmtree(child, ignore_errors=True)
    if media_cache is not None:
        media_cache = media_cache.resolve()
        if media_cache.name == "media" and media_cache.is_dir():
            shutil.rmtree(media_cache, ignore_errors=True)
    if not video.is_file() or video.stat().st_size == 0:
        raise RuntimeError("la limpieza no dejó el video final")


class Workspace:
    def __init__(self, settings: Settings):
        self.s = settings
        settings.ensure_dirs()
        (settings.cache_dir / "media").mkdir(parents=True, exist_ok=True)

    def job_dir(self, job_id: str) -> Path:
        d = self.s.jobs_dir / job_id
        d.mkdir(parents=True, exist_ok=True)
        return d

    def sub(self, job_id: str, *parts: str) -> Path:
        d = self.job_dir(job_id).joinpath(*parts)
        d.mkdir(parents=True, exist_ok=True)
        return d

    def media_cache(self) -> Path:
        return self.s.cache_dir / "media"

    # -- caché LRU -----------------------------------------------------------
    def cache_size_bytes(self) -> int:
        total = 0
        for root, _d, files in os.walk(self.s.cache_dir):
            for f in files:
                try:
                    total += os.path.getsize(os.path.join(root, f))
                except OSError:
                    pass
        return total

    def prune_cache(self) -> int:
        """Elimina medios en caché (los más antiguos por último acceso) hasta quedar bajo el tope."""
        limit = int(self.s.cache_max_gb * 1024 ** 3)
        files = []
        for p in self.media_cache().rglob("*"):
            if p.is_file():
                st = p.stat()
                files.append((max(st.st_atime, st.st_mtime), st.st_size, p))
        total = sum(f[1] for f in files)
        removed = 0
        for _t, size, p in sorted(files):
            if total <= limit:
                break
            try:
                p.unlink()
                total -= size
                removed += 1
            except OSError:
                pass
        if removed:
            log.info("caché: %d archivos eliminados (tope %.1f GB)", removed, self.s.cache_max_gb)
        return removed

    # -- limpieza de job -----------------------------------------------------
    def cleanup_job(self, job_id: str, keep_raw: bool = False) -> int:
        """Borra medios pesados intermedios; conserva JSON, miniaturas, clips y el video final."""
        freed = 0
        d = self.job_dir(job_id)
        targets = [d / "tmp"]
        if not keep_raw:
            targets += [d / "media"]
        for t in targets:
            if t.exists():
                for p in t.rglob("*"):
                    if p.is_file():
                        try:
                            freed += p.stat().st_size
                        except OSError:
                            pass
                shutil.rmtree(t, ignore_errors=True)
        return freed

    def janitor(self, max_age_s: int = 6 * 3600) -> int:
        """Al arrancar: borra .part y tmp huérfanos."""
        n = 0
        now = time.time()
        for p in self.s.data_dir.rglob("*.part"):
            try:
                if now - p.stat().st_mtime > 600:
                    p.unlink()
                    n += 1
            except OSError:
                pass
        for jd in self.s.jobs_dir.glob("*/tmp"):
            try:
                if now - jd.stat().st_mtime > max_age_s:
                    shutil.rmtree(jd, ignore_errors=True)
                    n += 1
            except OSError:
                pass
        return n
