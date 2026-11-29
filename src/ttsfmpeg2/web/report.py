"""Informe HTML del job: el video, el expediente y por qué entró o salió cada fragmento."""
from __future__ import annotations

import html
from pathlib import Path


def write_report(job: Path, news: dict, dossier: dict, candidates: list[dict], segments: dict[str, list[dict]],
                 clips: list[dict], qa: dict) -> Path:
    def esc(v) -> str:
        return html.escape(str(v if v is not None else ""))

    rows = []
    for c in candidates:
        if c.get("status") in ("skipped",):
            continue
        rows.append(
            f"<tr><td>{esc(c.get('pre_score'))}</td><td>{esc(c.get('source'))}</td><td>{esc(c.get('kind'))}</td>"
            f"<td>{esc(c.get('date'))}</td><td>{esc((c.get('license') or {}).get('id'))}</td>"
            f"<td>{esc((c.get('license_decision') or {}).get('status'))}</td><td>{esc(c.get('status'))}</td>"
            f"<td>{esc(c.get('title'))}</td></tr>")
    seg_html = []
    for cid, segs in segments.items():
        items = []
        for s in segs:
            if s.get("decision") == "reject" and len(items) > 12:
                continue
            items.append(f"<li><b>{esc(s.get('decision'))}</b> {esc(s.get('start'))}–{esc(s.get('end'))}s "
                         f"{esc(s.get('label'))}: {esc('; '.join(s.get('reasons') or []))}</li>")
        if items:
            seg_html.append(f"<h3>{esc(cid)}</h3><ul>{''.join(items[:16])}</ul>")
    chosen = "".join(f"<li>{esc(c.get('start'))}–{esc(c.get('end'))}s {esc(c.get('label'))} "
                     f"{esc(c.get('treatment') or 'sin recorte de rótulo')} — {esc(c.get('credit'))}</li>" for c in clips)
    notes = "".join(f"<li>{esc(n)}</li>" for n in (dossier.get("notes") or []))
    ev = dossier.get("event") or {}
    body = f"""<!doctype html>
<html lang="es"><head><meta charset="utf-8"><title>{esc(news.get('title'))}</title>
<style>
body{{margin:0;background:#0e1525;color:#f4f7fb;font:16px/1.45 "DejaVu Sans",sans-serif}}
main{{max-width:1100px;margin:0 auto;padding:28px}}
h1{{font-size:28px}} video{{width:100%;background:#000;border-radius:8px}}
table{{border-collapse:collapse;width:100%;font-size:13px}} td,th{{border-bottom:1px solid #243049;padding:6px;text-align:left;vertical-align:top}}
.bad{{color:#ff8b8b}} .ok{{color:#b6f3c0}}
</style></head><body><main>
<p>NOTICIAS.LAT</p>
<h1>{esc(news.get('title'))}</h1>
<p>{esc((ev.get('kind')))} · {esc(ev.get('date_start'))} · {esc(ev.get('date_basis'))}</p>
<video src="final.mp4" controls></video>
<p class="{ 'ok' if qa.get('ok') else 'bad' }">QA: {'aprobado' if qa.get('ok') else 'con observaciones'} · {esc(qa.get('duration'))}s</p>
<ul>{''.join(f'<li>{esc(p)}</li>' for p in qa.get('problems') or [])}</ul>
<h2>Fragmentos usados</h2><ul>{chosen or '<li>Solo gráficos propios: no hubo fragmento verificable.</li>'}</ul>
<h2>Notas del expediente</h2><ul>{notes or '<li>Sin notas.</li>'}</ul>
<h2>Clasificación</h2>{''.join(seg_html) or '<p>Sin análisis de video.</p>'}
<h2>Material encontrado</h2>
<table><tr><th>Puntaje</th><th>Fuente</th><th>Tipo</th><th>Fecha</th><th>Licencia</th><th>Puerta</th><th>Estado</th><th>Título</th></tr>
{''.join(rows)}</table>
</main></body></html>"""
    dest = job / "report.html"
    dest.write_text(body, encoding="utf-8")
    return dest
