"""Elige fragmentos aceptados, separados en el tiempo, y fotos que sí ilustran el hecho."""
from __future__ import annotations

from ..licensing.policy import credit_line
from ..models import ClipChoice, Dossier, MediaCandidate, Segment
from ..research.queries import has_specific_topic, mentions_topic
from .prescore import date_score

_OK = ("allowed", "allowed_with_conditions")


def select_clips(candidate: MediaCandidate, segments: list[Segment], settings, limit: int = 3) -> list[ClipChoice]:
    if candidate.license_decision.status not in _OK:
        return []
    if candidate.meta.get("topic_match") is False:
        return []
    pool = [s for s in segments if s.decision == "accept" and s.duration >= min(2.5, settings.clip_min_s)]
    pool.sort(key=lambda s: (-round(s.relevance, 2), s.start))
    picked: list[Segment] = []
    for seg in pool:
        if any(abs(seg.start - p.start) < 18 for p in picked):
            continue
        picked.append(seg)
        if len(picked) >= limit:
            break
    out = []
    for i, seg in enumerate(picked):
        end = min(seg.end, seg.start + settings.clip_max_s)
        out.append(ClipChoice(
            id=f"{candidate.id}#{i}", candidate_id=candidate.id, kind="video",
            start=seg.start, end=end, status="accepted", score=seg.relevance,
            breakdown={"relevancia": seg.relevance, "confianza": seg.confidence},
            label=seg.label, visual_kind="evento" if seg.label == "event_footage" else "evento",
            reasons=list(seg.reasons), credit=credit_line(candidate), license_id=candidate.license.id,
            source_title=candidate.title, source_url=candidate.page_url,
            thumb=seg.keyframes[0] if seg.keyframes else "",
            path=candidate.local_proxy, treatment=(seg.features or {}).get("treatment") or "",
        ))
    return out


def select_images(cands: list[MediaCandidate], dossier: Dossier, settings, limit: int = 4) -> list[ClipChoice]:
    images = [c for c in cands if c.kind == "image" and c.local_proxy and c.license_decision.status in _OK
              and c.pre_breakdown.get("texto", 0) > 0]
    images.sort(key=lambda c: -c.pre_score)
    out = []
    for c in images:
        if len(out) >= limit:
            break
        if not mentions_topic(c.title + " " + c.description, dossier.headline):
            continue
        ds, why = date_score(c, dossier)
        if has_specific_topic(dossier.headline) and ds < 0.55:
            continue
        if c.license.id == "platform-free":
            kind = "ilustrativo"
        elif ds >= 0.8:
            kind = "evento"
        elif ds >= 0.4:
            kind = "archivo"
        else:
            kind = "ilustrativo"
        out.append(ClipChoice(
            id=c.id, candidate_id=c.id, kind="image", status="accepted", score=c.pre_score,
            breakdown=dict(c.pre_breakdown), label=kind, visual_kind=kind,
            reasons=[why, f"coincidencia de metadatos {c.pre_breakdown.get('texto', 0):.2f}"],
            credit=credit_line(c), license_id=c.license.id, source_title=c.title, source_url=c.page_url,
            thumb=c.local_proxy, path=c.local_proxy,
        ))
    return out
