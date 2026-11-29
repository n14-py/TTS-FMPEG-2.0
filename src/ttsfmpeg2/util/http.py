"""Cliente HTTP cortés: User-Agent identificable, límite por host, reintentos,
caché en disco de respuestas JSON y descargas acotadas por tamaño.

Nunca falsea cabeceras de navegador ni usa proxies para esquivar protecciones.
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
import threading
import time
from pathlib import Path
from typing import Any, Callable, Optional
from urllib.parse import urlparse

import requests

log = logging.getLogger(__name__)

# Intervalo mínimo entre peticiones por host (segundos). Respeta las políticas
# publicadas: GDELT pide ~1 petición cada 5 s; Nominatim 1 por segundo.
HOST_INTERVALS = {
    "api.gdeltproject.org": 5.5,
    "nominatim.openstreetmap.org": 1.2,
    "tile.openstreetmap.org": 0.4,
    "commons.wikimedia.org": 0.15,
    "upload.wikimedia.org": 0.1,
    "www.wikidata.org": 0.1,
    "archive.org": 0.25,
    "images-api.nasa.gov": 0.2,
    "api.openverse.org": 0.5,
    "earthquake.usgs.gov": 0.1,
    "www.federalregister.gov": 0.2,
    "sepiasearch.org": 0.4,
    "www.loc.gov": 0.35,
    "tile.loc.gov": 0.25,
}


class HttpError(RuntimeError):
    pass


class Http:
    def __init__(self, user_agent: str, cache_dir: Optional[Path] = None, cache_ttl: int = 6 * 3600,
                 recorder: Optional[Callable[[dict], None]] = None, offline: bool = False):
        self.session = requests.Session()
        self.session.headers.update({"User-Agent": user_agent, "Accept-Encoding": "gzip, deflate"})
        self.cache_dir = Path(cache_dir) if cache_dir else None
        if self.cache_dir:
            (self.cache_dir / "api").mkdir(parents=True, exist_ok=True)
        self.cache_ttl = cache_ttl
        self.recorder = recorder
        self.offline = offline
        self._last: dict[str, float] = {}
        self._locks: dict[str, threading.Lock] = {}
        self._glock = threading.Lock()

    # -- límite por host -----------------------------------------------------
    def _throttle(self, url: str) -> None:
        host = urlparse(url).netloc
        interval = HOST_INTERVALS.get(host, 0.2)
        with self._glock:
            lock = self._locks.setdefault(host, threading.Lock())
        with lock:
            wait = self._last.get(host, 0) + interval - time.monotonic()
            if wait > 0:
                time.sleep(wait)
            self._last[host] = time.monotonic()

    def _record(self, **kw: Any) -> None:
        if self.recorder:
            try:
                self.recorder(kw)
            except Exception:  # el registro nunca debe romper una petición
                log.debug("recorder failed", exc_info=True)

    # -- caché ---------------------------------------------------------------
    def _cache_path(self, key: str) -> Optional[Path]:
        if not self.cache_dir:
            return None
        return self.cache_dir / "api" / (hashlib.sha1(key.encode()).hexdigest() + ".json")

    def _cache_get(self, key: str) -> Optional[Any]:
        p = self._cache_path(key)
        if p and p.is_file() and time.time() - p.stat().st_mtime < self.cache_ttl:
            try:
                return json.loads(p.read_text(encoding="utf-8"))
            except ValueError:
                return None
        return None

    def _cache_put(self, key: str, data: Any) -> None:
        p = self._cache_path(key)
        if p:
            tmp = p.with_suffix(".tmp")
            tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
            os.replace(tmp, p)

    # -- GET con reintentos --------------------------------------------------
    def get(self, url: str, params: Optional[dict] = None, headers: Optional[dict] = None,
            timeout: float = 30, retries: int = 3, stream: bool = False, label: str = "") -> requests.Response:
        if self.offline:
            raise HttpError("modo offline (TTSFMPEG2_OFFLINE=1)")
        last_exc: Optional[Exception] = None
        for attempt in range(retries):
            self._throttle(url)
            t0 = time.monotonic()
            try:
                r = self.session.get(url, params=params, headers=headers, timeout=timeout, stream=stream)
            except requests.RequestException as exc:
                last_exc = exc
                self._record(url=url, label=label, ok=False, error=str(exc)[:200], ms=int((time.monotonic() - t0) * 1000))
                time.sleep(min(8, 1.5 ** attempt + 0.5))
                continue
            ms = int((time.monotonic() - t0) * 1000)
            if r.status_code in (429, 500, 502, 503, 504):
                self._record(url=r.url, label=label, ok=False, status=r.status_code, ms=ms)
                ra = r.headers.get("Retry-After", "")
                delay = float(ra) if ra.replace(".", "", 1).isdigit() else min(20, 2 ** attempt * 2)
                r.close()
                last_exc = HttpError(f"HTTP {r.status_code}")
                time.sleep(min(delay, 30))
                continue
            self._record(url=r.url, label=label, ok=r.status_code < 400, status=r.status_code, ms=ms)
            return r
        raise HttpError(f"{url}: {last_exc}")

    def get_json(self, url: str, params: Optional[dict] = None, headers: Optional[dict] = None,
                 timeout: float = 30, label: str = "", use_cache: bool = True) -> Any:
        key = url + "?" + json.dumps(params or {}, sort_keys=True, ensure_ascii=False)
        if use_cache:
            hit = self._cache_get(key)
            if hit is not None:
                self._record(url=url, label=label, ok=True, cached=True, status=200, ms=0)
                return hit
        r = self.get(url, params=params, headers=headers, timeout=timeout, label=label)
        try:
            if r.status_code >= 400:
                raise HttpError(f"HTTP {r.status_code} en {url}")
            data = r.json()
        except ValueError as exc:
            raise HttpError(f"respuesta no JSON de {url}") from exc
        finally:
            r.close()
        if use_cache:
            self._cache_put(key, data)
        return data

    def get_text(self, url: str, params: Optional[dict] = None, timeout: float = 30, label: str = "") -> str:
        r = self.get(url, params=params, timeout=timeout, label=label)
        try:
            if r.status_code >= 400:
                raise HttpError(f"HTTP {r.status_code} en {url}")
            return r.text
        finally:
            r.close()

    # -- descarga acotada ------------------------------------------------------
    def download(self, url: str, dest: Path, max_bytes: int, timeout: float = 60,
                 label: str = "download", progress: Optional[Callable[[int, Optional[int]], None]] = None) -> Path:
        """Descarga en streaming a `dest` (con .part), abortando si supera `max_bytes`."""
        dest = Path(dest)
        dest.parent.mkdir(parents=True, exist_ok=True)
        if dest.is_file() and dest.stat().st_size > 0:
            self._record(url=url, label=label, ok=True, cached=True, status=200, ms=0)
            return dest
        r = self.get(url, timeout=timeout, stream=True, label=label)
        part = dest.with_suffix(dest.suffix + ".part")
        try:
            if r.status_code >= 400:
                raise HttpError(f"HTTP {r.status_code} al descargar {url}")
            total = int(r.headers.get("Content-Length") or 0) or None
            if total and total > max_bytes:
                raise HttpError(f"{url}: {total/1e6:.0f} MB supera el tope de {max_bytes/1e6:.0f} MB")
            done = 0
            with open(part, "wb") as fh:
                for chunk in r.iter_content(chunk_size=256 * 1024):
                    if not chunk:
                        continue
                    done += len(chunk)
                    if done > max_bytes:
                        raise HttpError(f"{url}: supera el tope de {max_bytes/1e6:.0f} MB")
                    fh.write(chunk)
                    if progress:
                        progress(done, total)
            if done == 0:
                raise HttpError(f"{url}: respuesta vacía")
            os.replace(part, dest)
            return dest
        except Exception:
            try:
                part.unlink()
            except OSError:
                pass
            raise
        finally:
            r.close()
