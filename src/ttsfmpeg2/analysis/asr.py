"""Transcripción local con faster-whisper (CPU, int8). Solo se transcribe lo necesario."""
from __future__ import annotations

import logging
import tempfile
import wave
from pathlib import Path

import numpy as np

from ..util.proc import run

log = logging.getLogger(__name__)
_models: dict[str, object] = {}


def available() -> bool:
    try:
        import faster_whisper  # noqa: F401
        return True
    except Exception:
        return False


def _model(name: str):
    if name not in _models:
        from faster_whisper import WhisperModel
        try:
            _models[name] = WhisperModel(name, device="cpu", compute_type="int8", cpu_threads=2)
        except Exception as exc:  # modelo no disponible sin red: degradar a tiny
            log.warning("whisper %s no disponible (%s); usando tiny", name, str(exc)[:120])
            _models[name] = _models.get("tiny") or WhisperModel("tiny", device="cpu", compute_type="int8", cpu_threads=2)
    return _models[name]


def has_audio(video: str) -> bool:
    r = run(["ffprobe", "-v", "error", "-select_streams", "a:0", "-show_entries", "stream=codec_name", "-of", "csv=p=0", video],
            timeout=30)
    return bool(r.stdout.strip())


def _wav_audio(path: Path) -> np.ndarray:
    with wave.open(str(path)) as handle:
        frames = handle.readframes(handle.getnframes())
    return np.frombuffer(frames, dtype=np.int16).astype(np.float32) / 32768.0


def transcribe_windows(video: str, windows: list[tuple[float, float]], model_name: str = "base",
                       language: str | None = None, timeout: float = 900) -> dict:
    """Transcribe cada ventana (inicio, fin) y devuelve segmentos con tiempos absolutos."""
    model = _model(model_name)
    segs: list[dict] = []
    lang, prob = language, 0.0
    for (a, b) in windows:
        with tempfile.TemporaryDirectory() as td:
            wav = Path(td) / "w.wav"
            r = run(["ffmpeg", "-hide_banner", "-nostats", "-y", "-ss", f"{a:.2f}", "-t", f"{b - a:.2f}", "-i", video,
                     "-vn", "-ac", "1", "-ar", "16000", str(wav)], timeout=timeout, label="asr-audio")
            if not r.ok or not wav.exists():
                continue
            # Se pasa el audio ya decodificado: el PyAV instalado no acepta metadata_errors.
            it, info = model.transcribe(_wav_audio(wav), language=lang, beam_size=1, vad_filter=False,
                                        condition_on_previous_text=False, temperature=0.0)
            if lang is None and info.language_probability > 0.5:
                lang, prob = info.language, info.language_probability
            for s in it:
                t = s.text.strip()
                if t:
                    segs.append({"start": round(a + s.start, 2), "end": round(a + s.end, 2), "text": t,
                                 "no_speech": round(float(getattr(s, "no_speech_prob", 0.0)), 2)})
    return {"language": lang, "language_prob": round(prob, 2), "segments": segs, "model": model_name}
