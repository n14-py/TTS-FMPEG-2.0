"""Coincidencia tolerante (sin acentos, difusa) entre texto libre (OCR/ASR) y el léxico del expediente."""
from __future__ import annotations

import difflib
from functools import lru_cache

from ..models import Dossier
from ..util.text import norm

_STOP = {"de", "del", "la", "el", "los", "las", "of", "the", "and", "y", "en", "united", "states"}


@lru_cache(maxsize=4096)
def _term_tokens(term: str) -> tuple[str, ...]:
    return tuple(t for t in norm(term).split() if t not in _STOP and len(t) > 1)


def _tok_match(a: str, toks: set[str], fuzzy: bool) -> bool:
    if a in toks:
        return True
    if fuzzy and len(a) >= 5:
        return bool(difflib.get_close_matches(a, toks, n=1, cutoff=0.86))
    return False


def match_text(text: str, d: Dossier, fuzzy: bool = True) -> dict[str, list[str]]:
    toks = set(norm(text).split())
    out: dict[str, list[str]] = {}
    for group, terms in d.lexicon.items():
        hits = []
        for term in terms:
            tt = _term_tokens(term)
            if tt and all(_tok_match(t, toks, fuzzy) for t in tt):
                hits.append(term)
        # un nombre completo cuenta más que un apellido suelto: se deduplica por inclusión
        hits = sorted(set(hits), key=len, reverse=True)
        keep = []
        for h in hits:
            if not any(norm(h) in norm(k) for k in keep):
                keep.append(h)
        out[group] = keep[:6]
    return out


def score_hits(hits: dict[str, list[str]]) -> float:
    """0..1: personas y eventos pesan más que lugares/organizaciones."""
    s = 0.45 * bool(hits.get("people")) + 0.2 * bool(hits.get("places")) + 0.15 * bool(hits.get("orgs")) \
        + 0.3 * bool(hits.get("other")) + 0.2 * bool(hits.get("event_title"))
    return min(1.0, s)
