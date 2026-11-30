"""Informe local de los videos ya generados."""
from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, HTMLResponse

from ..config import Settings


def create_app(settings: Settings) -> FastAPI:
    app = FastAPI(title="TTS-FMPEG 2.0")

    @app.get("/", response_class=HTMLResponse)
    def index():
        items = []
        if settings.jobs_dir.exists():
            for d in sorted(settings.jobs_dir.iterdir(), reverse=True):
                if not d.is_dir():
                    continue
                if (d / "final.mp4").is_file():
                    items.append(f'<li><a href="/jobs/{d.name}/final.mp4">{d.name}</a></li>')
                elif (d / "report.html").is_file():
                    items.append(f'<li><a href="/jobs/{d.name}/report.html">{d.name}</a></li>')
        body = "<h1>Noticias.lat</h1>" + ("<ul>" + "".join(items) + "</ul>" if items else "<p>Todavía no hay videos.</p>")
        return f"<!doctype html><html lang='es'><meta charset='utf-8'><body style='font-family:sans-serif;background:#0e1525;color:#fff;padding:32px'>{body}</body></html>"

    @app.get("/jobs/{job_id}/{rest:path}")
    def job_file(job_id: str, rest: str):
        root = (settings.jobs_dir / job_id).resolve()
        path = (root / rest).resolve()
        if root not in path.parents and path != root:
            raise HTTPException(404)
        if not path.is_file():
            raise HTTPException(404)
        return FileResponse(path)

    return app
