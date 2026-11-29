"""Análisis de un video ya descargado: planos, fotogramas, CLIP, OCR, voz y veredicto."""
from __future__ import annotations

import shutil
from pathlib import Path

from PIL import Image

from ..models import Dossier, MediaCandidate, Segment
from . import asr, classify, faces, frames, ocr, vision
from .match import match_text, score_hits
from ..util.proc import media_duration

_GROUPS = ("event", "neg", "anchor", "talking_head", "podium", "ad", "title", "crowd", "meeting", "blank", "screen_recording")


def analyze_video(path: str, candidate: MediaCandidate, dossier: Dossier, settings, work: Path,
                  emit=lambda *a, **k: None) -> list[Segment]:
    work.mkdir(parents=True, exist_ok=True)
    duration = min(media_duration(path), settings.max_video_minutes * 60)
    if duration <= 1:
        raise RuntimeError("el archivo no tiene duración usable")
    emit("analyze", f"{candidate.id}: {duration:.0f}s, detectando planos")
    cuts = frames.detect_shots(path, duration, settings.shot_threshold)
    pics = frames.extract_frames(path, work / "frames", duration, settings.frame_interval_s, max_frames=160)
    emit("analyze", f"{candidate.id}: {len(cuts) - 1} planos, {len(pics)} fotogramas")
    groups = _clip_groups(pics, dossier, settings)
    rows = []
    for i, (t, p) in enumerate(pics):
        g = {k: float(groups[k][i]) if groups.get(k) else 0.0 for k in _GROUPS}
        rows.append({"t": t, "path": p, "g": g, "face": faces.face_stats(p), "ocr": [], "flags": {}})
    _run_ocr(rows, settings)
    blocks = _blocks(cuts, duration, settings.clip_min_s, settings.clip_max_s)
    segments = [_make_segment(a, b, rows, candidate, dossier, work) for a, b in blocks]
    _run_asr(path, segments, candidate, dossier, settings, emit)
    emit("analyze", f"{candidate.id}: {sum(s.decision == 'accept' for s in segments)} tramos aceptados, "
         f"{sum(s.decision == 'reject' for s in segments)} descartados")
    return segments


def _clip_groups(pics, dossier: Dossier, settings) -> dict:
    if not pics or not settings.clip_enabled or not vision.available():
        return {}
    emb = vision.embed_images([p for _, p in pics])
    pos = [p for p in dossier.visual_prompts if not str(p).startswith("negative:")]
    neg = [str(p).split(":", 1)[1] for p in dossier.visual_prompts if str(p).startswith("negative:")]
    return vision.score_frames(emb, pos or ["a real news event"], neg).get("groups") or {}


def _run_ocr(rows: list[dict], settings) -> None:
    if not rows or not settings.ocr_enabled or not ocr.available():
        return
    step = max(1, len(rows) // max(1, settings.ocr_max_frames))
    for i in range(0, len(rows), step):
        items = ocr.read(rows[i]["path"])
        with Image.open(rows[i]["path"]) as im:
            height = im.height
        rows[i]["ocr"] = items
        rows[i]["flags"] = ocr.flags(items, height)


def _blocks(cuts: list[float], duration: float, min_s: float, max_s: float) -> list[tuple[float, float]]:
    bounds = [t for t in cuts if 0 <= t <= duration + 0.01]
    out, t = [], 0.0
    while t < duration - max(1.5, min_s * 0.5):
        hi = min(duration, t + max_s)
        ends = [c for c in bounds if t + min_s - 0.05 <= c <= hi + 0.15]
        end = ends[-1] if ends else hi
        if end - t < min(min_s, 2.5):
            break
        out.append((round(t, 2), round(min(duration, end), 2)))
        t = end
    return out


def _make_segment(a: float, b: float, rows: list[dict], candidate: MediaCandidate, dossier: Dossier,
                  work: Path, transcript: str = "") -> Segment:
    frs = [r for r in rows if a - 0.2 <= r["t"] <= b + 0.2] or rows[:1]
    verdict, feat, ocr_text = _verdict(frs, candidate, dossier, transcript)
    best = max(frs, key=lambda r: r["g"].get("event", 0))
    thumb = work / "thumbs"
    thumb.mkdir(parents=True, exist_ok=True)
    dest = thumb / f"t_{int(a * 10):05d}.jpg"
    if not dest.exists():
        shutil.copyfile(best["path"], dest)
    return Segment(
        start=a, end=b, label=verdict["label"], confidence=verdict["confidence"],
        relevance=verdict["relevance"], usable=1.0 if verdict["decision"] == "accept" else 0.0,
        decision=verdict["decision"], reasons=verdict["reasons"],
        features={**feat, "treatment": verdict["treatment"]},
        transcript=transcript, ocr=[ocr_text[:300]] if ocr_text else [],
        keyframes=[str(dest)],
    )


def _verdict(frs: list[dict], candidate: MediaCandidate, dossier: Dossier, transcript: str):
    def avg(key: str) -> float:
        return sum(r["g"].get(key, 0.0) for r in frs) / len(frs) if frs else 0.0

    brands, ad, breaking, lower, chars = set(), False, False, False, 0
    ocr_text = []
    for r in frs:
        fl = r.get("flags") or {}
        brands.update(fl.get("brands") or [])
        ad = ad or bool(fl.get("ad"))
        breaking = breaking or bool(fl.get("breaking"))
        lower = lower or bool(fl.get("lower_third"))
        chars += int(fl.get("chars") or 0)
        ocr_text += [i["text"] for i in r.get("ocr") or []]
    text = " ".join(ocr_text + ([transcript] if transcript else []))
    hits = match_text(text, dossier) if text.strip() else {}
    feat = {
        "event": avg("event"), "neg": avg("neg"), "anchor": avg("anchor"), "talking_head": avg("talking_head"),
        "podium": avg("podium"), "ad": avg("ad"), "title": avg("title"), "crowd": avg("crowd"),
        "meeting": avg("meeting"), "blank": avg("blank"), "screen": avg("screen_recording"),
        "face_ratio": max((r["face"]["max_ratio"] for r in frs), default=0),
        "face_center": any(r["face"]["center"] and r["face"]["max_ratio"] > 0.12 for r in frs),
        "brands": sorted(brands), "ad_ocr": ad, "breaking": breaking, "lower_third": lower, "ocr_chars": chars,
        "text_score": score_hits(hits) if hits else 0.0,
        "meta_text": float(candidate.pre_breakdown.get("texto") or 0),
        "date_score": float(candidate.pre_breakdown.get("fecha") or 0),
        "trust": candidate.trust_tier,
    }
    return classify.judge(feat), feat, " ".join(ocr_text)


def _run_asr(path: str, segments: list[Segment], candidate: MediaCandidate, dossier: Dossier, settings, emit) -> None:
    if not settings.asr_enabled or not asr.available() or not segments:
        return
    try:
        if not asr.has_audio(path):
            return
    except Exception:
        return
    budget = float(settings.asr_max_seconds)
    windows = []
    ranked = sorted(segments, key=lambda s: (s.decision != "accept", s.decision != "review", -s.relevance))
    for seg in ranked:
        if seg.decision == "reject" or budget < 8:
            continue
        length = min(36.0, seg.duration, budget)
        if length < 3:
            continue
        windows.append((seg.start, seg.start + length))
        budget -= length
        if len(windows) >= 3:
            break
    if not windows:
        return
    emit("analyze", f"{candidate.id}: transcribiendo {sum(b - a for a, b in windows):.0f}s")
    try:
        result = asr.transcribe_windows(path, windows, settings.whisper_model)
    except Exception as exc:
        emit("warning", f"ASR omitido en {candidate.id}: {str(exc)[:160]}")
        return
    by_start = {s.start: s for s in segments}
    rows_by_seg = {}
    for seg in segments:
        texts = [p["text"] for p in result.get("segments") or [] if p["end"] >= seg.start and p["start"] <= seg.end]
        if not texts:
            continue
        seg.transcript = " ".join(texts)[:1200]
        rows_by_seg[seg.start] = texts
    # Reevalúa solo los tramos con voz, conservando el fotograma.
    for seg in segments:
        if not seg.transcript:
            continue
        # El veredicto anterior está en el segmento; se refuerza con la voz.
        hits = match_text(seg.transcript + " " + " ".join(seg.ocr), dossier)
        spoken = score_hits(hits)
        if spoken <= float((seg.features or {}).get("text_score") or 0):
            continue
        feat = dict(seg.features or {})
        feat["text_score"] = spoken
        verdict = classify.judge(feat)
        seg.label, seg.decision = verdict["label"], verdict["decision"]
        seg.confidence, seg.relevance = verdict["confidence"], verdict["relevance"]
        seg.reasons = verdict["reasons"] + [f"voz: «{seg.transcript[:140]}»"]
        seg.features = {**feat, "treatment": verdict["treatment"]}
        seg.usable = 1.0 if seg.decision == "accept" else 0.0
    del by_start, rows_by_seg
