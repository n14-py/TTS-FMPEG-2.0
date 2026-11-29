"""Generar videos de noticias.

Editá la lista NOTICIAS y ejecutá, desde esta carpeta.

Linux o macOS:

    python3 -m pip install -e ".[ml]"
    python3 generar.py

Windows (PowerShell). Ahí el comando es py, no python3:

    py -m pip install -e ".[ml]"
    py generar.py

Cada noticia produce un MP4 en data/jobs/<id>/final.mp4
y un informe en data/jobs/<id>/report.html.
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
        "id": "ueno-bank",
        "title": "Paraguay: imputan a un exministro de Economía por presunto lavado de dinero en el caso Ueno Bank",
        "date": "2026-11-28",
        "body": (
            "La Fiscalía de Paraguay imputó este sábado 28 de noviembre de 2026 al exministro de Economía "
            "Carlos Fernández Valdovinos, en el marco de las investigaciones relacionadas con el caso Ueno Bank. "
            "El exfuncionario, quien formó parte del Gobierno del expresidente Santiago Peña entre 2023 y 2026, "
            "enfrenta imputaciones por presuntos delitos de administración en provecho propio, lavado de activos, "
            "cohecho pasivo agravado y asociación criminal. "
            "La investigación busca esclarecer posibles irregularidades vinculadas a operaciones financieras "
            "y responsabilidades dentro de uno de los casos que ha generado repercusión en el ámbito político "
            "y económico paraguayo. "
            "La imputación representa un nuevo capítulo en las investigaciones fiscales sobre el caso Ueno Bank. "
            "Sin embargo, las acusaciones deberán ser analizadas dentro del proceso judicial correspondiente "
            "y no constituyen una declaración de culpabilidad. "
            "El caso vuelve a poner bajo atención pública la relación entre el sistema financiero, "
            "las instituciones del Estado y los mecanismos de control sobre los recursos económicos en Paraguay."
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
        print(f"informe: {result['report']}", flush=True)


if __name__ == "__main__":
    main()
