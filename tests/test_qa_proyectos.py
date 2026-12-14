"""C6 de validar-qa: la sección «Proyectos» frente a la ficha y la foto de GitHub (D48, #86, #88).

Sin red ni clúster: la página la escribe genera.py con la ficha de ejemplo de docs/proyectos/ y la
foto de prueba de tests/github/, y C6 la lee como la leería servida por QA.
"""
import json
import shutil
from pathlib import Path

import genera
import qa

RAIZ = Path(__file__).resolve().parent.parent
FOTO = Path(__file__).resolve().parent / "github" / "foto.json"
FICHA = RAIZ / "docs" / "proyectos" / "ejemplo-ficha.json"


def lee(ruta):
    return json.loads(ruta.read_text(encoding="utf-8"))


def pon_ficha(documentos):
    destino = documentos / "datos" / "proyectos.json"
    destino.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(FICHA, destino)


def pagina(contenido):
    return (contenido / "index.html").read_text(encoding="utf-8")


def test_sin_ficha_cuadra(documentos, publico, contenido):
    genera.main([])
    assert qa.proyectos_servidos(pagina(contenido), None, None) == []


def test_con_ficha_y_foto_cuadra(documentos, publico, contenido):
    pon_ficha(documentos)
    genera.main(["--github", str(FOTO)])
    assert qa.proyectos_servidos(pagina(contenido), lee(FICHA), lee(FOTO)) == []


def test_con_ficha_y_sin_foto_cuadra(documentos, publico, contenido):
    pon_ficha(documentos)
    genera.main([])
    assert qa.proyectos_servidos(pagina(contenido), lee(FICHA), None) == []


def test_la_pagina_sin_ficha_no_cuadra_con_una_ficha(documentos, publico, contenido):
    genera.main([])
    mal = qa.proyectos_servidos(pagina(contenido), lee(FICHA), lee(FOTO))
    assert any("la ficha dice" in m for m in mal), mal


def test_otro_avance_no_cuadra(documentos, publico, contenido):
    pon_ficha(documentos)
    genera.main(["--github", str(FOTO)])
    foto = lee(FOTO)
    foto["epicas"]["ejemplo/agenda#12"]["hechas"] = 2
    mal = qa.proyectos_servidos(pagina(contenido), lee(FICHA), foto)
    assert mal == ["agenda-compartida: el avance de ejemplo/agenda#12 dice «1 de 4 partes hechas»"], mal


def test_la_pagina_con_foto_no_cuadra_si_el_contenido_no_la_lleva(documentos, publico, contenido):
    pon_ficha(documentos)
    genera.main(["--github", str(FOTO)])
    mal = qa.proyectos_servidos(pagina(contenido), lee(FICHA), None)
    assert any("sin foto" in m for m in mal) and any("dice «1 de 4 partes hechas»" in m for m in mal), mal


def test_otro_orden_de_hitos_no_cuadra(documentos, publico, contenido):
    pon_ficha(documentos)
    genera.main(["--github", str(FOTO)])
    ficha = lee(FICHA)
    p = next(p for p in ficha["proyectos"] if len(p["hitos"]) > 1)
    p["hitos"].reverse()
    mal = qa.proyectos_servidos(pagina(contenido), ficha, lee(FOTO))
    assert any(m.startswith(f"{p['id']}: hitos") for m in mal), mal


def test_sin_el_hueco_de_84_no_cuadra(documentos, publico, contenido):
    genera.main([])
    html = pagina(contenido).replace('<div class="hueco" hidden><!-- Aquí irán el coste', '<div class="hueco"><!-- Aquí irán el coste')
    assert qa.proyectos_servidos(html, None, None) == ["falta el hueco oculto del coste y las horas (#84)"]


def test_sin_seccion():
    assert qa.proyectos_servidos("<main></main>", None, None) == ["no hay sección `#proyectos`"]
