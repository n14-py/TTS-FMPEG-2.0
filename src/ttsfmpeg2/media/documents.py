"""Primera página de un documento oficial (PDF de dominio público) como plano propio."""
from __future__ import annotations

from pathlib import Path

from PIL import Image

from ..licensing.policy import credit_line
from ..models import ClipChoice, Dossier, MediaCandidate
from ..research.queries import has_specific_topic, mentions_topic
from ..util.text import slugify


def _matches(cand: MediaCandidate, dossier: Dossier) -> bool:
    """Misma fecha y, si el texto nombra el objeto (autos, petróleo…), ese objeto en el título."""
    exact = bool(dossier.event.date_start and len(dossier.event.date_start) == 10)
    if exact and float(cand.pre_breakdown.get("fecha") or 0) < 0.85:
        return False
    blob = cand.title + " " + cand.description
    if has_specific_topic(dossier.headline):
        return mentions_topic(blob, dossier.headline)
    return float(cand.pre_breakdown.get("texto") or 0) >= 0.45


def add_document_pages(candidates: list[MediaCandidate], images: list[ClipChoice], job: Path, http,
                       settings, dossier: Dossier, log=lambda *a, **k: None) -> list[ClipChoice]:
    ok = ("allowed", "allowed_with_conditions")
    docs = [c for c in candidates if c.kind == "document" and c.original_url and c.license_decision.status in ok
            and _matches(c, dossier)]
    docs.sort(key=lambda c: (-float(c.pre_breakdown.get("fecha") or 0), -c.pre_score))
    if not docs:
        return images
    cand = docs[0]
    # El nombre incluye el documento: download() no vuelve a bajar si el destino ya existe.
    stem = slugify(cand.id) or "documento"
    png = job / "docs" / f"{stem}.png"
    try:
        _render_first_page(http, cand.original_url, png, settings.max_download_mb * 1024 * 1024)
    except Exception as exc:
        log("warning", f"documento {cand.id} no se pudo mostrar: {str(exc)[:160]}")
        return images
    log("document", cand.title[:100])
    images.insert(0, ClipChoice(
        id=cand.id, candidate_id=cand.id, kind="image", status="accepted", score=cand.pre_score,
        label="documento", visual_kind="documento", path=str(png), thumb=str(png),
        credit=credit_line(cand), license_id=cand.license.id, source_title=cand.title, source_url=cand.page_url,
        reasons=["primera página del documento oficial; no es una fotografía del hecho"],
    ))
    return images


def _render_first_page(http, url: str, png: Path, max_bytes: int) -> None:
    import pypdfium2 as pdfium
    pdf_path = png.with_suffix(".pdf")
    http.download(url, pdf_path, max_bytes, label="document")
    doc = pdfium.PdfDocument(str(pdf_path))
    try:
        if len(doc) < 1:
            raise RuntimeError("PDF vacío")
        page = doc[0].render(scale=2).to_pil().convert("RGB")
    finally:
        doc.close()
    canvas = Image.new("RGB", (1280, 720), (14, 21, 37))
    # La barra de crédito ocupa la franja inferior: la página queda por encima.
    page.thumbnail((1000, 470))
    canvas.paste(page, ((1280 - page.width) // 2, 16))
    png.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(png)
