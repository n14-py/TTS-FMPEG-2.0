"""Ejecución de subprocesos sin shell, con timeout y muerte del grupo de procesos."""
from __future__ import annotations

import json
import logging
import os
import signal
import subprocess
import threading
from dataclasses import dataclass

log = logging.getLogger(__name__)

_active: set[int] = set()
_lock = threading.Lock()


@dataclass
class Result:
    returncode: int
    stdout: str
    stderr: str
    timed_out: bool = False

    @property
    def ok(self) -> bool:
        return self.returncode == 0 and not self.timed_out


def _kill_group(pid: int) -> None:
    try:
        os.killpg(os.getpgid(pid), signal.SIGKILL)
    except (ProcessLookupError, PermissionError, OSError):
        pass


def kill_all() -> None:
    with _lock:
        pids = list(_active)
    for pid in pids:
        _kill_group(pid)


def run(cmd: list[str], timeout: float = 300, capture: bool = True, check: bool = False,
        label: str = "") -> Result:
    if isinstance(cmd, (str, bytes)) or not cmd:
        raise ValueError("el comando debe ser una lista de argumentos (sin shell)")
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE if capture else subprocess.DEVNULL,
                            stderr=subprocess.PIPE, text=True, errors="replace", start_new_session=True)
    with _lock:
        _active.add(proc.pid)
    timed_out = False
    try:
        out, err = proc.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        timed_out = True
        _kill_group(proc.pid)
        out, err = proc.communicate()
        log.error("%s: timeout tras %ss, grupo terminado", label or cmd[0], timeout)
    finally:
        with _lock:
            _active.discard(proc.pid)
    res = Result(proc.returncode, out or "", (err or "")[-6000:], timed_out)
    if check and not res.ok:
        raise subprocess.CalledProcessError(res.returncode, cmd, res.stdout, res.stderr)
    return res


def ffprobe(path: str, timeout: float = 60) -> dict:
    r = run(["ffprobe", "-v", "error", "-print_format", "json", "-show_format", "-show_streams", str(path)],
            timeout=timeout, label="ffprobe")
    if not r.ok:
        raise RuntimeError(f"ffprobe falló: {r.stderr[-300:]}")
    return json.loads(r.stdout or "{}")


def media_duration(path: str) -> float:
    info = ffprobe(path)
    try:
        return float(info["format"]["duration"])
    except (KeyError, ValueError, TypeError):
        for s in info.get("streams", []):
            if s.get("duration"):
                return float(s["duration"])
    return 0.0
