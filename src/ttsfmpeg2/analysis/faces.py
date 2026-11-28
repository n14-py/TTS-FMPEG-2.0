"""Detección de rostros con OpenCV (Haar) SOLO para saber si el plano es un busto hablando
(presentador/entrevista). No identifica personas."""
from __future__ import annotations

from pathlib import Path

import cv2

_cascade = None


def _get():
    global _cascade
    if _cascade is None:
        _cascade = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
    return _cascade


def face_stats(path: Path) -> dict:
    img = cv2.imread(str(path))
    if img is None:
        return {"faces": 0, "max_ratio": 0.0, "center": False}
    h, w = img.shape[:2]
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    faces = _get().detectMultiScale(gray, scaleFactor=1.15, minNeighbors=6, minSize=(int(w * 0.05), int(w * 0.05)))
    if len(faces) == 0:
        return {"faces": 0, "max_ratio": 0.0, "center": False}
    x, y, fw, fh = max(faces, key=lambda f: f[2] * f[3])
    cx = (x + fw / 2) / w
    return {"faces": int(len(faces)), "max_ratio": round(float(fh) / h, 3), "center": bool(0.25 < cx < 0.75)}
