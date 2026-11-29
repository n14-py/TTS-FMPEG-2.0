"""Puerta de licencias.

La licencia es un requisito INDEPENDIENTE de la relevancia: una coincidencia
perfecta con la noticia no concede permiso alguno. Este módulo decide, antes
de descargar y otra vez antes de renderizar, si un material puede usarse y con
qué obligaciones. Ante la duda: `review` o `blocked`, nunca `allowed`.

Esto es un filtro técnico, no asesoría legal. Ver SOURCES.md.
"""
from __future__ import annotations

import re
from urllib.parse import urlparse

from ..config import Settings
from ..models import License, LicenseDecision, MediaCandidate

# Identificadores normalizados
PD, CC0, BY, BYSA, BYND, BYNC, BYNCSA, BYNCND = "pd", "cc0", "cc-by", "cc-by-sa", "cc-by-nd", "cc-by-nc", "cc-by-nc-sa", "cc-by-nc-nd"
GOV_OPEN, NASA, PLATFORM_FREE, PLATFORM_TOS, UNKNOWN = "gov-open", "nasa", "platform-free", "platform-tos", "unknown"

_CC_URL = {
    "by": BY, "by-sa": BYSA, "by-nd": BYND, "by-nc": BYNC, "by-nc-sa": BYNCSA, "by-nc-nd": BYNCND,
}


def normalize_license(name: str = "", url: str = "", copyrighted: str | None = None) -> tuple[str, str]:
    """Devuelve (id_normalizado, nombre_legible). Conservador: lo no reconocido es `unknown`."""
    n = (name or "").strip()
    low = n.lower().replace("_", "-")
    u = (url or "").lower()

    m = re.search(r"creativecommons\.org/licenses/([a-z\-]+)/([0-9.]+)", u)
    if m and m[1] in _CC_URL:
        return _CC_URL[m[1]], f"CC {m[1].upper()} {m[2]}"
    if "creativecommons.org/publicdomain/zero" in u or "cc0" in low or low.startswith("cc-zero"):
        return CC0, "CC0 1.0"
    if "creativecommons.org/publicdomain/mark" in u or "public domain mark" in low:
        return PD, "Public Domain Mark"

    mm = re.match(r"^cc[\s\-]*by([\s\-]*(nc|nd|sa))*[\s\-]*([0-9.]+)?", low)
    if mm:
        parts = set(re.findall(r"\b(nc|nd|sa)\b", low.replace("-", " ")))
        ver = (mm.group(3) or "").strip()
        key = "by" + "".join("-" + p for p in ("nc", "nd", "sa") if p in parts)
        key = key.replace("by-nc-nd", "by-nc-nd")
        ident = _CC_URL.get(key, UNKNOWN)
        return ident, f"CC {key.upper()}{(' ' + ver) if ver else ''}"

    if "attribution" in low and "creative" in low:
        return BY, n
    if low in ("public domain", "pd", "pd-self", "pd-usgov", "pd-us", "pd-old", "no restrictions", "pdm") \
            or low.startswith("pd-") or "public domain" in low or low.startswith("pd "):
        return PD, n or "Dominio público"
    if copyrighted is not None and str(copyrighted).lower() == "false" and not n:
        return PD, "Dominio público"
    if "godl" in low or "government open data license" in low or "open government licence" in low:
        return GOV_OPEN, n
    if low in ("nasa", "nasa media usage guidelines"):
        return NASA, "NASA Media Usage Guidelines"
    if "pexels license" in low or "pixabay" in low:
        return PLATFORM_FREE, n
    if "youtube" in low and "standard" in low:
        return PLATFORM_TOS, n
    return UNKNOWN, n


def _short_title(title: str, limit: int = 90) -> str:
    title = re.sub(r"\s*\([^)]*\)", "", title or "")
    title = re.sub(r"[-–]\d+$", "", title)
    title = " ".join(title.split())
    if len(title) <= limit:
        return title
    return title[:limit].rsplit(" ", 1)[0] or title[:limit]


def credit_line(c: MediaCandidate) -> str:
    """Línea de crédito legible (exigida por CC BY/SA; recomendada para dominio público)."""
    host = urlparse(c.page_url).netloc or c.source
    lic = c.license
    author = (lic.author or c.creator or "autor no indicado").strip()
    parts = [f"«{_short_title(c.title)}»", author]
    if lic.id not in (PD,) and lic.name:
        parts.append(lic.name)
    elif lic.id == PD:
        parts.append("Dominio público")
    parts.append(f"vía {host}")
    return " · ".join(p for p in parts if p)


def decide(c: MediaCandidate, s: Settings) -> LicenseDecision:
    lic = c.license
    reasons: list[str] = []
    obligations: list[str] = []

    if c.discovery_only or c.source.startswith("youtube"):
        return LicenseDecision("blocked", [
            "Plataforma que prohíbe descargar o almacenar el contenido (ToS/Developer Policies de YouTube): "
            "solo descubrimiento y corroboración; se busca un espejo con licencia abierta."], [])

    if c.kind in ("article", "data"):
        # Datos y artículos no se reproducen como material; se usan como hechos con cita.
        return LicenseDecision("allowed_with_conditions", ["Dato/fuente de contexto; se cita, no se reproduce"], ["Citar la fuente"])

    lid = lic.id
    if lid in (PD, CC0):
        reasons.append(f"{lic.name or lid}: sin restricciones de derecho de autor")
        obligations.append("Crédito recomendado (procedencia)")
        if c.trust_tier not in ("official",):
            reasons.append("Dominio público declarado por un tercero: verificar procedencia")
        status = "allowed"
    elif lid == GOV_OPEN:
        status, reasons = "allowed_with_conditions", [f"Licencia de datos abiertos gubernamentales: {lic.name}"]
        obligations.append("Atribución según la licencia")
    elif lid == BY:
        status, reasons = "allowed_with_conditions", [f"{lic.name}: uso comercial y adaptación permitidos con atribución"]
        obligations.append("Atribución visible: título, autor, fuente y licencia")
    elif lid == BYSA:
        if s.allow_sharealike:
            status = "allowed_with_conditions"
            reasons = [f"{lic.name}: permitido por configuración (ALLOW_SHAREALIKE=1)"]
            obligations += ["Atribución visible", "Compartir-Igual: la obra derivada puede requerir CC BY-SA"]
        else:
            status = "review"
            reasons = [f"{lic.name}: la cláusula Compartir-Igual puede obligar a licenciar el video resultante igual; "
                       "requiere decisión editorial (ALLOW_SHAREALIKE=1 para permitirlo)"]
    elif lid in (BYND, BYNCND):
        status, reasons = "blocked", [f"{lic.name}: Sin Derivadas; recortar/editar crea una obra derivada"]
    elif lid in (BYNC, BYNCSA):
        status, reasons = "blocked", [f"{lic.name}: No Comercial; Noticias.lat es un medio comercial"]
    elif lid == NASA:
        if s.allow_nasa_media:
            status = "allowed_with_conditions"
            reasons = ["NASA: generalmente sin copyright en EE. UU.; uso informativo/editorial permitido"]
            obligations += ["Acreditar a NASA como fuente", "No sugerir respaldo de NASA ni usar su insignia como propia",
                            "Excluir material de terceros marcado como protegido"]
        else:
            status, reasons = "review", ["NASA: deshabilitado por configuración"]
    elif lid == PLATFORM_FREE:
        status = "allowed_with_conditions"
        reasons = ["Licencia de plataforma gratuita (p. ej. Pexels/Pixabay): solo material ilustrativo, nunca como prueba del hecho"]
        obligations.append("Etiquetar como «IMAGEN ILUSTRATIVA»")
    else:
        status, reasons = "blocked", ["Sin licencia verificable de reutilización"]

    if status in ("allowed", "allowed_with_conditions") and not lic.verified:
        reasons.append("La licencia no se obtuvo de un campo estructurado del origen: se envía a revisión")
        status = "review"

    if status in ("allowed", "allowed_with_conditions") and c.source in ("commons",) \
            and c.trust_tier not in ("official", "institutional"):
        reasons.append("Commons: la licencia la declara quien sube el archivo; la atribución es obligatoria y el riesgo es del usuario")

    if lid in (PD,) and c.trust_tier == "official":
        obligations.append("Puede incluir material de terceros dentro del video; el análisis marca logos/música ajenos")

    return LicenseDecision(status, reasons, obligations)


# --- Nivel de confianza editorial de la fuente -------------------------------------
_OFFICIAL = ("whitehouse", "the white house", "executive office of the president", "president of russia",
             "kremlin", "president.gov.ua", "office of the president of ukraine", "nasa", "usgs", "u.s. geological",
             "noaa", "department of", "presidência da república", "presidencia de la nación", "gov.", ".gov",
             "ministry of", "ministerio", "united nations", "un photo", "un web tv", "european commission")
_AGENCY = ("agência brasil", "agencia brasil", "ebc", "tv brasil", "xinhua", "reuters", "associated press", "afp", "efe",
           "anadolu", "tass", "bbc", "deutsche welle", "dw ")
_INSTITUTIONAL = ("university", "universidad", "museum", "museo", "library", "biblioteca", "archives", "archivo",
                  "foundation", "fundación", "ngo", "red cross", "cruz roja")


def trust_tier(creator: str, credit: str = "", page_url: str = "", categories: list[str] | None = None) -> str:
    hay = " ".join([creator or "", credit or "", page_url or "", " ".join(categories or [])]).lower()
    if any(k in hay for k in _OFFICIAL):
        return "official"
    if any(k in hay for k in _AGENCY):
        return "agency"
    if any(k in hay for k in _INSTITUTIONAL):
        return "institutional"
    return "community" if hay.strip() else "unknown"
