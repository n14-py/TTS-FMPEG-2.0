"""Guardas de RAM/disco y semáforos globales de concurrencia."""
from __future__ import annotations

import contextlib
import shutil
import threading
import time
from typing import Optional

from ..config import Settings


def memory_available_mb() -> Optional[int]:
    try:
        with open("/proc/meminfo", encoding="utf-8") as fh:
            info = {}
            for line in fh:
                k, v = line.split(":", 1)
                info[k.strip()] = int(v.split()[0])
        kib = info.get("MemAvailable", info.get("MemFree"))
        return None if kib is None else kib // 1024
    except (OSError, ValueError):
        return None


def disk_free_mb(path: str = ".") -> Optional[int]:
    try:
        return shutil.disk_usage(path).free // (1024 * 1024)
    except OSError:
        return None


class ResourceGuard(Exception):
    pass


class Resources:
    """Semáforos por tipo de trabajo pesado + comprobación de recursos."""

    def __init__(self, settings: Settings):
        self.s = settings
        self._sems = {
            "download": threading.BoundedSemaphore(max(1, settings.max_parallel_downloads)),
            "analysis": threading.BoundedSemaphore(max(1, settings.max_parallel_analysis)),
            "render": threading.BoundedSemaphore(max(1, settings.max_parallel_renders)),
        }

    def check(self, need_ram_mb: int = 0, need_disk_mb: int = 0) -> None:
        ram = memory_available_mb()
        floor = max(self.s.min_free_ram_mb, need_ram_mb)
        if ram is not None and ram < floor:
            raise ResourceGuard(f"RAM insuficiente: {ram} MB disponibles (< {floor} MB)")
        disk = disk_free_mb(str(self.s.data_dir))
        dfloor = max(self.s.min_free_disk_mb, need_disk_mb)
        if disk is not None and disk < dfloor:
            raise ResourceGuard(f"Disco insuficiente: {disk} MB libres (< {dfloor} MB)")

    @contextlib.contextmanager
    def slot(self, kind: str, wait_ram_s: float = 60):
        """Reserva un cupo de `kind`; espera a que haya RAM antes de empezar."""
        sem = self._sems[kind]
        sem.acquire()
        try:
            deadline = time.time() + wait_ram_s
            while True:
                try:
                    self.check()
                    break
                except ResourceGuard:
                    if time.time() > deadline:
                        raise
                    time.sleep(2)
            yield
        finally:
            sem.release()
