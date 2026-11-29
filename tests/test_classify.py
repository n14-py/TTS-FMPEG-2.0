from ttsfmpeg2.analysis.classify import judge
from ttsfmpeg2.script.narration import chunks, indicator
from ttsfmpeg2.models import NewsItem


def _base(**kw):
    f = {"event": 0, "anchor": 0, "talking_head": 0, "podium": 0, "ad": 0, "title": 0, "crowd": 0,
         "meeting": 0, "blank": 0, "neg": 0, "face_ratio": 0, "face_center": False, "brands": [],
         "ad_ocr": False, "breaking": False, "lower_third": False, "ocr_chars": 0, "text_score": 0,
         "meta_text": 0, "date_score": 0, "trust": "community"}
    f.update(kw)
    return f


def test_rechaza_cadena_ajena():
    d = judge(_base(brands=["cnn"], talking_head=0.6, event=0.4, meta_text=0.9, date_score=1, trust="official"))
    assert d["decision"] == "reject"
    assert d["treatment"] == ""


def test_primer_plano_oficial_sin_podio():
    d = judge(_base(talking_head=0.2, face_ratio=0.37, event=0.01, meta_text=0.9, date_score=1, trust="official"))
    assert d["decision"] == "accept"
    assert d["label"] == "official_speech"


def test_acepta_discurso_oficial():
    d = judge(_base(podium=0.4, talking_head=0.5, face_ratio=0.3, event=0.3, meta_text=0.75,
                    date_score=1, trust="official"))
    assert d["decision"] == "accept"
    assert d["label"] == "official_speech"


def test_tapa_rotulo_en_material_autorizado():
    d = judge(_base(podium=0.4, face_ratio=0.2, meta_text=0.8, date_score=1, trust="official",
                    lower_third=True, ocr_chars=40))
    assert d["decision"] == "accept"
    assert d["treatment"] == "cover_lower"


def test_otra_fecha_oficial_no_es_el_hecho():
    d = judge(_base(podium=0.45, face_ratio=0.3, meta_text=0.9, date_score=0.55, text_score=0.6, trust="official"))
    assert d["decision"] != "accept"


def test_el_tema_separa_autos_de_otros_aranceles():
    from ttsfmpeg2.research.queries import mentions_topic
    headline = "Trump anuncia aranceles del 25% a los autos importados"
    assert mentions_topic("President Trump Delivers Remarks on Auto Tariffs", headline)
    assert mentions_topic("Adjusting Imports of Automobiles and Automobile Parts", headline)
    assert not mentions_topic("Coal Miners at the White House: Trump’s Tariffs", headline)
    assert not mentions_topic("Author: The White House. Executive Order on tariffs, Liberation Day", headline)


def test_el_credito_no_arrastra_el_codec():
    from ttsfmpeg2.licensing.policy import _short_title
    assert _short_title(
        "President Trump Delivers Remarks on Auto Tariffs (2160p 60fps VP9-128kbit AAC)-002"
    ) == "President Trump Delivers Remarks on Auto Tariffs"


def test_la_fuente_abre_sin_ruta_de_linux():
    from ttsfmpeg2.graphics.make import font, font_path, title_card
    assert font_path(True).is_file()
    assert font(22, True).getlength("Ñandutí") > 10
    out = title_card(__import__("pathlib").Path("/tmp/titulo-prueba.png"), "NOTICIAS.LAT", "Imputan al exministro", "INFORME")
    assert out.is_file() and out.stat().st_size > 1000


def test_sin_metraje_hay_al_menos_dos_videos_propios():
    from pathlib import Path
    from ttsfmpeg2.formats.board import build
    from ttsfmpeg2.models import Dossier, EventInfo
    news = NewsItem(id="t", title="Imputan al exministro por el caso del banco",
                    body="La fiscalía imputó al exministro. El caso sigue en los tribunales. No hay una condena.")
    dossier = Dossier(news_id="t", headline=news.title, event=EventInfo(date_start="2026-11-28", place="Paraguay"))
    board = build(news, dossier, [], [], Path("/tmp/gfx-motion"), None, type("S", (), {"brand_name": "NOTICIAS.LAT"})())
    body = [s for s in board.scenes if s.role != "cierre"]
    assert len(body) >= 2
    assert all(s.visuals[0].type == "motion" for s in body)
    assert {s.visuals[0].params["style"] for s in body} >= {"apertura", "puntos"}


def test_no_inventa_la_cifra():
    news = NewsItem(id="n", title="Aranceles", body="El anuncio fija aranceles del 25% a los autos importados.")
    assert indicator(news)[0] == "25%"
    said = " ".join(c["text"] for c in chunks(news, type("D", (), {"event": type("E", (), {"facts": []})()})()))
    assert "25%" in said
