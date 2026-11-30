"""Línea de comandos: generar un video o abrir el informe."""
from __future__ import annotations

import argparse
import json

from .config import get_settings
from .models import NewsItem
from .pipeline import produce
from .util.text import slugify


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="ttsfmpeg2", description="Genera un video periodístico a partir de una noticia.")
    sub = parser.add_subparsers(dest="cmd", required=True)
    run = sub.add_parser("run", help="investiga, clasifica y renderiza")
    run.add_argument("--title")
    run.add_argument("--body")
    run.add_argument("--date", help="YYYY-MM-DD de publicación")
    run.add_argument("--json", dest="json_path", help="noticia en JSON")
    run.add_argument("--format", dest="format_hint", default=None)
    run.add_argument("--id", default=None)
    sub.add_parser("serve", help="sirve los videos generados")
    args = parser.parse_args(argv)
    settings = get_settings()
    if args.cmd == "serve":
        import uvicorn
        from .web.app import create_app
        uvicorn.run(create_app(settings), host=settings.web_host, port=settings.web_port)
        return
    news = _news(args)
    result = produce(news, settings)
    print(json.dumps({"video": result["video"], "description": result["description"], "qa": result["qa"]},
                     ensure_ascii=False, indent=2))


def _news(args) -> NewsItem:
    if args.json_path:
        data = json.loads(open(args.json_path, encoding="utf-8").read())
        news = NewsItem.from_dict(data)
        if not news.id:
            news.id = slugify(news.title)
        return news
    if not args.title or not args.body:
        raise SystemExit("hace falta --title y --body, o --json")
    return NewsItem(id=args.id or slugify(args.title), title=args.title, body=args.body,
                    published_at=args.date, format_hint=args.format_hint)


if __name__ == "__main__":
    main()
