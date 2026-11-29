"""Modelos de datos persistibles en JSON (expediente, candidatos, segmentos, escenas)."""
from __future__ import annotations

import dataclasses
import json
from dataclasses import dataclass, field
from typing import Any, Optional


def to_dict(obj: Any) -> Any:
    if dataclasses.is_dataclass(obj) and not isinstance(obj, type):
        return {k: to_dict(v) for k, v in dataclasses.asdict(obj).items()}
    if isinstance(obj, dict):
        return {k: to_dict(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [to_dict(v) for v in obj]
    return obj


def dump_json(obj: Any, path) -> None:
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(to_dict(obj), fh, ensure_ascii=False, indent=2, default=str)


def load_json(path, default=None):
    try:
        with open(path, "r", encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return default


def _filter(cls, d: dict) -> dict:
    names = {f.name for f in dataclasses.fields(cls)}
    return {k: v for k, v in d.items() if k in names}


# ---------------------------------------------------------------------------
# Noticia
# ---------------------------------------------------------------------------
@dataclass
class NewsItem:
    id: str
    title: str
    body: str
    lang: str = "es"
    published_at: Optional[str] = None  # ISO date (YYYY-MM-DD) de publicación
    url: Optional[str] = None
    format_hint: Optional[str] = None  # urgente|informe|cronologia|explicativo|internacional|datos
    documents: list[str] = field(default_factory=list)  # URLs de documentos oficiales a mostrar
    data: dict[str, Any] = field(default_factory=dict)  # cifras estructuradas verificables
    voice: Optional[str] = None
    profile: Optional[str] = None  # landscape_720 | landscape_1080 | vertical_1080

    @classmethod
    def from_dict(cls, d: dict) -> "NewsItem":
        return cls(**_filter(cls, d))

    @property
    def text(self) -> str:
        return f"{self.title}. {self.body}".strip()


# ---------------------------------------------------------------------------
# Expediente de investigación
# ---------------------------------------------------------------------------
@dataclass
class Entity:
    text: str  # tal como aparece en la noticia
    kind: str = "other"  # person | org | place | event | other
    qid: Optional[str] = None
    label: Optional[str] = None
    description: Optional[str] = None
    labels: dict[str, str] = field(default_factory=dict)  # idioma -> etiqueta (incluye escritura nativa)
    aliases: list[str] = field(default_factory=list)
    coords: Optional[list[float]] = None  # [lat, lon]
    country_qid: Optional[str] = None
    languages: list[str] = field(default_factory=list)  # idiomas oficiales (lugares)
    wikipedia: dict[str, str] = field(default_factory=dict)  # idioma -> URL
    confidence: float = 0.0
    ambiguous: bool = False
    evidence: list[str] = field(default_factory=list)


@dataclass
class Fact:
    text: str
    source_url: str = ""
    source_name: str = ""


@dataclass
class EventInfo:
    kind: str = "other"  # earthquake|election|war|conference|sports|policy|disaster|other
    title: str = ""
    date_start: Optional[str] = None
    date_end: Optional[str] = None
    date_basis: str = ""  # de dónde salió la fecha
    date_confidence: float = 0.0
    place: str = ""
    coords: Optional[list[float]] = None
    qid: Optional[str] = None
    labels: dict[str, str] = field(default_factory=dict)
    wikipedia: dict[str, str] = field(default_factory=dict)
    summary: str = ""
    facts: list[Fact] = field(default_factory=list)
    extra: dict[str, Any] = field(default_factory=dict)  # p. ej. datos USGS
    confidence: float = 0.0


@dataclass
class SearchQuery:
    text: str
    lang: str = "es"
    purpose: str = ""  # evento | persona | fecha | categoria | generico
    year: Optional[int] = None
    date: Optional[str] = None  # YYYY-MM-DD cuando la consulta apunta a un día
    kinds: tuple[str, ...] = ("video", "image")


@dataclass
class Dossier:
    news_id: str
    headline: str = ""
    lang: str = "es"
    event: EventInfo = field(default_factory=EventInfo)
    people: list[Entity] = field(default_factory=list)
    organizations: list[Entity] = field(default_factory=list)
    places: list[Entity] = field(default_factory=list)
    other_entities: list[Entity] = field(default_factory=list)
    dates: list[str] = field(default_factory=list)
    keywords: list[str] = field(default_factory=list)
    languages: list[str] = field(default_factory=list)  # idiomas de investigación
    queries: list[SearchQuery] = field(default_factory=list)
    lexicon: dict[str, list[str]] = field(default_factory=dict)  # grupo -> términos normalizados
    visual_prompts: list[str] = field(default_factory=list)  # descripciones (en inglés) para CLIP
    context: list[Fact] = field(default_factory=list)
    confidence: float = 0.0
    notes: list[str] = field(default_factory=list)  # limitaciones detectadas

    def all_entities(self) -> list[Entity]:
        return self.people + self.organizations + self.places + self.other_entities


# ---------------------------------------------------------------------------
# Material
# ---------------------------------------------------------------------------
@dataclass
class License:
    id: str = "unknown"  # pd|cc0|cc-by|cc-by-sa|cc-by-nd|cc-by-nc|cc-by-nc-sa|cc-by-nc-nd|gov-open|nasa|platform-tos|unknown
    name: str = ""
    url: str = ""
    author: str = ""
    credit: str = ""
    source_url: str = ""
    verified: bool = False  # confirmado por el origen de forma estructurada (no solo texto libre)
    notes: list[str] = field(default_factory=list)


@dataclass
class LicenseDecision:
    status: str = "blocked"  # allowed | allowed_with_conditions | review | blocked
    reasons: list[str] = field(default_factory=list)
    obligations: list[str] = field(default_factory=list)  # atribución, share-alike, etc.


@dataclass
class MediaCandidate:
    id: str
    source: str
    kind: str  # video | image | audio | document | data | article
    title: str
    page_url: str = ""
    description: str = ""
    date: Optional[str] = None  # YYYY-MM-DD cuando se conoce
    date_basis: str = ""
    duration: Optional[float] = None
    width: Optional[int] = None
    height: Optional[int] = None
    size_bytes: Optional[int] = None
    mime: str = ""
    original_url: str = ""
    proxy_url: str = ""  # versión liviana para analizar
    render_url: str = ""  # versión de calidad para cortar el fragmento
    thumb_url: str = ""
    language: str = ""
    categories: list[str] = field(default_factory=list)
    creator: str = ""
    trust_tier: str = "unknown"  # official | institutional | agency | community | unknown
    license: License = field(default_factory=License)
    license_decision: LicenseDecision = field(default_factory=LicenseDecision)
    discovery_only: bool = False
    meta: dict[str, Any] = field(default_factory=dict)
    found_by: list[str] = field(default_factory=list)  # consultas que lo encontraron
    # resultados de etapas posteriores
    pre_score: float = 0.0
    pre_breakdown: dict[str, float] = field(default_factory=dict)
    status: str = "found"  # found|blocked|skipped|downloaded|analyzed|selected|rejected|error
    status_reasons: list[str] = field(default_factory=list)
    local_proxy: str = ""
    local_original: str = ""

    @classmethod
    def from_dict(cls, d: dict) -> "MediaCandidate":
        d = dict(d)
        d["license"] = License(**_filter(License, d.get("license") or {}))
        d["license_decision"] = LicenseDecision(**_filter(LicenseDecision, d.get("license_decision") or {}))
        return cls(**_filter(cls, d))


# ---------------------------------------------------------------------------
# Análisis de video
# ---------------------------------------------------------------------------
@dataclass
class Segment:
    start: float
    end: float
    label: str = "unknown"
    # event_footage | official_speech | anchor_studio | reporter_package | ad_or_promo |
    # title_graphics | archive_broll | unrelated | unknown
    confidence: float = 0.0
    relevance: float = 0.0  # 0..1 correspondencia con el expediente
    usable: float = 0.0  # 0..1 apto para usar tal cual
    decision: str = "review"  # accept | review | reject
    reasons: list[str] = field(default_factory=list)
    features: dict[str, Any] = field(default_factory=dict)
    transcript: str = ""
    ocr: list[str] = field(default_factory=list)
    keyframes: list[str] = field(default_factory=list)  # rutas relativas a miniaturas

    @property
    def duration(self) -> float:
        return max(0.0, self.end - self.start)


@dataclass
class ClipChoice:
    id: str
    candidate_id: str
    kind: str  # video | image
    start: float = 0.0
    end: float = 0.0
    status: str = "review"  # accepted | review | rejected
    score: float = 0.0
    breakdown: dict[str, float] = field(default_factory=dict)
    label: str = ""
    visual_kind: str = "evento"  # evento | archivo | ilustrativo | grafico | documento
    reasons: list[str] = field(default_factory=list)
    credit: str = ""
    license_id: str = ""
    source_title: str = ""
    source_url: str = ""
    thumb: str = ""
    path: str = ""  # fragmento local ya recortado
    treatment: str = ""  # cover_lower: recorta el rótulo inferior y lo tapa con el crédito
    user_override: Optional[str] = None  # accepted|rejected (decisión humana)

    @property
    def duration(self) -> float:
        return max(0.0, self.end - self.start)


# ---------------------------------------------------------------------------
# Guion / escenas
# ---------------------------------------------------------------------------
@dataclass
class VisualItem:
    type: str  # clip | photo | map | timeline | chart | indicator | document | title | quote | outro
    ref: str = ""  # id de ClipChoice o de recurso gráfico
    params: dict[str, Any] = field(default_factory=dict)
    visual_kind: str = "evento"
    label: str = ""  # etiqueta superpuesta ("ARCHIVO", "ILUSTRATIVO", …)
    credit: str = ""
    start_frac: float = 0.0
    end_frac: float = 1.0


@dataclass
class Scene:
    id: str
    role: str  # gancho | datos | contexto | desarrollo | consecuencias | cierre …
    narration: str
    visuals: list[VisualItem] = field(default_factory=list)
    lower_third: str = ""
    duration: float = 0.0  # se fija con el TTS
    audio_path: str = ""
    marks: list[dict[str, Any]] = field(default_factory=list)  # marcas de palabra del TTS
    sfx: str = ""


@dataclass
class Storyboard:
    news_id: str
    format: str
    theme: str
    title: str
    scenes: list[Scene] = field(default_factory=list)
    credits: list[dict[str, Any]] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
