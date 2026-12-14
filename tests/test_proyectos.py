"""El contrato de la sección «Proyectos» (D48, #79) con su comprobador de referencia (docs/proyectos/).

Comprueba que los ejemplos guardados cumplen el contrato y están escritos en su formato, que
cada forma rota se detecta, y las reglas del paso del sistema contable a la ficha.
"""
import copy
import inspect
import json
import subprocess
import sys
from pathlib import Path

import pytest

import proyectos_ejemplo as p
import proyectos as web

DIR = Path(p.__file__).resolve().parent
SCRIPT = DIR / "proyectos_ejemplo.py"
FICHA = DIR / "ejemplo-ficha.json"
FOTO = DIR / "ejemplo-foto.json"


@pytest.fixture
def ficha():
    return json.loads(FICHA.read_text(encoding="utf-8"))


@pytest.fixture
def foto():
    return json.loads(FOTO.read_text(encoding="utf-8"))


# ---------- Los ejemplos ----------

def test_los_ejemplos_cumplen_y_dan_un_aviso(ficha, foto):
    p.comprueba_ficha(ficha)
    p.comprueba_foto(foto, ficha)
    avisos = p.cruza(ficha, foto)
    assert len(avisos) == 1 and "ejemplo/agenda#3 sigue abierta" in avisos[0]


@pytest.mark.parametrize("ruta", [FICHA, FOTO])
def test_los_ejemplos_estan_en_su_formato(ruta):
    texto = ruta.read_text(encoding="utf-8")
    assert p.escribe(json.loads(texto)) == texto


def test_la_orden_dice_ok_o_error(tmp_path, ficha):
    ok = subprocess.run([sys.executable, "-B", str(SCRIPT), str(FICHA), "--foto", str(FOTO)],
                        capture_output=True, text=True)
    assert ok.returncode == 0 and ok.stdout.strip().endswith("OK")
    ficha["proyectos"][0]["autor"] = "x"
    rota = tmp_path / "rota.json"
    rota.write_text(p.escribe(ficha), encoding="utf-8")
    mal = subprocess.run([sys.executable, "-B", str(SCRIPT), str(rota)], capture_output=True, text=True)
    assert mal.returncode == 1 and "sobran las claves ['autor']" in mal.stderr


# ---------- La ficha rota ----------

def _rompe(ficha, cambio):
    f = copy.deepcopy(ficha)
    cambio(f)
    return f


@pytest.mark.parametrize("cambio, mensaje", [
    (lambda f: f.update(exportado="2026-12-14"), "sobran las claves"),
    (lambda f: f.update(esquema="transparencia/v2/proyectos"), "el esquema es"),
    (lambda f: f["proyectos"][0].pop("descripcion"), "faltan las claves"),
    (lambda f: f["proyectos"][0].update(asignados=[]), "sobran las claves"),
    (lambda f: f["proyectos"][0]["hitos"][0].update(autor="x"), "sobran las claves"),
    (lambda f: f["proyectos"][0].update(id="Agenda Compartida"), "no es minúsculas"),
    (lambda f: f["proyectos"][0].update(estado="In Progress"), "lista cerrada"),
    (lambda f: f["proyectos"][0].update(descripcion="<p>Hola</p>"), "lleva HTML"),
    (lambda f: f["proyectos"][0].update(descripcion="Repositorio: https://github.com/ejemplo/agenda"), "línea «Repositorio:»"),
    (lambda f: f["proyectos"][0].update(repositorios=["git@github.com:ejemplo/agenda"]), "no es una dirección https://"),
    (lambda f: f["proyectos"][0]["hitos"][0].update(referencia="agenda#3"), "propietario/repositorio#N"),
    (lambda f: f["proyectos"][0]["hitos"][0].update(marcado=None), "marcado"),
    (lambda f: f["proyectos"][0]["hitos"][1].update(marcado="2026-12-01"), "no está alcanzado y lleva fecha"),
    (lambda f: f["proyectos"][0]["hitos"][1].update(prevista="28/02/2027"), "AAAA-MM-DD"),
    (lambda f: f["proyectos"][0]["hitos"][1].update(alcanzado="no"), "true o false"),
    (lambda f: f["proyectos"].reverse(), "ordenados por id"),
    (lambda f: f["proyectos"].append(copy.deepcopy(f["proyectos"][-1])), "ids repetidos"),
])
def test_la_ficha_rota_para(ficha, cambio, mensaje):
    with pytest.raises(p.Contrato, match=mensaje):
        p.comprueba_ficha(_rompe(ficha, cambio))


# ---------- La foto rota ----------

@pytest.mark.parametrize("cambio, mensaje", [
    (lambda f: f.update(tomada="2026-12-14T10:00:00Z"), "sobran las claves"),
    (lambda f: f["epicas"].pop("ejemplo/agenda#12"), "le faltan épicas"),
    (lambda f: f["epicas"].update({"ejemplo/agenda#99": {"estado": "abierta", "cerrada": None, "hechas": 0, "total": 0}}),
     "no vienen de la ficha"),
    (lambda f: f["versiones"].pop("ejemplo/taller-copias"), "le faltan versiones"),
    (lambda f: f["epicas"]["ejemplo/agenda#3"].update(autor="x"), "sobran las claves"),
    (lambda f: f["epicas"]["ejemplo/agenda#3"].update(estado="open"), "no es abierta ni cerrada"),
    (lambda f: f["epicas"]["ejemplo/agenda#3"].update(cerrada="2026-12-01"), "abierta y lleva fecha"),
    (lambda f: f["epicas"]["ejemplo/coordinacion#4"].update(cerrada=None), "cerrada"),
    (lambda f: f["epicas"]["ejemplo/agenda#3"].update(hechas=7), "más hechas que en total"),
    (lambda f: f["epicas"]["ejemplo/agenda#3"].update(total=True), "entero no negativo"),
    (lambda f: f["versiones"]["ejemplo/agenda"].update(fecha="2026-12-10T08:00:00Z"), "AAAA-MM-DD"),
])
def test_la_foto_rota_para(ficha, foto, cambio, mensaje):
    with pytest.raises(p.Contrato, match=mensaje):
        p.comprueba_foto(_rompe(foto, cambio), ficha)


def test_un_hito_no_alcanzado_con_su_epica_cerrada_avisa(ficha, foto):
    foto["epicas"]["ejemplo/agenda#12"].update(estado="cerrada", cerrada="2026-12-12")
    avisos = p.cruza(ficha, foto)
    assert any("«Avisos por correo» no está alcanzado" in a for a in avisos)


# ---------- La fecha de un hito alcanzado ----------

def test_la_fecha_de_un_hito_alcanzado_sale_de_github(ficha, foto):
    semillas = ficha["proyectos"][1]["hitos"][0]
    assert p.fecha_alcanzado(semillas, foto) == ("2026-11-28", "github")


def test_sin_cierre_en_github_la_fecha_es_la_del_marcado(ficha, foto):
    agenda = ficha["proyectos"][0]["hitos"][0]
    assert p.fecha_alcanzado(agenda, foto) == ("2026-11-20", "marcado")
    assert p.fecha_alcanzado(agenda, None) == ("2026-11-20", "marcado")
    assert p.fecha_alcanzado(ficha["proyectos"][0]["hitos"][1], foto) == (None, None)


# ---------- Del sistema contable a la ficha ----------

@pytest.mark.parametrize("nombre, ident", [
    ("transparencia", "transparencia"),
    ("Biblioteca de semillas", "biblioteca-de-semillas"),
    ("Taller: copias & restauración", "taller-copias-restauracion"),
])
def test_id_de(nombre, ident):
    assert p.id_de(nombre) == ident


def test_id_de_un_nombre_sin_letras_para():
    with pytest.raises(p.Contrato):
        p.id_de("¡¿?!")


def test_estado_de():
    assert p.estado_de("En pausa") == "en-pausa"
    with pytest.raises(p.Contrato, match="no está en la tabla"):
        p.estado_de("In Progress")


def test_separa_repositorios():
    texto = ("Plataforma de votaciones.\n\nRepositorio: https://github.com/ejemplo/votaciones\n"
             "\n\nRepositorio: https://codeberg.org/ejemplo/espejo\nMás texto.")
    desc, repos = p.separa_repositorios(texto)
    assert repos == ["https://github.com/ejemplo/votaciones", "https://codeberg.org/ejemplo/espejo"]
    assert desc == "Plataforma de votaciones.\n\nMás texto."


def test_separa_repositorios_sin_https_para():
    with pytest.raises(p.Contrato, match="https://"):
        p.separa_repositorios("Repositorio: github.com/ejemplo/x")


def test_separa_referencia():
    repos = ["https://codeberg.org/otro/x", "https://github.com/ejemplo/votaciones"]
    assert p.separa_referencia("Primer acuerdo (votaciones#1)", repos) == ("Primer acuerdo", "ejemplo/votaciones#1")
    assert p.separa_referencia("Coordinación (otra/coordinacion#4)", []) == ("Coordinación", "otra/coordinacion#4")


@pytest.mark.parametrize("nombre, repos, mensaje", [
    ("Sin referencia", ["https://github.com/ejemplo/x"], "no acaba con su referencia"),
    ("Versión (transparencia v0.7.0)", ["https://github.com/ejemplo/x"], "no acaba con su referencia"),
    ("Corta (x#1)", ["https://codeberg.org/ejemplo/x"], "no tiene repositorio de GitHub"),
])
def test_separa_referencia_para(nombre, repos, mensaje):
    with pytest.raises(p.Contrato, match=mensaje):
        p.separa_referencia(nombre, repos)


# ---------- El contrato que usa la página (web/proyectos.py) ----------

FUNCIONES_WEB = ["Contrato", "repo_github", "escribe", "_claves", "_texto", "_fecha", "_entero",
                 "comprueba_ficha", "referencias", "repos_github", "comprueba_foto", "cruza",
                 "fecha_alcanzado"]
CONSTANTES_WEB = ["ESQUEMA_FICHA", "ESQUEMA_FOTO", "ESTADOS", "CLAVES_FICHA", "CLAVES_PROYECTO",
                  "CLAVES_HITO", "CLAVES_FOTO", "CLAVES_EPICA", "CLAVES_VERSION", "RE_ID", "RE_FECHA",
                  "RE_REPO_URL", "RE_GITHUB", "RE_REFERENCIA", "RE_LINEA_REPO"]


def test_el_contrato_de_web_es_el_de_referencia():
    for n in FUNCIONES_WEB:
        assert inspect.getsource(getattr(web, n)) == inspect.getsource(getattr(p, n)), f"{n} se ha separado"
    for c in CONSTANTES_WEB:
        assert getattr(web, c) == getattr(p, c), f"{c} se ha separado"


def test_el_contrato_de_web_para_con_su_propia_excepcion(ficha, foto):
    web.comprueba_ficha(ficha)
    web.comprueba_foto(foto, ficha)
    foto["tomada"] = "2026-12-15"
    with pytest.raises(web.Contrato, match="sobran las claves"):
        web.comprueba_foto(foto, ficha)
