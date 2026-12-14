"""Prueba contenido.py foto (D48, #81): la foto de los datos públicos de GitHub de la sección Proyectos.

Sin red: las respuestas de la API son inventadas (tests/github/respuestas.json) y llevan personas y
títulos que no deben pasar a la foto. Con la ficha de ejemplo del contrato de #79
(docs/proyectos/ejemplo-ficha.json) dan exactamente la foto de prueba, tests/github/foto.json.
"""
import json
import os
import subprocess
import sys
import urllib.error
from pathlib import Path

import pytest

import contenido
import proyectos

RAIZ = Path(__file__).resolve().parent.parent
CONTENIDO_PY = RAIZ / "web" / "contenido.py"
RESPUESTAS = RAIZ / "tests" / "github" / "respuestas.json"
FOTO = RAIZ / "tests" / "github" / "foto.json"
FICHA = RAIZ / "docs" / "proyectos" / "ejemplo-ficha.json"


def lee(ruta):
    return json.loads(ruta.read_text(encoding="utf-8"))


def pide_falso(respuestas, pedidas):
    """Un pide de prueba: apunta cada ruta en pedidas y devuelve (estado, cuerpo) de las respuestas."""
    def pide(ruta):
        pedidas.append(ruta)
        if ruta not in respuestas:
            raise AssertionError(f"se ha pedido una ruta que no está en las respuestas: {ruta}")
        r = respuestas[ruta]
        return r["estado"], r["cuerpo"]
    return pide


def foto_con(respuestas):
    return contenido.toma_foto(lee(FICHA), pide_falso(respuestas, []))


def orden_foto(*args, env=None):
    entorno = {k: v for k, v in os.environ.items() if k != "GITHUB_TOKEN"}
    if env:
        entorno.update(env)
    return subprocess.run([sys.executable, "-B", str(CONTENIDO_PY), "foto", *map(str, args)],
                          capture_output=True, text=True, env=entorno, timeout=60)


# --- toma_foto ----------------------------------------------------------------------------------

def test_la_foto_es_la_de_prueba():
    respuestas, pedidas = lee(RESPUESTAS), []
    foto = contenido.toma_foto(lee(FICHA), pide_falso(respuestas, pedidas))
    assert proyectos.escribe(foto) == FOTO.read_text(encoding="utf-8")
    assert sorted(pedidas) == sorted(respuestas)
    assert len(pedidas) == len(set(pedidas))


def test_la_foto_no_lleva_personas_ni_titulos():
    respuestas = lee(RESPUESTAS)
    texto = proyectos.escribe(foto_con(respuestas))
    prohibidos = ["persona-de-prueba", "Nombre de prueba", "Notas de prueba"]
    prohibidos += [r["cuerpo"]["title"] for r in respuestas.values() if isinstance(r["cuerpo"], dict) and "title" in r["cuerpo"]]
    assert len(prohibidos) == 6
    for texto_prohibido in prohibidos:
        assert texto_prohibido not in texto


@pytest.mark.parametrize("iso, dia", [
    ("2026-11-27T23:30:00Z", "2026-11-28"),   # invierno, UTC+1: ya es el día siguiente
    ("2026-11-27T22:59:59Z", "2026-11-27"),
    ("2026-07-01T21:59:59Z", "2026-07-01"),   # verano, UTC+2
    ("2026-07-01T22:00:00Z", "2026-07-02"),
])
def test_dia_en_madrid(iso, dia):
    assert contenido.dia_en_madrid(iso) == dia


def test_una_epica_que_no_esta_para(capsys):
    respuestas = lee(RESPUESTAS)
    respuestas["/repos/ejemplo/agenda/issues/12"] = {"estado": 404, "cuerpo": None}
    with pytest.raises(SystemExit):
        foto_con(respuestas)
    assert "ejemplo/agenda#12" in capsys.readouterr().err


def test_un_repositorio_que_no_esta_para(capsys):
    respuestas = lee(RESPUESTAS)
    respuestas["/repos/ejemplo/taller-copias"] = {"estado": 404, "cuerpo": None}
    with pytest.raises(SystemExit):
        foto_con(respuestas)
    assert "ejemplo/taller-copias" in capsys.readouterr().err


def test_sin_resumen_de_sub_issues_para(capsys):
    respuestas = lee(RESPUESTAS)
    del respuestas["/repos/ejemplo/agenda/issues/3"]["cuerpo"]["sub_issues_summary"]
    with pytest.raises(SystemExit):
        foto_con(respuestas)
    assert "ejemplo/agenda#3" in capsys.readouterr().err


# --- pide_github ----------------------------------------------------------------------------------

class RespuestaFalsa:
    status = 200

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def read(self):
        return b"{}"


def test_pide_github_con_y_sin_token(monkeypatch):
    peticiones = []

    def urlopen(peticion, timeout=None):
        peticiones.append(peticion)
        return RespuestaFalsa()

    monkeypatch.setattr(contenido.urllib.request, "urlopen", urlopen)
    monkeypatch.setenv("GITHUB_TOKEN", "tok")
    assert contenido.pide_github("/repos/x/y") == (200, {})
    monkeypatch.delenv("GITHUB_TOKEN")
    assert contenido.pide_github("/repos/x/y") == (200, {})
    con, sin = peticiones
    assert con.get_header("Authorization") == "Bearer tok"
    assert sin.get_header("Authorization") is None
    for p in peticiones:
        assert p.full_url == "https://api.github.com/repos/x/y"


def test_pide_github_404_vuelve_none(monkeypatch):
    def urlopen(peticion, timeout=None):
        raise urllib.error.HTTPError(peticion.full_url, 404, "Not Found", None, None)

    monkeypatch.setattr(contenido.urllib.request, "urlopen", urlopen)
    assert contenido.pide_github("/repos/x/y/releases/latest") == (404, None)


@pytest.mark.parametrize("codigo", [403, 429])
def test_pide_github_403_y_429_paran_sin_reintentar(monkeypatch, capsys, codigo):
    llamadas = []

    def urlopen(peticion, timeout=None):
        llamadas.append(peticion)
        raise urllib.error.HTTPError(peticion.full_url, codigo, "Error", None, None)

    monkeypatch.setattr(contenido.urllib.request, "urlopen", urlopen)
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)
    with pytest.raises(SystemExit):
        contenido.pide_github("/repos/x/y")
    assert len(llamadas) == 1
    assert str(codigo) in capsys.readouterr().err


# --- la orden -------------------------------------------------------------------------------------

def test_la_orden_sin_ficha_no_escribe_y_sale_con_0(tmp_path):
    salida = tmp_path / "foto.json"
    salida.write_text("vieja\n", encoding="utf-8")
    r = orden_foto("--ficha", tmp_path / "no-esta.json", "--salida", salida)
    assert r.returncode == 0, r.stderr
    assert not salida.exists()
    assert "no hay ficha" in r.stdout


def test_la_orden_con_una_ficha_vacia_escribe_la_foto_vacia(tmp_path):
    ficha = tmp_path / "proyectos.json"
    ficha.write_text(json.dumps({"esquema": "transparencia/v1/proyectos", "proyectos": []}), encoding="utf-8")
    salida = tmp_path / "foto" / "foto.json"
    r = orden_foto("--ficha", ficha, "--salida", salida)
    assert r.returncode == 0, r.stderr
    esperada = proyectos.escribe({"esquema": proyectos.ESQUEMA_FOTO, "epicas": {}, "versiones": {}})
    assert salida.read_text(encoding="utf-8") == esperada
    assert "sin token" in r.stdout


def test_la_orden_con_una_ficha_rota_para(tmp_path):
    ficha = tmp_path / "proyectos.json"
    ficha.write_text(json.dumps({"esquema": "transparencia/v1/proyectos", "proyectos": [], "otra": 1}),
                     encoding="utf-8")
    salida = tmp_path / "foto.json"
    r = orden_foto("--ficha", ficha, "--salida", salida)
    assert r.returncode == 1
    assert "no cumple el contrato" in r.stderr
    assert not salida.exists()
