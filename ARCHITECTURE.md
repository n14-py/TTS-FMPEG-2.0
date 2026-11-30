# Arquitectura de TTS-FMPEG 2.0

Principio rector: **el material visual se *gana* con evidencia, no se asume.**
Cada fragmento que aparece en un video final tiene (1) una licencia que permite
usarlo, (2) un análisis de contenido que explica por qué corresponde a la
noticia y (3) un registro de atribución. Si falta algo, el material se
descarta o pasa a revisión; **nunca se inventa**.

## 1. Vista general

```
                        ┌────────────────────────── Dashboard (FastAPI + HTML) ──────────────────────────┐
                        │ noticias · expediente · búsquedas · candidatos · análisis · revisión · render   │
                        └───────────────▲───────────────────────────────────────────────▲─────────────────┘
                                        │ lee artefactos/eventos                        │ aprobar / rechazar
┌────────┐   ┌────────────────────────────────────────────────────────────────────────────────────────────┐
│ CLI /  │──▶│  JobStore (SQLite) ── JobRunner (hilos, semáforos de recursos, reintentos, reanudación)    │
│ API    │   └──────────────┬─────────────────────────────────────────────────────────────────────────────┘
└────────┘                  ▼
        Pipeline (etapas con checkpoint en disco: data/jobs/<id>/…)
  ┌────────┬───────────┬────────┬───────────┬──────────┬──────────┬────────┬────────┬─────────┬───────┬────────┐
  │ ingest │ research  │ search │ licence   │ download │ analyze  │ select │ review │ script  │ voice │ render │→ QA → entrega
  │        │ expediente│ multi- │ gate      │ proxies  │ (video)  │ + score│ (opc.) │ formato │ + subs│ + gfx  │
  └────────┴───────────┴────────┴───────────┴──────────┴──────────┴────────┴────────┴─────────┴───────┴────────┘
```

Todo lo que una etapa produce se escribe como JSON en el directorio del job:
el dashboard, los reintentos y la auditoría leen **los mismos archivos**.
No hay estado oculto en memoria.

## 2. Etapas

| Etapa | Módulo | Qué hace | Costo |
|---|---|---|---|
| `ingest` | `pipeline` | Valida la noticia, asigna id, idempotencia | 0 |
| `research` | `research/` | Extrae fechas, entidades, tipo de acontecimiento; las **resuelve** contra Wikidata/Wikipedia (etiquetas en varios idiomas, coordenadas, país → idiomas oficiales); resuelve el acontecimiento (p. ej. USGS para sismos); genera variantes de búsqueda por idioma | gratis (APIs abiertas) |
| `search` | `sources/` | Consulta en paralelo controlado todas las fuentes habilitadas; normaliza a `MediaCandidate`; registra cada consulta | gratis / claves opcionales |
| `licence` | `licensing/` | **Puerta independiente**: clasifica la licencia, exige atribución, bloquea NC/ND/desconocidas/ToS | 0 |
| `download` | `sources/` + `storage/` | Descarga **solo candidatos que pasaron la puerta y la pre-puntuación**, en versión *proxy* (240–480p) y con tope de bytes y concurrencia | red |
| `analyze` | `analysis/` | ffprobe → cortes de plano → fotogramas → CLIP (visión-texto) → OCR → Whisper (ASR) → segmentos clasificados con razones | CPU local |
| `select` | `selection/` | Puntuación multicriterio por candidato y por fragmento; extrae ventanas limpias; decide `accepted / review / rejected` con motivos | 0 |
| `review` | `web/` | (opcional) pausa hasta que una persona aprueba fragmentos | humano |
| `script` | `script/`, `formats/` | Elige formato (A–F), arma la narración **solo con hechos de la noticia y del expediente**, planifica escenas | 0 (LLM opcional) |
| `voice` | `tts/` | TTS con marcas de palabra → duración exacta y subtítulos sincronizados | gratis (edge-tts) |
| `render` | `render/`, `graphics/` | Gráficos (mapas, líneas de tiempo, indicadores, documentos), escenas FFmpeg, subtítulos ASS, créditos, concatenación | CPU local |
| `qa` | `qa/` | Duración, A/V, loudness, negros/silencios, resolución, **atribución completa**, solo clips aprobados | 0 |

## 3. Decisiones de diseño y alternativas descartadas

### 3.1 Lenguaje y runtime: Python 3.10+
Ecosistema de visión/ASR/OCR (OpenCV, ONNX, faster-whisper) y continuidad con
el original. Descartado reescribir en Node/Go: obligaría a puentes con los
modelos y no aporta valor.

### 3.2 Cola de trabajos: SQLite + hilos con semáforos (no Redis/Celery todavía)
- Un solo servidor, un solo operador: SQLite (WAL) da persistencia, reanudación
  y consultas para el dashboard **sin infraestructura**.
- Los recursos escasos se modelan con semáforos globales
  (`MAX_PARALLEL_DOWNLOADS`, `MAX_PARALLEL_ANALYSIS`, `MAX_PARALLEL_RENDERS`) y
  una guarda de RAM/disco antes de iniciar cada etapa pesada.
- `JobStore` tiene una interfaz estrecha (`enqueue/claim/update/event`): migrar
  a Redis/RQ/Celery (ROADMAP) es reemplazar una clase, no el pipeline.
- Descartado Celery+Redis ahora: más piezas móviles que operar para el mismo
  resultado a esta escala.

### 3.3 Análisis sobre *proxies*, corte desde el origen
Un video oficial puede pesar 3,6 GB (medido en las pruebas). El sistema
descarga una versión de 240–480p para analizar y, solo para los fragmentos
elegidos, **corta con FFmpeg leyendo por HTTP con *range requests*** desde una
transcodificación de 720–1080p. Resultado: RAM y disco acotados aunque el
material sea enorme.

### 3.4 La licencia es una puerta, no un puntaje
Una coincidencia perfecta no da permiso. `licensing/policy.py` decide
`allowed | allowed_with_conditions | review | blocked` **antes** de gastar
ancho de banda y otra vez antes de renderizar. La puntuación editorial nunca
puede "compensar" una licencia bloqueada.

### 3.5 YouTube: descubrimiento y corroboración, no descarga
Los Términos de YouTube y las *Developer Policies* de su API prohíben descargar,
cachear o almacenar contenido audiovisual sin autorización escrita, **aunque el
video tenga licencia CC BY** (la licencia resuelve el derecho de autor; el
contrato con YouTube es aparte). Por eso los candidatos de YouTube son
`discovery_only`: sirven para confirmar que un acontecimiento ocurrió y cuándo,
y para buscar el mismo material en un espejo libre (Commons suele alojar los
videos de la Casa Blanca con licencia de dominio público y enlace a la fuente).
Ver `SOURCES.md`.

### 3.6 Inteligencia por capas (barata primero)
1. **Reglas + APIs abiertas** (Wikidata, Wikipedia, USGS, metadatos de licencia).
2. **Modelos locales pequeños**: CLIP ViT-B/32 (ONNX), RapidOCR (ONNX),
   faster-whisper (CTranslate2, int8), OpenCV.
3. **LLM barato** *(opcional, `LLM_*`)*: solo para reescribir narración o
   resolver ambigüedades, con tope de gasto por noticia.
4. **Modelo multimodal caro** *(opcional)*: solo para fragmentos de
   confianza intermedia (zona gris), nunca para todos.
Cada decisión registra qué analizadores intervinieron, de modo que se ve qué
tan sólida es y qué falta si un modelo no está instalado.

### 3.7 No se hace reconocimiento biométrico facial
"Reconocimiento de personas" se resuelve con **evidencia verificable**:
nombres en el habla (ASR), texto en pantalla (OCR), metadatos/categorías de la
fuente y, como señal débil, similitud CLIP con el nombre. No se identifica a
nadie por su rostro (riesgo legal y de falsos positivos); se detectan rostros
solo para saber si hay un presentador en plano frontal.

### 3.8 Subtítulos desde las marcas de palabra del TTS
El TTS ya conoce el instante de cada palabra: se generan subtítulos ASS exactos
**sin** un segundo paso de ASR. Whisper se reserva para analizar el audio
*ajeno* (los videos fuente).

### 3.9 Renderizado: escenas independientes + concatenación sin recodificar
Cada escena se renderiza con un perfil fijo (resolución, fps, códecs) → la
concatenación es `-c copy` (rápida, sin RAM). Los gráficos se dibujan con
Pillow/Matplotlib a PNG y FFmpeg solo los compone: nada de `drawtext` con
escapes frágiles.

### 3.10 Etiquetado de procedencia visual
Cada plano lleva un `visual_kind`: `evento` (material del acontecimiento),
`archivo` (imagen de archivo del mismo tema), `ilustrativo`, `grafico`
(datos/mapa/línea de tiempo), `documento`. El render no superpone esa
etiqueta ni el crédito: la imagen entra a 1280×720 conservando la proporción.
La atribución exigida por la licencia va en la descripción del MP4. No hay
generación de "fotos" falsas.

## 4. Seguridad de recursos (lo que se conserva del original, mejorado)

- Subprocesos sin shell, con timeout y *kill* del grupo (`util/proc.py`).
- Guarda de disco/RAM por etapa (`storage/resources.py`).
- Tope de bytes por descarga y de duración analizable; caché con LRU por tamaño.
- Directorio de trabajo por job. Si el video sale bien, se borra todo salvo
  el MP4 final, y también las descargas de `cache/media`. *Janitor* al arrancar.
- Reintentos con *backoff* por etapa; las etapas son idempotentes y se reanudan.
- Configuración 100 % por variables de entorno (`.env.example`).
- Sin credenciales ni activos de terceros en el repositorio.

## 5. Estructura del repositorio

```
src/ttsfmpeg2/
  config.py  models.py  pipeline.py  cli.py
  util/        http.py (caché, rate-limit, reintentos)  proc.py  text.py
  storage/     workspace.py (dirs, limpieza, caché LRU)  resources.py
  jobs/        store.py (SQLite)  runner.py
  research/    entities.py  wikidata.py  event.py  queries.py  dossier.py
  sources/     base.py  commons.py  archive_org.py  nasa.py  openverse.py
               usgs.py  federal_register.py  youtube.py  gdelt.py  registry.py
  licensing/   policy.py
  analysis/    probe.py  shots.py  frames.py  vision.py  ocr.py  asr.py
               classify.py  segmenter.py  video.py
  selection/   scoring.py  clips.py
  script/      narration.py
  formats/     base.py  urgente.py  informe.py  cronologia.py
               explicativo.py  internacional.py  datos.py
  graphics/    theme.py  cards.py  maps.py  charts.py  document.py
  tts/         engine.py
  render/      scene.py  subtitles.py  assemble.py
  qa/          checks.py
  web/         app.py  templates/  static/
tests/         pruebas unitarias y de integración (sin datos simulados)
experiments/   casos de prueba reales + resultados por caso
scripts/       probe_sources.py  run_experiments.py
docs/          análisis del original, evidencia
```
