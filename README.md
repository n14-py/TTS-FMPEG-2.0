# TTS-FMPEG 2.0

Motor de video para Noticias.lat. A partir del texto de una noticia busca material con licencia de reutilización, descarta planos que no son el hecho, narra con Microsoft Edge y entrega un MP4 con subtítulos. Los créditos van en la descripción del archivo, no sobre la imagen.

## Generar un video

```bash
PYTHONPATH=src python3 -m ttsfmpeg2.cli run \
  --title "Título" \
  --body "Cuerpo de la noticia, con la fecha y las cifras." \
  --date 2025-03-26
```

El MP4 queda en `data/jobs/<id>/final.mp4`. Al terminar se borra el resto de esa carpeta (audio, fotos, escenas) y también las descargas. Los créditos quedan en la descripción del MP4. Para verlos:

```bash
PYTHONPATH=src python3 -m ttsfmpeg2.cli serve
```

La voz es edge-tts (`TTS_VOICE`, por defecto `es-MX-JorgeNeural`). El resto de la configuración está en `.env.example`.

## De dónde sale la imagen

No hay una sola fuente. En cada noticia se consultan, si están habilitadas:

- Wikimedia Commons
- Internet Archive (solo ítems con licencia declarada)
- NASA
- Openverse
- USGS (sismos: ficha, ShakeMap)
- Federal Register (el PDF oficial, primera página)
- PeerTube / SepiaSearch (solo CC BY, CC BY-SA o CC0, y solo si el autor habilitó la descarga)
- Biblioteca del Congreso (solo dominio público descargable)
- YouTube de canales oficiales: solo para descubrir el video. No se descarga. Si existe en Commons, se usa esa copia.
- Pexels, solo con `PEXELS_API_KEY` y siempre etiquetado como ilustrativo

Si no hay plano utilizable, el video se arma con gráficos propios (cifra citada en la noticia, mapa de OpenStreetMap). Esos gráficos dicen que no son una foto del acontecimiento.

YouTube no se descarga: sus términos lo prohíben aunque el video declare una licencia Creative Commons.

## Qué se recorta y qué no

Cada tramo se clasifica con planos, CLIP, OCR y, si el audio decodifica, Whisper. Se descarta un presentador de otra cadena, un anuncio o un reportaje ajeno: no se le tapa el logo para reutilizarlo. La foto y el video entran enteros, sin estirarlos ni recortarlos para tapar un crédito. La atribución queda en la descripción del MP4.

## Qué se probó

Con la noticia real de los aranceles a los autos del 26 de marzo de 2025 el recorrido completo produjo un MP4 de 1280×720 con voz de Edge. El plano es el discurso de la Casa Blanca de ese día (Commons, dominio público). La página que se muestra es la Proclama 10908 del Federal Register, firmada el 26 de marzo de 2025. La cifra del 25% es un gráfico propio. Otro material de aranceles de días distintos (Liberation Day, mineros del carbón, la proclama del petróleo venezolano) queda fuera. El control de calidad de ese archivo pasó. En la misma búsqueda respondieron Archive.org, NASA, Openverse, PeerTube y YouTube, este último solo como hallazgo. No están probados con clave: YouTube Data API y Pexels.
