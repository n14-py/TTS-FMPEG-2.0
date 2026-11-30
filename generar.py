"""Generar videos de noticias.

Editá la lista NOTICIAS y ejecutá, desde esta carpeta:

    python3 generar.py

Cada noticia produce un MP4 en data/jobs/<id>/final.mp4.
Al terminar, esa carpeta solo conserva el video. Los créditos quedan
en la descripción del archivo, no en la imagen.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

from ttsfmpeg2.models import NewsItem
from ttsfmpeg2.pipeline import produce

# Una entrada por video. id es el nombre de la carpeta de salida.
# date es el día del hecho, en formato AAAA-MM-DD.
NOTICIAS = [
    {
        "id": "trump-zelenski-paz",
        "title": "Ucrania: Zelenski rechaza un acuerdo de paz impulsado por Trump y advierte que no aceptará pagar por la guerra de Rusia",
        "date": "2026-11-29",
        "body": (
            "El presidente de Ucrania, Volodímir Zelenski, rechazó una propuesta de acuerdo de paz impulsada por Estados Unidos y el presidente Donald Trump, al considerar que su país no debe asumir los costos de una guerra iniciada por Rusia. "
            "En una entrevista con Al Jazeera publicada este domingo 29 de noviembre, Zelenski afirmó que Ucrania está dispuesta a aceptar un alto el fuego a lo largo de las actuales líneas del frente como punto de partida para abrir nuevas negociaciones de paz. "
            "Sin embargo, el mandatario ucraniano dejó claro que no aceptará un acuerdo que implique trasladar a Ucrania la responsabilidad económica y política por los daños provocados durante la invasión rusa. "
            "La posición de Kiev representa un nuevo desafío para los esfuerzos diplomáticos de la administración de Donald Trump, que busca impulsar un acuerdo capaz de poner fin al conflicto armado. "
            "Las negociaciones entre Washington, Moscú y Kiev continúan enfrentando importantes diferencias, especialmente en cuestiones territoriales, garantías de seguridad y las condiciones necesarias para alcanzar una paz duradera. "
            "Ucrania busca garantías que eviten una nueva ofensiva rusa en el futuro, mientras que las condiciones planteadas por Moscú siguen generando desacuerdos con el Gobierno ucraniano. "
            "El conflicto continúa teniendo consecuencias internacionales, con repercusiones sobre la seguridad europea, los mercados energéticos y las relaciones entre las principales potencias mundiales. "
            "Por el momento, no existe un acuerdo definitivo que haya puesto fin a la guerra y las posiciones de los gobiernos involucrados siguen siendo un obstáculo para alcanzar una solución diplomática."
        ),
    },
]

def main() -> None:
    if not NOTICIAS:
        raise SystemExit("Agregá al menos una noticia en NOTICIAS, dentro de generar.py")
    for raw in NOTICIAS:
        title = (raw.get("title") or "").strip()
        body = (raw.get("body") or "").strip()
        if not title or not body:
            raise SystemExit("Cada noticia necesita title y body")
        news = NewsItem(
            id=(raw.get("id") or "").strip(),
            title=title,
            body=body,
            published_at=(raw.get("date") or raw.get("published_at") or None),
            lang=(raw.get("lang") or "es"),
            format_hint=raw.get("format"),
            voice=raw.get("voice"),
        )
        print(f"\n=== {title[:80]} ===", flush=True)
        result = produce(news)
        print(f"video:  {result['video']}", flush=True)
        print("descripción:", flush=True)
        print(result.get("description") or "", flush=True)


if __name__ == "__main__":
    main()
