"""Léxico multilingüe mínimo por tipo de acontecimiento y descripciones visuales para CLIP.

Los términos son cortos a propósito: las búsquedas de Commons/Archive usan AND entre palabras,
y consultas largas devuelven 0 resultados (comprobado experimentalmente, ver RESEARCH.md).
"""
from __future__ import annotations

KIND_TERMS: dict[str, dict[str, list[str]]] = {
    "earthquake": {"es": ["terremoto", "sismo"], "en": ["earthquake"], "pt": ["terremoto"], "ru": ["землетрясение"],
                   "uk": ["землетрус"], "zh": ["地震"], "ja": ["地震"], "tr": ["deprem"], "fr": ["séisme"],
                   "de": ["Erdbeben"], "ar": ["زلزال"], "my": ["ငလျင်"], "id": ["gempa"]},
    "election": {"es": ["elecciones"], "en": ["election"], "pt": ["eleição"], "ru": ["выборы"], "uk": ["вибори"],
                 "fr": ["élection"], "de": ["Wahl"], "zh": ["选举"], "tr": ["seçim"], "ar": ["انتخابات"]},
    "war": {"es": ["guerra"], "en": ["war"], "pt": ["guerra"], "ru": ["война"], "uk": ["війна"], "fr": ["guerre"],
            "de": ["Krieg"], "zh": ["战争"], "ar": ["حرب"], "he": ["מלחמה"], "tr": ["savaş"]},
    "conference": {"es": ["cumbre"], "en": ["summit"], "pt": ["cúpula"], "ru": ["саммит"], "fr": ["sommet"],
                   "de": ["Gipfel"], "zh": ["峰会"], "ar": ["قمة"]},
    "sports": {"es": ["final", "partido"], "en": ["final", "match"], "pt": ["final"], "fr": ["finale"], "de": ["Finale"],
               "ru": ["финал"], "ar": ["نهائي"]},
    "policy": {"es": ["aranceles", "decreto"], "en": ["tariffs", "executive order"], "pt": ["tarifas"],
               "fr": ["droits de douane"], "de": ["Zölle"], "ru": ["пошлины"], "zh": ["关税"]},
    "disaster": {"es": ["desastre"], "en": ["disaster"], "pt": ["desastre"], "fr": ["catastrophe"]},
    "other": {},
}

# Pistas en el texto de la noticia (normalizadas, sin acentos) para clasificar el tipo.
KIND_CUES: dict[str, list[str]] = {
    "earthquake": ["terremoto", "sismo", "temblor", "earthquake", "magnitud", "replica", "epicentro", "richter", "tsunami"],
    "election": ["eleccion", "elecciones", "balotaje", "comicios", "votacion", "presidenciales", "election", "runoff",
                 "escrutinio", "urnas", "candidato", "sufragio", "segunda vuelta"],
    "war": ["guerra", "ofensiva", "bombardeo", "misil", "invasion", "alto el fuego", "tregua", "war", "frente de batalla",
            "drones", "ejercito", "tropas", "ataque militar", "conflicto armado"],
    "conference": ["cumbre", "conferencia", "asamblea general", "g20", "g7", "cop", "foro", "summit", "reunion de lideres",
                   "cancilleres", "onu", "brics", "otan"],
    "sports": ["final", "partido", "campeonato", "mundial", "copa", "liga", "gol", "torneo", "juegos olimpicos",
               "seleccion", "campeon", "futbol", "tenis", "formula 1", "mundial de"],
    "policy": ["aranceles", "arancel", "decreto", "orden ejecutiva", "reforma", "sanciones", "tarifas", "ley", "impuesto",
               "tariffs", "proclamacion"],
    "disaster": ["huracan", "inundacion", "incendio forestal", "erupcion", "sequia", "tormenta", "desastre", "alud"],
}

# Descripciones visuales (inglés, para CLIP zero-shot) de lo que SÍ es imagen del acontecimiento.
VISUAL_PROMPTS: dict[str, list[str]] = {
    "earthquake": ["collapsed buildings after an earthquake", "rescue workers searching rubble", "cracked road and damaged houses",
                   "people evacuating on a street after an earthquake"],
    "election": ["voters casting ballots at a polling station", "election officials counting ballots",
                 "a candidate speaking to supporters at a rally", "a long queue of people waiting to vote"],
    "war": ["military vehicles and soldiers", "buildings destroyed by shelling", "smoke rising over a city after an attack",
            "soldiers on a battlefield"],
    "conference": ["world leaders sitting at a summit table with flags", "delegates in a large conference hall",
                   "leaders posing for a group photo", "a head of state shaking hands with another leader"],
    "sports": ["football players on a pitch during a match", "fans celebrating in a stadium", "players lifting a trophy",
               "a goal being scored in a stadium"],
    "policy": ["a president signing a document at a desk", "an official speaking at a podium with flags",
               "cargo containers at a port", "automobiles on an assembly line"],
    "disaster": ["flooded streets and houses", "wildfire burning a forest", "damaged buildings after a storm"],
    "other": ["people at a public event", "a news event happening outdoors"],
}

# Lo que NO es material del acontecimiento (para descartar).
NEGATIVE_PROMPTS: list[str] = [
    "a news anchor sitting at a studio desk",
    "a television news studio",
    "a presenter talking to the camera in front of a screen",
    "a television commercial advertisement",
    "a title card with text on a plain background",
    "a logo animation",
    "a split screen with several talking heads",
]
