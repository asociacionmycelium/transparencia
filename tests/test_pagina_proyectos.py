"""Prueba la sección Proyectos de la página (D48, #86): la ficha y la foto de GitHub pintadas con el diseño «Hifa que crece».

Lo que ya prueba tests/test_pagina_github.py (#81) no se repite aquí: el contrato que para, el aviso
del hito que no cuadra, que con la misma foto sale lo mismo y que sin foto no para.
"""
import json
import re
import shutil
from pathlib import Path

import pytest

import genera

RAIZ = Path(__file__).resolve().parent.parent
FOTO = Path(__file__).resolve().parent / "github" / "foto.json"
FICHA = RAIZ / "docs" / "proyectos" / "ejemplo-ficha.json"


def pon_ficha(documentos):
    """Copia la ficha de ejemplo a documentos/datos/proyectos.json, sin commit: el generador lee el árbol."""
    destino = documentos / "datos" / "proyectos.json"
    destino.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(FICHA, destino)
    return destino


@pytest.fixture
def con_ficha(documentos):
    """La ficha de ejemplo en documentos/datos/proyectos.json, sin commit: el generador lee el árbol."""
    return pon_ficha(documentos)


def pagina(contenido):
    return (contenido / "index.html").read_text(encoding="utf-8")


def seccion(contenido):
    """El cuerpo de <section id="proyectos">…</section> de la página generada."""
    m = re.search(r'<section id="proyectos">(.*?)</section>', pagina(contenido), re.S)
    assert m, "la página no tiene la sección proyectos"
    return m.group(1)


def hitos(cuerpo, clase):
    """Los <li> de los hitos de una clase (alcanzado o abierto)."""
    return re.findall(rf'<li class="{clase}">.*?</li>', cuerpo, re.S)


def foto_cambiada(tmp_path, nombre, hechas, total):
    """Una copia de la foto de prueba con lo hecho de ejemplo/agenda#12 cambiado."""
    foto = json.loads(FOTO.read_text(encoding="utf-8"))
    foto["epicas"]["ejemplo/agenda#12"]["hechas"] = hechas
    foto["epicas"]["ejemplo/agenda#12"]["total"] = total
    ruta = tmp_path / nombre
    ruta.write_text(json.dumps(foto), encoding="utf-8")
    return ruta


def test_con_ficha_y_foto_salen_los_proyectos_y_sus_hitos(con_ficha, publico, contenido):
    genera.main(["--github", str(FOTO)])
    cuerpo = seccion(contenido)
    assert re.findall(r'id="proyecto-([a-z-]+)"', cuerpo) == [
        "agenda-compartida", "biblioteca-de-semillas", "taller-de-copias"]
    assert '<span class="fase en-marcha">En marcha</span>' in cuerpo
    assert '<span class="fase en-pausa">En pausa</span>' in cuerpo
    assert "<p>Un calendario libre para que las entidades del barrio no pisen sus actividades.</p>" in cuerpo
    assert "<p>Lo usan ya tres asociaciones.</p>" in cuerpo
    assert ('<a href="https://github.com/ejemplo/agenda">github.com/ejemplo/agenda</a>. Última versión: '
            '<a href="https://github.com/ejemplo/agenda/releases/tag/v1.2.0">v1.2.0</a>, del 10 de diciembre de 2026.') in cuerpo
    assert "github.com/ejemplo/taller-copias</a>. Todavía sin versiones publicadas." in cuerpo
    assert '<a class="ref" href="https://github.com/ejemplo/agenda/issues/3">agenda#3</a>' in cuerpo
    assert '<a class="ref" href="https://github.com/ejemplo/coordinacion/issues/4">ejemplo/coordinacion#4</a>' in cuerpo
    alcanzados = hitos(cuerpo, "alcanzado")
    assert any("Hecho el 28 de noviembre de 2026" in h and "ejemplo/coordinacion#4" in h for h in alcanzados)
    assert any("Marcado como hecho el 20 de noviembre de 2026" in h and "agenda#3" in h for h in alcanzados)
    abiertos = hitos(cuerpo, "abierto")
    assert len(abiertos) == 1
    assert 'pathLength="4" stroke-dasharray="1 4"' in abiertos[0]
    assert "1 de 4 partes hechas" in abiertos[0]
    assert "Sin hitos todavía: el primero llegará con su primera épica." in cuerpo
    assert "style=" not in cuerpo


def test_la_seccion_va_entre_a_la_vista_y_cuentas_y_en_la_sonda(con_ficha, publico, contenido):
    genera.main(["--github", str(FOTO)])
    html = pagina(contenido)
    ids = re.findall(r'<section id="([a-z-]+)">', html)
    i = ids.index("proyectos")
    assert ids[i - 1:i + 2] == ["a-la-vista", "proyectos", "cuentas"], ids
    sonda = re.findall(r'<li><a href="#([a-z-]+)">', html)
    j = sonda.index("proyectos")
    assert sonda[j - 1:j + 2] == ["a-la-vista", "proyectos", "cuentas"], sonda


def comprueba_llega_al_final(cuerpo):
    assert cuerpo.count("Llega cuando:") == 1
    texto = genera.LLEGA_CUANDO["proyectos"][0]
    m = re.search(r"<!--G:llega-->(.*?)<!--/G:llega-->(\s*)<div class=\"hueco\" hidden>", cuerpo, re.S)
    assert m, cuerpo
    linea = m.group(1)
    assert "Llega cuando:" in linea
    assert texto in linea
    assert ">D48</a>" in linea
    assert '/issues/84">#84</a>' in linea
    assert not re.match(r"\s*<h2>.*?</h2>\s*<!--G:llega-->", cuerpo, re.S)


def test_llega_cuando_va_al_final_junto_al_hueco(documentos, publico, contenido):
    genera.main([])
    comprueba_llega_al_final(seccion(contenido))
    pon_ficha(documentos)
    genera.main(["--github", str(FOTO)])
    comprueba_llega_al_final(seccion(contenido))


def test_sin_ficha_sale_con_su_hueco_y_su_llega_cuando(documentos, publico, contenido):
    genera.main([])
    cuerpo = seccion(contenido)
    assert "Todavía no hay fichas publicadas." in cuerpo
    assert 'class="proyecto"' not in cuerpo
    assert '<div class="hueco" hidden>' in cuerpo
    assert cuerpo.count("Llega cuando:") == 1
    genera.comprobar_huecos(pagina(contenido))


def test_sin_foto_los_hitos_abiertos_no_llevan_avance(con_ficha, publico, contenido):
    genera.main([])
    cuerpo = seccion(contenido)
    assert "Esta vez no ha llegado lo publicado en GitHub" in cuerpo
    assert 'svg class="crece"' not in cuerpo
    assert "Última versión" not in cuerpo
    assert "Marcado como hecho el 20 de noviembre de 2026" in cuerpo
    abiertos = hitos(cuerpo, "abierto")
    assert abiertos
    for h in abiertos:
        assert 'class="avance"' not in h


def test_con_cero_hechas_no_se_pinta_lo_hecho_y_sin_sub_issues_dice_sin_empezar(con_ficha, publico, contenido, tmp_path):
    genera.main(["--github", str(foto_cambiada(tmp_path, "cero.json", 0, 4))])
    abierto = hitos(seccion(contenido), "abierto")[0]
    assert 'class="falta"' in abierto
    assert 'class="hecho"' not in abierto
    assert "0 de 4 partes hechas" in abierto

    genera.main(["--github", str(foto_cambiada(tmp_path, "vacia.json", 0, 0))])
    abierto = hitos(seccion(contenido), "abierto")[0]
    assert '<span class="avance">Sin empezar</span>' in abierto
    assert "<svg" not in abierto

    genera.main(["--github", str(foto_cambiada(tmp_path, "una.json", 1, 1))])
    abierto = hitos(seccion(contenido), "abierto")[0]
    assert "1 de 1 parte hecha" in abierto


def test_una_ficha_sin_proyectos_lo_dice(documentos, publico, contenido):
    destino = documentos / "datos" / "proyectos.json"
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_text(json.dumps({"esquema": "transparencia/v1/proyectos", "proyectos": []}), encoding="utf-8")
    genera.main([])
    assert "Todavía no hay proyectos públicos." in seccion(contenido)


def test_la_descripcion_y_los_nombres_van_escapados(con_ficha, publico, contenido):
    ficha = json.loads(con_ficha.read_text(encoding="utf-8"))
    ficha["proyectos"][0]["descripcion"] = "Uno & dos\ntres"
    ficha["proyectos"][0]["hitos"][0]["nombre"] = "A & B"
    con_ficha.write_text(json.dumps(ficha), encoding="utf-8")
    genera.main([])
    cuerpo = seccion(contenido)
    assert "<p>Uno &amp; dos<br>tres</p>" in cuerpo
    assert '<span class="nombre">A &amp; B</span>' in cuerpo
