"""Extracción ligera de entidades (sin LLM): secuencias de nombres propios y siglas.

Es deliberadamente simple; la validación real la hace Wikidata (`wikidata.resolve`):
una cadena que no resuelve a una entidad notable se descarta.
"""
from __future__ import annotations

import re

from ..util.text import strip_accents

_CONNECT = {"de", "del", "la", "las", "los", "el", "of", "the", "da", "do", "dos", "van", "von", "bin", "al"}
_SKIP_START = set("""el la los las un una unos unas este esta estos estas ese esa esos esas aquel aquella en por para con sin
sobre tras entre desde hasta ante bajo segun durante mediante ayer hoy mañana manana ademas tambien sin embargo pero aunque
como cuando donde mientras si no ya asi mas menos muy todo toda todos todas cada otro otra otros otras ningun ninguna algun
alguna the a an in on at of and but for with after before while according lunes martes miercoles jueves viernes sabado domingo
enero febrero marzo abril mayo junio julio agosto septiembre setiembre octubre noviembre diciembre su sus mi tu nuestro nuestra
presidente presidenta ministro ministra gobierno segun fuentes informo anuncio dijo afirmo aseguro""".split())
_TITLES = {"presidente", "presidenta", "ministro", "ministra", "secretario", "secretaria", "senador", "senadora",
           "canciller", "primer", "primera", "rey", "reina", "papa", "gobernador", "gobernadora", "alcalde", "doctor",
           "dr", "sr", "sra", "general", "coronel", "lider", "líder", "candidato", "candidata", "expresidente"}
_WORD = re.compile(r"[A-ZÁÉÍÓÚÑÜ][\wÁÉÍÓÚÑÜáéíóúñü'’\-]*|[a-záéíóúñü]+|\d+|[^\w\s]", re.UNICODE)
_ACRONYM = re.compile(r"^[A-ZÁÉÍÓÚÑ]{2,6}$")


def _is_cap(w: str) -> bool:
    return bool(w) and w[0].isupper()


def extract(text: str) -> list[str]:
    """Devuelve cadenas candidatas a entidad, en orden de aparición, sin duplicados."""
    text = re.sub(r"\bEE\.?\s?UU\.?", "Estados Unidos", text)
    words = [w for w in _WORD.findall(text)]
    out: list[str] = []
    i, n = 0, len(words)
    sentence_start = True
    while i < n:
        w = words[i]
        if w in ".!?¿¡:":
            sentence_start = True
            i += 1
            continue
        if not _is_cap(w) or not re.match(r"\w", w):
            if not re.match(r"[\s,;]", w):
                sentence_start = sentence_start and w.isdigit()
            i += 1
            continue
        # arranca una secuencia capitalizada (admitiendo conectores internos)
        j = i
        seq = [w]
        j += 1
        while j < n:
            nw = words[j]
            if _is_cap(nw) and re.match(r"\w", nw):
                seq.append(nw)
                j += 1
            elif nw.lower() in _CONNECT and j + 1 < n and _is_cap(words[j + 1]) and re.match(r"\w", words[j + 1]):
                seq.append(nw)
                j += 1
            else:
                break
        # quitar cargos/artículos capitalizados al inicio de oración
        while seq and (strip_accents(seq[0].lower()) in _SKIP_START or seq[0].lower() in _TITLES) and (sentence_start or len(seq) > 1):
            seq.pop(0)
            sentence_start = False
        while seq and seq[-1].lower() in _CONNECT:
            seq.pop()
        sentence_start = False
        if seq and j < n and re.fullmatch(r"(19|20)\d\d", words[j]) and len(seq) == 1 + 0:
            seq.append(words[j])
            j += 1
        if seq:
            cand = " ".join(seq).strip(" .-")
            single = len(seq) == 1
            if single and (strip_accents(cand.lower()) in _SKIP_START or len(cand) < 3):
                pass
            elif cand not in out:
                out.append(cand)
        i = j
    return out


def kind_guess(s: str) -> str | None:
    if _ACRONYM.match(s):
        return "org"
    return None
