"""Prueba genera.py --github (D48, #81): la ficha de proyectos y la foto de los datos públicos de GitHub.

Usa la ficha de ejemplo del contrato de #79 (docs/proyectos/ejemplo-ficha.json) y la foto de prueba
de tests/github/foto.json. Con la misma ficha y la misma foto la página sale igual; sin foto o sin
ficha no se para y lo dice; una foto o una ficha que no cumplen el contrato paran el generador.
"""
import json
import shutil
from pathlib import Path

import pytest

import genera

RAIZ = Path(__file__).resolve().parent.parent
FOTO = Path(__file__).resolve().parent / "github" / "foto.json"
FICHA = RAIZ / "docs" / "proyectos" / "ejemplo-ficha.json"


@pytest.fixture
def con_ficha(documentos):
    """La ficha de ejemplo en documentos/datos/proyectos.json, sin commit: el generador lee el árbol."""
    destino = documentos / "datos" / "proyectos.json"
    destino.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(FICHA, destino)
    return destino


def test_con_la_misma_foto_y_la_misma_ficha_la_pagina_sale_igual(con_ficha, publico, contenido):
    genera.main(["--github", str(FOTO)])
    primera = (contenido / "index.html").read_bytes()
    genera.main(["--github", str(FOTO)])
    assert (contenido / "index.html").read_bytes() == primera
    assert (contenido / "proyectos-github.json").read_text(encoding="utf-8") == FOTO.read_text(encoding="utf-8")


def test_sin_foto_la_pagina_sale_y_no_para(con_ficha, publico, contenido, capsys):
    genera.main([])
    assert (contenido / "index.html").is_file()
    assert "sin foto de GitHub" in capsys.readouterr().err
    assert not (contenido / "proyectos-github.json").exists()


def test_sin_foto_borra_la_foto_de_una_ejecucion_anterior(con_ficha, publico, contenido):
    genera.main(["--github", str(FOTO)])
    assert (contenido / "proyectos-github.json").is_file()
    genera.main([])
    assert not (contenido / "proyectos-github.json").exists()


def test_una_foto_que_no_existe_es_sin_foto(con_ficha, publico, contenido, tmp_path, capsys):
    genera.main(["--github", str(tmp_path / "no-existe.json")])
    assert (contenido / "index.html").is_file()
    assert "sin foto de GitHub" in capsys.readouterr().err
    assert not (contenido / "proyectos-github.json").exists()


def test_sin_ficha_no_para_y_lo_dice(documentos, publico, contenido, capsys):
    genera.main(["--github", str(FOTO)])
    assert (contenido / "index.html").is_file()
    assert "no tiene datos/proyectos.json" in capsys.readouterr().out
    assert not (contenido / "proyectos-github.json").exists()


def test_una_foto_que_no_cubre_la_ficha_para_y_no_escribe_nada(con_ficha, publico, contenido, tmp_path):
    foto = json.loads(FOTO.read_text(encoding="utf-8"))
    del foto["epicas"]["ejemplo/agenda#12"]
    corta = tmp_path / "foto-corta.json"
    corta.write_text(json.dumps(foto), encoding="utf-8")
    with pytest.raises(SystemExit) as e:
        genera.main(["--github", str(corta)])
    assert "le faltan épicas" in str(e.value)
    assert not (contenido / "index.html").exists()
    assert not (contenido / "proyectos-github.json").exists()


def test_una_ficha_con_un_campo_de_mas_para(con_ficha, publico, contenido):
    ficha = json.loads(con_ficha.read_text(encoding="utf-8"))
    ficha["proyectos"][0]["autor"] = "x"
    con_ficha.write_text(json.dumps(ficha), encoding="utf-8")
    with pytest.raises(SystemExit) as e:
        genera.main(["--github", str(FOTO)])
    assert "no cumple el contrato" in str(e.value)
    assert "sobran las claves" in str(e.value)


def test_un_hito_que_no_cuadra_avisa_y_no_para(con_ficha, publico, contenido, capsys):
    genera.main(["--github", str(FOTO)])
    assert "ejemplo/agenda#3 sigue abierta" in capsys.readouterr().err
    assert (contenido / "index.html").is_file()
