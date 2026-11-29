"""Configuración por variables de entorno (ver .env.example)."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path


def load_dotenv(path: str | os.PathLike = ".env") -> None:
    """Cargador mínimo de .env (no pisa variables ya definidas)."""
    p = Path(path)
    if not p.is_file():
        return
    for line in p.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def _int(name: str, default: int) -> int:
    try:
        return int(os.environ.get(name, default))
    except (TypeError, ValueError):
        return default


def _float(name: str, default: float) -> float:
    try:
        return float(os.environ.get(name, default))
    except (TypeError, ValueError):
        return default


def _bool(name: str, default: bool) -> bool:
    v = os.environ.get(name)
    if v is None:
        return default
    return v.strip().lower() in ("1", "true", "yes", "si", "sí", "on")


def _str(name: str, default: str = "") -> str:
    return os.environ.get(name, default)


@dataclass
class Settings:
    # --- rutas
    data_dir: Path = field(default_factory=lambda: Path(_str("DATA_DIR", "data")))
    # --- identidad HTTP (Wikimedia, NASA, etc. exigen un User-Agent identificable)
    contact: str = field(default_factory=lambda: _str("CONTACT_EMAIL", "contacto@noticias.lat"))
    # --- concurrencia y recursos
    job_workers: int = field(default_factory=lambda: _int("JOB_WORKERS", 1))
    search_threads: int = field(default_factory=lambda: _int("SEARCH_THREADS", 4))
    max_parallel_downloads: int = field(default_factory=lambda: _int("MAX_PARALLEL_DOWNLOADS", 3))
    max_parallel_analysis: int = field(default_factory=lambda: _int("MAX_PARALLEL_ANALYSIS", 1))
    max_parallel_renders: int = field(default_factory=lambda: _int("MAX_PARALLEL_RENDERS", 1))
    min_free_disk_mb: int = field(default_factory=lambda: _int("MIN_FREE_DISK_MB", 1024))
    min_free_ram_mb: int = field(default_factory=lambda: _int("MIN_FREE_RAM_MB", 400))
    stage_max_attempts: int = field(default_factory=lambda: _int("STAGE_MAX_ATTEMPTS", 2))
    job_max_attempts: int = field(default_factory=lambda: _int("JOB_MAX_ATTEMPTS", 2))
    # --- descargas / caché
    max_download_mb: int = field(default_factory=lambda: _int("MAX_DOWNLOAD_MB", 500))
    cache_max_gb: float = field(default_factory=lambda: _float("CACHE_MAX_GB", 10.0))
    api_cache_ttl_s: int = field(default_factory=lambda: _int("API_CACHE_TTL_S", 6 * 3600))
    keep_raw: bool = field(default_factory=lambda: _bool("KEEP_RAW", False))
    # --- búsqueda
    enabled_sources: str = field(default_factory=lambda: _str(
        "ENABLED_SOURCES",
        "commons,archive_org,nasa,openverse,usgs,federal_register,gdelt,youtube_official,peertube,loc"))
    max_results_per_query: int = field(default_factory=lambda: _int("MAX_RESULTS_PER_QUERY", 12))
    max_queries_per_source: int = field(default_factory=lambda: _int("MAX_QUERIES_PER_SOURCE", 8))
    max_candidates_to_download: int = field(default_factory=lambda: _int("MAX_CANDIDATES_TO_DOWNLOAD", 3))
    max_video_minutes: int = field(default_factory=lambda: _int("MAX_VIDEO_MINUTES", 18))
    # --- licencias
    allow_sharealike: bool = field(default_factory=lambda: _bool("ALLOW_SHAREALIKE", False))
    allow_nasa_media: bool = field(default_factory=lambda: _bool("ALLOW_NASA_MEDIA", True))
    youtube_download: bool = False  # Fijo: ToS de YouTube. No configurable a propósito.
    # --- análisis de video
    max_analysis_minutes: int = field(default_factory=lambda: _int("MAX_ANALYSIS_MINUTES", 45))
    frame_interval_s: float = field(default_factory=lambda: _float("FRAME_INTERVAL_S", 4.0))
    shot_threshold: float = field(default_factory=lambda: _float("SHOT_THRESHOLD", 0.32))
    whisper_model: str = field(default_factory=lambda: _str("WHISPER_MODEL", "base"))
    asr_max_seconds: int = field(default_factory=lambda: _int("ASR_MAX_SECONDS", 120))
    asr_enabled: bool = field(default_factory=lambda: _bool("ASR_ENABLED", True))
    clip_enabled: bool = field(default_factory=lambda: _bool("CLIP_ENABLED", True))
    ocr_enabled: bool = field(default_factory=lambda: _bool("OCR_ENABLED", True))
    ocr_max_frames: int = field(default_factory=lambda: _int("OCR_MAX_FRAMES", 48))
    # --- selección
    accept_threshold: float = field(default_factory=lambda: _float("ACCEPT_THRESHOLD", 0.62))
    review_threshold: float = field(default_factory=lambda: _float("REVIEW_THRESHOLD", 0.45))
    clip_min_s: float = field(default_factory=lambda: _float("CLIP_MIN_S", 3.0))
    clip_max_s: float = field(default_factory=lambda: _float("CLIP_MAX_S", 9.0))
    review_mode: str = field(default_factory=lambda: _str("REVIEW_MODE", "auto"))  # auto | manual
    # --- IA opcional (OpenAI-compatible: OpenAI, Gemini, Groq, Ollama, vLLM…)
    llm_base_url: str = field(default_factory=lambda: _str("LLM_BASE_URL"))
    llm_api_key: str = field(default_factory=lambda: _str("LLM_API_KEY"))
    llm_model: str = field(default_factory=lambda: _str("LLM_MODEL"))
    llm_max_usd_per_news: float = field(default_factory=lambda: _float("LLM_MAX_USD_PER_NEWS", 0.02))
    # --- claves opcionales de fuentes
    youtube_api_key: str = field(default_factory=lambda: _str("YOUTUBE_API_KEY"))
    pexels_api_key: str = field(default_factory=lambda: _str("PEXELS_API_KEY"))
    pixabay_api_key: str = field(default_factory=lambda: _str("PIXABAY_API_KEY"))
    # --- voz
    tts_voice: str = field(default_factory=lambda: _str("TTS_VOICE", "es-MX-JorgeNeural"))
    tts_rate: str = field(default_factory=lambda: _str("TTS_RATE", "+5%"))
    # --- render
    render_profile: str = field(default_factory=lambda: _str("RENDER_PROFILE", "landscape_720"))
    render_fps: int = field(default_factory=lambda: _int("RENDER_FPS", 30))
    render_crf: int = field(default_factory=lambda: _int("RENDER_CRF", 23))
    render_preset: str = field(default_factory=lambda: _str("RENDER_PRESET", "veryfast"))
    ffmpeg_threads: int = field(default_factory=lambda: _int("FFMPEG_THREADS", 0))
    brand_name: str = field(default_factory=lambda: _str("BRAND_NAME", "NOTICIAS.LAT"))
    brand_dir: str = field(default_factory=lambda: _str("BRAND_DIR", ""))
    font_path: str = field(default_factory=lambda: _str("FONT_PATH", ""))
    # --- web
    web_host: str = field(default_factory=lambda: _str("WEB_HOST", "127.0.0.1"))
    web_port: int = field(default_factory=lambda: _int("WEB_PORT", 8808))
    offline: bool = field(default_factory=lambda: _bool("TTSFMPEG2_OFFLINE", False))

    @property
    def jobs_dir(self) -> Path:
        return self.data_dir / "jobs"

    @property
    def cache_dir(self) -> Path:
        return self.data_dir / "cache"

    @property
    def db_path(self) -> Path:
        return self.data_dir / "jobs.sqlite3"

    @property
    def user_agent(self) -> str:
        return f"TTS-FMPEG-2.0/2.0 (Noticias.lat news video engine; {self.contact})"

    def sources(self) -> list[str]:
        return [s.strip() for s in self.enabled_sources.split(",") if s.strip()]

    def ensure_dirs(self) -> None:
        for d in (self.data_dir, self.jobs_dir, self.cache_dir):
            d.mkdir(parents=True, exist_ok=True)


def get_settings() -> Settings:
    load_dotenv()
    s = Settings()
    s.ensure_dirs()
    return s
