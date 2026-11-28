"""CLIP (fastembed/ONNX, CPU) para relevancia visual y clasificación zero-shot.

CLIP no se usa para identificar personas (no hay reconocimiento facial): solo
escena y tipo de plano. La identidad se verifica por texto (OCR, voz, metadatos).
"""
from __future__ import annotations

import logging
from pathlib import Path

import numpy as np

log = logging.getLogger(__name__)

STRUCT_LABELS = {
    "anchor": ["a news anchor sitting at a studio desk", "a television news studio with a presenter"],
    "talking_head": ["a person speaking directly to the camera", "an interview with a person sitting in a chair"],
    "podium": ["an official speaking at a podium with flags", "a politician giving a speech on a stage"],
    "ad": ["a television commercial advertisement", "a product advertisement with a logo"],
    "title": ["a title card with text on a plain background", "a screen with large text and graphics", "a logo animation"],
    "crowd": ["a crowd of people outdoors", "people gathered on a street"],
    "meeting": ["people sitting around a table in a meeting room", "leaders at a conference table"],
    "blank": ["a black screen", "an almost empty screen"],
    "screen_recording": ["a computer screen or a webpage screenshot", "a presentation slide"],
}

_model = {}


def _load():
    if "v" not in _model:
        from fastembed import ImageEmbedding, TextEmbedding
        _model["v"] = ImageEmbedding("Qdrant/clip-ViT-B-32-vision")
        _model["t"] = TextEmbedding("Qdrant/clip-ViT-B-32-text")
    return _model["v"], _model["t"]


def available() -> bool:
    try:
        import fastembed  # noqa: F401
        return True
    except Exception:
        return False


def _norm(a: np.ndarray) -> np.ndarray:
    return a / (np.linalg.norm(a, axis=1, keepdims=True) + 1e-9)


def embed_images(paths: list[Path], batch: int = 16) -> np.ndarray:
    v, _ = _load()
    out = []
    for i in range(0, len(paths), batch):
        out.append(np.array(list(v.embed([str(p) for p in paths[i:i + batch]]))))
    return _norm(np.vstack(out)) if out else np.zeros((0, 512))


def embed_text(texts: list[str]) -> np.ndarray:
    _, t = _load()
    return _norm(np.array(list(t.embed(texts))))


def _softmax(x: np.ndarray, temp: float = 100.0) -> np.ndarray:
    z = x * temp
    z = z - z.max(axis=1, keepdims=True)
    e = np.exp(z)
    return e / e.sum(axis=1, keepdims=True)


def score_frames(frame_emb: np.ndarray, positive: list[str], negative: list[str]) -> dict:
    """Probabilidades por fotograma sobre (positivos del tipo de evento + negativos + etiquetas estructurales).

    Devuelve por fotograma: `event` (masa de prompts del evento), `struct` {etiqueta: prob} y las
    similitudes crudas (útiles para comparar entre videos).
    """
    labels: list[tuple[str, str]] = [("event", p) for p in positive]
    labels += [("neg", n) for n in negative]
    for k, lst in STRUCT_LABELS.items():
        labels += [(k, p) for p in lst]
    txt = embed_text([p for _, p in labels])
    sims = frame_emb @ txt.T
    probs = _softmax(sims)
    groups = sorted({g for g, _ in labels})
    gp = {g: probs[:, [i for i, (gg, _) in enumerate(labels) if gg == g]].sum(axis=1) for g in groups}
    raw_event = sims[:, [i for i, (g, _) in enumerate(labels) if g == "event"]].max(axis=1) if positive else np.zeros(len(sims))
    return {"groups": {g: v.tolist() for g, v in gp.items()}, "raw_event_sim": raw_event.tolist()}
