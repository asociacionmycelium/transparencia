"""La comprobación de prod de validar-qa (`qa.py --prod`, job `comprobar` de release-prod).

Sin red: la espera, el veredicto y el informe, con respuestas construidas a mano.
"""
import re
import subprocess
import sys

import pytest

import qa

PAGINA = b'<!DOCTYPE html>\n<html lang="es">\n<body>\n<p>v nueva</p>\n</body>\n</html>\n'
VIEJA = PAGINA.replace(b"nueva", b"vieja")
RETO = (403, {"cf-mitigated": "challenge"}, b"")


class Reloj:
    """Un reloj que avanza lo que se duerme."""

    def __init__(self):
        self.t = 0.0

    def __call__(self):
        return self.t

    def dormir(self, s):
        self.t += s


def espera(respuestas, segundos=600):
    reloj, cola = Reloj(), list(respuestas)
    pide = lambda: cola.pop(0) if len(cola) > 1 else cola[0]  # noqa: E731  (la última se repite)
    return qa.espera_prod(pide, PAGINA, True, segundos, pausa=30, reloj=reloj, dormir=reloj.dormir), reloj.t


# ── La espera ────────────────────────────────────────────────────────────────────────────────────
def test_prod_ya_sirve_la_version():
    (sirve, texto), t = espera([(200, {}, PAGINA)])
    assert sirve and t == 0 and "sirve" in texto


def test_espera_a_que_argocd_lleve_la_version():
    (sirve, _), t = espera([(200, {}, VIEJA), (502, {}, b""), (200, {}, PAGINA)])
    assert sirve and t == 60


def test_un_reto_de_cloudflare_corta_sin_esperar():
    (sirve, texto), t = espera([RETO])
    assert not sirve and t == 0 and "retó" in texto


def test_se_acaba_la_espera_con_la_pagina_vieja():
    (sirve, texto), t = espera([(200, {}, VIEJA)], segundos=600)
    assert not sirve and t == 600
    assert texto == "tras 10 min, prod sigue dando otra página en `/`: no sirve esta versión"


def test_se_acaba_la_espera_sin_respuesta():
    def cae():
        raise OSError("sin red")
    reloj = Reloj()
    sirve, texto = qa.espera_prod(cae, PAGINA, True, 60, pausa=30, reloj=reloj, dormir=reloj.dormir)
    assert not sirve and "un None" in texto


def test_sin_no_transform_admite_el_script_de_cloudflare():
    script = b'<script nonce="0123456789abcdef0123456789abcdef">window.__CF$cv$params={}</script>'
    con = PAGINA.replace(b"</body>", script + b"</body>")
    reloj = Reloj()
    assert qa.espera_prod(lambda: (200, {}, con), PAGINA, False, 60, reloj=reloj, dormir=reloj.dormir)[0]
    assert not qa.espera_prod(lambda: (200, {}, con), PAGINA, True, 60, reloj=reloj, dormir=reloj.dormir)[0]


# ── El veredicto ─────────────────────────────────────────────────────────────────────────────────
def todos(estado="✔"):
    return [(c, estado, "texto") for c in qa.CASOS_PROD]


def test_todos_bien_es_apto():
    assert qa.veredicto_prod(todos()) == "APTO"


def test_un_fallo_es_no_apto():
    res = todos()
    res[4] = ("C5", "✖", "distintos: ['/ (200)']")
    assert qa.veredicto_prod(res) == "NO APTO"


def test_sin_ejercer_o_sin_un_caso_no_concluye():
    assert qa.veredicto_prod(todos("—")) == "NO CONCLUYENTE"
    assert qa.veredicto_prod(todos()[:-1]) == "NO CONCLUYENTE"


def test_un_error_al_ejercer_no_dice_nada_de_prod():
    assert qa.veredicto_prod([("ERR", "✖", "no se pudo ejercer: GHCR")]) == "NO CONCLUYENTE"


# ── El informe ───────────────────────────────────────────────────────────────────────────────────
DATOS = {"publica": qa.PROD, "etiqueta": "v0.7.0-doc1234567-gh89abcde", "digest": "sha256:" + "0" * 64,
         "documentos": "1234567" + "0" * 33, "espera": "prod sirve en `/` la página de esta versión"}


def filas(texto):
    return re.findall(r"^\| (\w+) \| (\w+) \| (\d) \| (\d) \| (\d) \|$", texto, re.M)


def test_el_informe_lleva_el_veredicto_como_el_de_qa():
    texto = qa.informe_prod("v0.7.0", todos(), DATOS, "2026-12-17 12:00 UTC")
    # La misma línea, entera, que leen release-prod y el flujo en el informe de QA.
    assert re.search(r"^\*\*Veredicto: APTO\*\*$", texto, re.M)
    assert "| Frente | Casos | ✔ | ✖ | No ejercidos |" in texto


def test_el_informe_lleva_un_caso_por_fila():
    res = todos()
    res[4] = ("C5", "✖", "distintos")
    res[5] = ("C6", "—", "no ejercido")
    f = filas(qa.informe_prod("v0.7.0", res, DATOS, "hoy"))
    assert ("Contenido", "C4", "1", "0", "0") in f
    assert ("Contenido", "C5", "0", "1", "0") in f
    assert ("Contenido", "C6", "0", "0", "1") in f
    assert ("Borde", "B2", "1", "0", "0") in f
    assert len(f) == len(qa.CASOS_PROD)


def test_un_error_sale_en_su_fila():
    f = filas(qa.informe_prod("v0.7.0", [("ERR", "✖", "no se pudo")], DATOS, "hoy"))
    assert f == [("Error", "ERR", "0", "1", "0")]


# ── La orden ─────────────────────────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("args, error", [
    (["v0.7.0", "--prod"], "--prod necesita --contenido"),
    (["v0.7.0"], "falta --url"),
])
def test_la_orden_pide_lo_que_necesita(args, error):
    r = subprocess.run([sys.executable, "-B", qa.__file__, *args], capture_output=True, text=True)
    assert r.returncode != 0 and error in r.stderr


def test_la_etiqueta_de_contenido_tiene_que_ser_de_la_version():
    with pytest.raises(RuntimeError, match="no es de"):
        qa.canal_publicado("v0.7.0", "v0.6.0-doc1234567")
