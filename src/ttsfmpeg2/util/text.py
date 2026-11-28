"""Utilidades de texto: normalización, fechas en español/inglés, tokenización."""
from __future__ import annotations

import re
import unicodedata
from datetime import date, datetime, timedelta
from typing import Optional

MONTHS = {
    "enero": 1, "febrero": 2, "marzo": 3, "abril": 4, "mayo": 5, "junio": 6, "julio": 7, "agosto": 8,
    "septiembre": 9, "setiembre": 9, "octubre": 10, "noviembre": 11, "diciembre": 12,
    "january": 1, "february": 2, "march": 3, "april": 4, "may": 5, "june": 6, "july": 7, "august": 8,
    "september": 9, "october": 10, "november": 11, "december": 12,
}
WEEKDAYS = {"lunes": 0, "martes": 1, "miercoles": 2, "jueves": 3, "viernes": 4, "sabado": 5, "domingo": 6}

STOP_ES = set("""a al algo ante antes asi aun aunque bajo cada como con contra cual cuando de del desde donde durante e el
ella ellas ellos en entre era es esa ese eso esta estaba estan este esto estos fue fueron ha han hasta hay la las le les lo
los mas me mi mientras muy ni no nos o otra otro para pero por porque que quien se sea segun ser si sin sobre su sus tambien
tras un una uno unos y ya the of and to in for on at by from with is was were be as an that this it its""".split())


def strip_accents(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c))


def norm(s: str) -> str:
    """Minúsculas, sin acentos, espacios compactados (conserva CJK/cirílico)."""
    s = unicodedata.normalize("NFKC", s or "")
    s = strip_accents(s).lower()
    s = re.sub(r"[^\w\s\-]", " ", s, flags=re.UNICODE)
    return re.sub(r"\s+", " ", s).strip()


def tokens(s: str) -> list[str]:
    return [t for t in norm(s).split() if len(t) > 1 and t not in STOP_ES]


def slugify(s: str, maxlen: int = 60) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", strip_accents(s).lower()).strip("-")
    return s[:maxlen] or "item"


def parse_iso(d: Optional[str]) -> Optional[date]:
    if not d:
        return None
    try:
        return datetime.strptime(d[:10], "%Y-%m-%d").date()
    except ValueError:
        return None


_DATE_RES = [
    # 26 de marzo de 2025 / 26 marzo 2025
    re.compile(r"\b(\d{1,2})\s+(?:de\s+)?([A-Za-zÁÉÍÓÚáéíóúñÑ]+)\s+(?:de\s+|del\s+)?(\d{4})\b"),
    # March 26, 2025
    re.compile(r"\b([A-Za-z]+)\s+(\d{1,2}),?\s+(\d{4})\b"),
]
_ISO_RE = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b")
_MONTH_YEAR_RE = re.compile(r"\b([A-Za-zÁÉÍÓÚáéíóúñÑ]+)\s+(?:de\s+|del\s+)?(\d{4})\b")
_DAY_MONTH_RE = re.compile(r"\b(\d{1,2})\s+de\s+([A-Za-zÁÉÍÓÚáéíóúñÑ]+)\b")


def extract_dates(text: str, ref: Optional[date] = None) -> list[tuple[str, str]]:
    """Devuelve [(YYYY-MM-DD o YYYY-MM, base)] encontradas en el texto."""
    out: list[tuple[str, str]] = []
    seen: set[str] = set()

    def add(v: str, basis: str) -> None:
        if v not in seen:
            seen.add(v)
            out.append((v, basis))

    for m in _ISO_RE.finditer(text):
        try:
            date(int(m[1]), int(m[2]), int(m[3]))
            add(m[0], "fecha ISO en el texto")
        except ValueError:
            pass
    for m in _DATE_RES[0].finditer(text):
        mon = MONTHS.get(strip_accents(m[2]).lower())
        if mon:
            try:
                add(date(int(m[3]), mon, int(m[1])).isoformat(), "fecha explícita en el texto")
            except ValueError:
                pass
    for m in _DATE_RES[1].finditer(text):
        mon = MONTHS.get(m[1].lower())
        if mon:
            try:
                add(date(int(m[3]), mon, int(m[2])).isoformat(), "fecha explícita en el texto")
            except ValueError:
                pass
    if not out:
        for m in _MONTH_YEAR_RE.finditer(text):
            mon = MONTHS.get(strip_accents(m[1]).lower())
            if mon:
                add(f"{int(m[2]):04d}-{mon:02d}", "mes y año en el texto")
    if not out and ref:
        for m in _DAY_MONTH_RE.finditer(text):
            mon = MONTHS.get(strip_accents(m[2]).lower())
            if mon:
                try:
                    add(date(ref.year, mon, int(m[1])).isoformat(), "día y mes con año de publicación")
                except ValueError:
                    pass
    low = strip_accents(text).lower()
    if ref and not out:
        if re.search(r"\bayer\b", low):
            add((ref - timedelta(days=1)).isoformat(), "'ayer' relativo a la publicación")
        elif re.search(r"\bhoy\b", low):
            add(ref.isoformat(), "'hoy' relativo a la publicación")
        else:
            for name, wd in WEEKDAYS.items():
                if re.search(rf"\beste {name}\b|\bel {name}\b", low):
                    delta = (ref.weekday() - wd) % 7
                    add((ref - timedelta(days=delta)).isoformat(), f"'{name}' relativo a la publicación")
                    break
    return out


def sentences(text: str) -> list[str]:
    text = re.sub(r"\s+", " ", text or "").strip()
    parts = re.split(r"(?<=[\.\!\?…])\s+(?=[A-ZÁÉÍÓÚÑ¿¡0-9\"“])", text)
    return [p.strip() for p in parts if p.strip()]


def date_distance_days(a: Optional[str], b: Optional[str]) -> Optional[int]:
    da, db = parse_iso(a), parse_iso(b)
    if not da or not db:
        return None
    return abs((da - db).days)
