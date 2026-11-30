"""De una noticia a un video: investigación, material legal, clasificación, voz y render."""
from __future__ import annotations

import traceback

from .analysis.video import analyze_video
from .config import Settings, get_settings
from .formats.board import build
from .media.documents import add_document_pages
from .media.download import choose_for_download, download_all
from .models import NewsItem, dump_json, to_dict
from .qa.checks import check
from .render.compose import render, video_description
from .research.dossier import research
from .search.engine import run_search
from .selection.clips import select_clips, select_images
from .sources.base import SearchContext
from .storage.resources import Resources
from .storage.workspace import Workspace, keep_only_final
from .tts.engine import synthesize
from .util.http import Http
from .util.text import slugify
from .web.report import write_report


def produce(news: NewsItem, settings: Settings | None = None, emit=None) -> dict:
    settings = settings or get_settings()
    settings.ensure_dirs()
    if not news.id:
        news.id = slugify(news.title) or "noticia"
    log = emit or (lambda kind, msg, **kw: print(f"[{kind}] {msg}", flush=True))
    ws = Workspace(settings)
    job = ws.job_dir(news.id)
    http = Http(settings.user_agent, settings.cache_dir, settings.api_cache_ttl_s, offline=settings.offline)
    dump_json(news, job / "news.json")
    try:
        return _run(news, settings, log, job, http)
    except Exception as exc:
        (job / "error.txt").write_text(traceback.format_exc(), encoding="utf-8")
        log("error", str(exc)[:300])
        raise


def _run(news, settings, log, job, http) -> dict:
    dossier = research(news, http, settings, log)
    dump_json(dossier, job / "dossier.json")
    candidates, searches = run_search(dossier, http, settings, log)
    dump_json(searches, job / "searches.json")
    chosen = choose_for_download(candidates, settings)
    log("download", f"{len(chosen)} archivos por bajar de {len(candidates)} candidatos")
    records = download_all(chosen, http, settings, Resources(settings), settings.cache_dir / "media",
                           SearchContext(http, settings, dossier, log), log)
    dump_json(records, job / "downloads.json")
    dump_json(candidates, job / "candidates.json")

    analyses: dict[str, list] = {}
    clips = []
    for cand in chosen:
        if cand.kind != "video" or not cand.local_proxy:
            continue
        try:
            segments = analyze_video(cand.local_proxy, cand, dossier, settings, job / "analysis" / slugify(cand.id), log)
        except Exception as exc:
            cand.status_reasons.append(f"análisis fallido: {str(exc)[:180]}")
            log("warning", f"análisis {cand.id}: {str(exc)[:180]}")
            continue
        analyses[cand.id] = segments
        clips += select_clips(cand, segments, settings)
        dump_json(segments, job / "analysis" / f"{slugify(cand.id)}.json")
    images = add_document_pages(candidates, select_images(candidates, dossier, settings), job, http, settings, dossier, log)
    dump_json(clips, job / "clips.json")
    log("select", f"{len(clips)} fragmentos de video y {len(images)} fotos")

    board = build(news, dossier, clips, images, job / "gfx", http, settings)
    for scene in board.scenes:
        audio = job / "audio" / f"{scene.id}.mp3"
        log("voice", scene.narration[:80])
        scene.marks = synthesize(scene.narration, audio, news.voice or settings.tts_voice, settings.tts_rate)
        scene.audio_path = str(audio)
    dump_json(board, job / "storyboard.json")
    video = render(board, job, settings)
    licenses = {c.id: c.license_decision.status for c in candidates}
    qa = check(video, board, licenses)
    if not qa["ok"]:
        dump_json(qa, job / "qa.json")
        write_report(job, to_dict(news), to_dict(dossier), [to_dict(c) for c in candidates],
                     {k: [to_dict(s) for s in v] for k, v in analyses.items()}, [to_dict(c) for c in clips], qa)
        log("done", f"{video} qa={qa['problems']}")
        raise RuntimeError("QA no aprobado: " + "; ".join(qa["problems"]))
    description = video_description(board)
    keep_only_final(job, video, settings.cache_dir / "media")
    log("done", str(video))
    return {"job_id": news.id, "video": str(video), "qa": qa, "description": description}
