# Análisis del generador original (TTS-FMPEG)

> **Alcance y transparencia.** El repositorio `n14-py/TTS-FMPEG` **no es accesible**
> con la conexión de GitHub de este entorno (no existe o no está concedido a la
> app de Cursor). Sí lo son sus dos derivados directos, que comparten ~90 % del
> código: `TTS-FMPEG-lfaf` (video horizontal 1280x720, "formato largo") y
> `TTS-FMPEG-SHORT` (vertical 1080x1920). Este análisis se hizo leyendo el
> código completo de ambos (clonados solo para lectura en un directorio
> temporal; **no se modificó ni se copió código ni credenciales**).
> Si el original difiere de estos derivados, conviene revisar este documento.

## 1. Cómo funciona hoy (flujo real)

```
Noticias.lat API (Node)  ──POST /generate_video──▶  Worker Flask (Gunicorn, 1 worker, 8 hilos)
   escenas ya decididas                                   │ un lock en memoria: 1 video a la vez
   (texto, voz, imagen,                                   ▼
    término Pexels, mapa…)                       main_orchestrator.process_video_payload
                                                          │  por cada escena:
                                  ┌───────────────────────┼───────────────────────────┐
                                  ▼                       ▼                           ▼
                           tts_engine (edge-tts)   media_manager (azar)      background_fetcher
                           4 voces es-*            plantilla/BGM/SFX         foto de la noticia / Pexels / Mapbox
                                  └───────────────────────┼───────────────────────────┘
                                                          ▼
                              scene_templates/ffmpeg_*.py  → 1 mp4 por escena
                              (fondo + presentador croma + drawtext + audio amix)
                                                          ▼
                              concatenar_escenas (filter_complex, re-encode) → mp4 final
                                                          ▼
                       Cloudflare R2 + YouTube (rotación de 4 cuentas) + webhook a la API
```

### Entrada
`POST /generate_video` con `x-api-key`. Cuerpo: `article_id`, `scenes[]`,
`youtube_title/description/tags`, `comentario`. Cada escena trae `type`
(`intro`, `body`, `pexels`, `mapa`, `ad_video`, `ad_mencion`), `text`, `voice`,
`bgm_mood`, `sfx_type`, `image_url`, `termino_busqueda`, `ubicacion`,
`layout_category`, `ad_media_url`, `ad_banner_url`.
**El worker no investiga nada**: quien decide qué se ve (URL de imagen, término
de stock) es la API de Node aguas arriba.

### Procesamiento de textos
Solo `sanitize_text_for_tts` (quita URLs, hashtags, comillas) y
`textwrap` para el zócalo. No hay análisis de entidades, fechas, lugares ni
estructura narrativa.

### Voces TTS
`edge-tts` (Microsoft Edge, gratuito, no oficial) con 4 voces fijas
(`es-MX-Dalia`, `es-ES-Elvira`, `es-AR-Tomas`, `es-CO-Tomas`), 3 reintentos con
backoff, timeout por intento. **No** usa las marcas de palabra que el servicio
sí entrega, así que no hay subtítulos sincronizados.

### Escenas y FFmpeg
- Cada escena = 1 invocación de FFmpeg con `filter_complex`:
  fondo (foto con *Ken Burns* aleatorio vía `zoompan`, o video de stock con
  *color grading* aleatorio) + **presentador con pantalla verde** (`chromakey`,
  bucle "ping-pong" con `reverse`) + `drawtext` en coordenadas fijas por
  plantilla (`LAYOUT_CONFIG`) + mezcla `amix` de voz/BGM/SFX (pesos 0.1/0.2-0.3).
- Duración de escena = duración del MP3 + 0,4 s (con respaldo fijo de 25 s).
- 15 FPS y `preset ultrafast/superfast` (decisión de rendimiento para un VPS
  pequeño).
- Ensamblado final: un `filter_complex` que **recodifica** todas las escenas a
  1280x720/15 fps/AAC 48 kHz estéreo (`concatenar_escenas`).

### Selección de imágenes y videos
| Tipo | Origen | Criterio |
|---|---|---|
| `body` | `image_url` (foto del artículo original) | la que mande la API; descarga con cabeceras de navegador falsas y, si falla, un proxy de Google |
| `pexels` | Pexels API | `termino_busqueda` libre; 15 resultados; 4 intentos al azar; historial de 50 ids en memoria |
| `mapa` | Mapbox | geocodificar `ubicacion` + mapa estático oscuro con pin |
| fallback | logo/`favicon.png` o color sólido | cuando todo falla |

### Cortes y subtítulos
- **No hay cortes inteligentes.** Los videos de stock se reproducen en bucle
  hasta cubrir el audio.
- **No hay subtítulos reales.** Se dibuja un único bloque de texto (máx. 3
  líneas + "…") con el *principio* de la narración durante toda la escena. El
  resto de lo que dice la voz nunca aparece en pantalla.

### Gestión de recursos (lo mejor del proyecto)
`process_guard` (procesos hijos en grupo propio, timeout y *kill* del grupo),
`service_guard` (mínimos de disco/RAM antes de aceptar tareas), watchdog de
tarea colgada, descargas con tope de bytes, limpieza de temporales, marcas
`.processing/.done` para idempotencia, `/health`, `MIN_SCENES_RATIO` para no
publicar videos recortados, `tini` como PID 1, `MALLOC_ARENA_MAX=2`.

### Tecnologías
Python 3.10, Flask + Gunicorn, edge-tts, FFmpeg/ffprobe, requests, boto3
(R2), google-api-python-client (YouTube), Docker. Node/`package.json` queda
como resto de una versión anterior.

## 2. Qué funciona bien y conviene conservar (como idea, no como código)

1. **Endurecimiento operativo**: ejecutar FFmpeg sin shell, con timeout y
   *kill* de grupo; comprobar disco/RAM antes de empezar; límites de descarga;
   limpieza agresiva; salud del servicio. → se rediseña como `util/proc.py`,
   `storage/` y `jobs/`.
2. **Idempotencia** por artículo.
3. **Concepto de escenas tipadas** con plantillas de marca. → se generaliza a
   `Format` + `Scene` + temas visuales.
4. **Normalización final de audio/video** para que el ensamblado nunca falle.
5. **Edge-TTS** como motor gratuito por defecto (se añade fallback).
6. **Contrato de webhook/API** hacia Noticias.lat (se mantendrá un adaptador
   de compatibilidad en la hoja de ruta).

## 3. Qué es demasiado básico o problemático

### Funcional
| # | Limitación | Impacto |
|---|---|---|
| 1 | No hay investigación: el material lo decide un tercero (término libre o imagen del artículo) | Imágenes genéricas; la noticia no se ve reflejada |
| 2 | Pexels por palabra clave y al azar | "Trump aranceles" → un hombre de traje; nada del acontecimiento |
| 3 | Sin análisis de contenido de video/imagen | No distingue relevante de irrelevante |
| 4 | Sin subtítulos sincronizados | Accesibilidad y retención pobres |
| 5 | Una sola estructura para todo | Todos los videos se parecen |
| 6 | Sin mapas/gráficos/líneas de tiempo reales (solo un mapa Mapbox) | Poco valor explicativo |
| 7 | Aleatoriedad (plantillas, Ken Burns, grading) como sustituto de dirección | Variedad sin significado |
| 8 | 15 FPS, `ultrafast` | Calidad baja |
| 9 | Cola de un solo elemento en memoria, sin persistencia ni reintentos de tarea | Un reinicio pierde el trabajo; la API debe reenviar |
| 10 | Sin licencias ni atribución en ninguna parte | Riesgo legal no medible |
| 11 | Sin QA del video final | Un video silencioso o negro puede publicarse |
| 12 | Sin visibilidad: solo logs | No se puede auditar qué se eligió ni por qué |

### Legal / ético / seguridad (detectado en la lectura del código)
1. **Fotos de artículos de terceros** (`image_url`) descargadas con cabeceras de
   navegador falsas (`User-Agent` de Chrome, `Referer: google.com`) y un
   *proxy* de Google para esquivar protecciones anti-hotlinking. Es la
   práctica que el nuevo sistema debe evitar: reutiliza material protegido y
   elude controles de acceso.
2. **Credenciales reales versionadas** en ambos repositorios:
   `token_*.json` (con `refresh_token`) y `client_secret_*.json` de Google
   OAuth, además de una clave de API por defecto embebida (`"secreto123456"`).
   **Recomendación urgente: revocar y rotar esos tokens** y limpiar el
   historial de git. (No se copiaron a 2.0.)
3. **Rotación de 4 cuentas/proyectos de YouTube** para repartir cuota: las
   políticas de la API de YouTube prohíben crear múltiples clientes para
   esquivar cuotas. Fuera del alcance de 2.0; si se retoma la publicación,
   debe hacerse con una única integración y la cuota concedida.
4. `curl -k` y `verify=False` (TLS sin verificar).
5. Fuentes `ARIAL*.TTF` (Microsoft, no redistribuibles) incluidas en el repo.
6. BGM/SFX sin registro de licencia.
7. `__pycache__/*.pyc` versionados.

### Deuda técnica
- `scene_builder.py`, `ffmpeg_core.concatenate_scenes` y `video_generator.py`
  son **código muerto** (no los importa nada del flujo real).
- Duplicación ~90 % entre `lfaf` y `SHORT`: cualquier mejora se hace dos veces.
- `drawtext` con rutas de fuente relativas (`arial.ttf`) que dependen del cwd.
- Las pruebas (`test_stability.py`, 793 líneas) cubren robustez y contrato,
  **ninguna** verifica que el video resultante sea correcto.
- `FONT_PATH`, coordenadas y tamaños por plantilla en un diccionario manual.

## 4. Conclusión de diseño

El original es un **motor de ensamblado** robusto, pero no un **motor de
producción periodística**: carece de la capa de investigación, de
verificación, de licencias y de edición con sentido. 2.0 conserva la disciplina
operativa y reemplaza el núcleo por: expediente por noticia → búsqueda
multifuente → puerta de licencias → análisis de video → selección explicada →
guion → ensamblado sincronizado → QA. Ver `ARCHITECTURE.md`.
