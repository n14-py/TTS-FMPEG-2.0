"""Clasificación de un tramo de video a partir de señales ya medidas.

No descarga ni recorta. Decide si el tramo es el acontecimiento, un discurso
oficial, un presentador, un anuncio o material ajeno, y si hay que tapar el
rótulo inferior. Las marcas de cadenas de terceros no se tapan para reutilizar
el plano: ese plano se descarta.
"""
from __future__ import annotations

_TRUST = {"official": 1.0, "agency": 0.85, "institutional": 0.75, "community": 0.45, "unknown": 0.3}


def judge(f: dict) -> dict:
    """Devuelve label, decision (accept|review|reject), reasons, treatment, confidence, relevance.

    `f` agrupa promedios del tramo: event, anchor, talking_head, podium, ad, title,
    crowd, meeting, blank, screen, neg, face_ratio, face_center, brands, ad_ocr,
    breaking, lower_third, ocr_chars, text_score, meta_text, date_score, trust.
    """
    event = float(f.get("event") or 0)
    anchor = float(f.get("anchor") or 0)
    talk = float(f.get("talking_head") or 0)
    podium = float(f.get("podium") or 0)
    ad = float(f.get("ad") or 0)
    title = float(f.get("title") or 0)
    crowd = float(f.get("crowd") or 0)
    meeting = float(f.get("meeting") or 0)
    blank = float(f.get("blank") or 0)
    neg = float(f.get("neg") or 0)
    brands = list(f.get("brands") or [])
    text_score = float(f.get("text_score") or 0)
    meta = float(f.get("meta_text") or 0)
    date_score = float(f.get("date_score") or 0)
    trust = f.get("trust") or "unknown"
    face_ratio = float(f.get("face_ratio") or 0)
    # Un primer plano oficial también es discurso: CLIP a veces no lo llama "podio".
    speech = (podium >= 0.22 or (talk >= 0.22 and face_ratio >= 0.1)
              or (face_ratio >= 0.2 and meta >= 0.7 and trust in ("official", "agency")))
    eventish = event >= 0.30 or crowd >= 0.38 or meeting >= 0.42
    # 0.85 es el mismo día o el siguiente. Una semana después ya es otro acto, aunque sea la misma fuente.
    officialish = trust in ("official", "agency") and meta >= 0.45 and date_score >= 0.85 and not brands
    reasons: list[str] = []

    def pack(label: str, decision: str, confidence: float) -> dict:
        relevance = min(1.0, 0.35 * event + 0.2 * podium + 0.15 * max(crowd, meeting) + 0.3 * text_score
                        + 0.25 * meta * max(date_score, 0.35))
        if decision == "reject":
            relevance = min(relevance, 0.34)
        treatment = ""
        if decision == "accept" and not brands and (f.get("breaking") or (f.get("lower_third") and int(f.get("ocr_chars") or 0) >= 28)):
            treatment = "cover_lower"
            reasons.append("hay un rótulo inferior: se recorta esa franja y se tapa con el crédito de la fuente")
        return {"label": label, "decision": decision, "reasons": reasons, "treatment": treatment,
                "confidence": round(confidence, 2), "relevance": round(relevance, 3)}

    if f.get("ad_ocr") or (ad >= 0.55 and event < 0.2):
        reasons.append("señales de anuncio o pieza promocional")
        return pack("ad_or_promo", "reject", 0.7)
    if brands and (anchor >= 0.22 or talk >= 0.30 or f.get("breaking")):
        reasons.append("marca de un medio de terceros (" + ", ".join(brands[:3]) + "): no se reutiliza ni se le tapa el logo")
        return pack("anchor_studio" if anchor >= talk else "reporter_package", "reject", 0.8)
    if brands and event >= 0.28:
        reasons.append("reportaje ajeno sobre el hecho (" + ", ".join(brands[:3]) + ")")
        return pack("reporter_package", "reject", 0.75)
    if blank >= 0.62 and event < 0.15:
        reasons.append("plano vacío o negro")
        return pack("unrelated", "reject", 0.6)
    if title >= 0.55 and event < 0.15 and podium < 0.2:
        reasons.append("placa o gráfico de título, sin imagen del hecho")
        return pack("title_graphics", "reject", 0.6)
    if anchor >= 0.45 and face_ratio >= 0.16 and event < 0.25 and not officialish:
        reasons.append("presentador en estudio")
        return pack("anchor_studio", "reject", 0.7)

    if officialish and (speech or eventish or meeting >= 0.22):
        label = "official_speech" if speech else "event_footage"
        reasons.append("fuente oficial, fecha coincidente y sin marca de otra cadena")
        if speech:
            reasons.append("plano de discurso o podio")
        else:
            reasons.append("imagen compatible con el tipo de acontecimiento")
        if text_score >= 0.3:
            reasons.append("el texto en pantalla o la voz coinciden con el expediente")
        return pack(label, "accept", 0.78 if text_score < 0.3 else 0.9)

    corroborated = date_score >= 0.85 and (text_score >= 0.35 or meta >= 0.55)
    if (speech or eventish) and corroborated and not brands:
        label = "official_speech" if speech and trust in ("official", "agency", "institutional") else "event_footage"
        reasons.append("la imagen coincide con el hecho y el texto o los metadatos lo corroboran")
        return pack(label, "accept", 0.72)

    if eventish and not brands and meta >= 0.4:
        reasons.append("parece el hecho, pero falta corroboración suficiente")
        return pack("event_footage", "review", 0.45)
    if speech and not brands and trust in ("official", "agency"):
        reasons.append("discurso de fuente oficial sin corroborar la fecha o el texto")
        return pack("official_speech", "review", 0.4)
    if neg >= 0.55 and event < 0.18:
        reasons.append("la imagen se parece más a un estudio o a una pieza gráfica que al hecho")
        return pack("unrelated", "reject", 0.55)
    reasons.append("sin correspondencia suficiente con la noticia")
    return pack("unrelated", "reject", 0.5)


def trust_value(tier: str) -> float:
    return _TRUST.get(tier or "", 0.3)
