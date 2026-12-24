"""El adaptador de proyectos del sistema contable (agente/adaptador_proyectos.py; #80, D48).

Con un sistema contable falso, que responde con los datos grabados en tests/odoo/ y guarda
cada llamada, comprueba que solo salen los proyectos activos con la etiqueta «publico», que
solo se piden y solo pasan a la ficha los campos del contrato, que la descripción sale en
texto plano con su repositorio aparte, que un hito sin referencia o un proyecto sin etapa
paran, y que la salida es la misma en cada pasada. El transporte se prueba sin red,
cambiando urllib.request.urlopen.
"""
import copy
import io
import json
import os
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path

import pytest

import adaptador_proyectos as a
import proyectos_ejemplo as contrato

AQUI = Path(__file__).resolve().parent
DATOS = AQUI / "odoo" / "sistema-contable.json"
ESPERADA = AQUI / "odoo" / "ficha-esperada.json"
SCRIPT = AQUI.parent / "agente" / "adaptador_proyectos.py"

CLAVES_DE_MAS = ("user_id", "task_ids", "message_follower_ids", "timesheet_ids", "partner_id", "create_uid")


class OdooFalso:
    """Un sistema contable falso: devuelve los registros enteros, con todas sus claves."""

    def __init__(self, datos):
        self.datos = datos
        self.llamadas = []

    def __call__(self, modelo, metodo, cuerpo):
        self.llamadas.append((modelo, metodo, copy.deepcopy(cuerpo)))
        if (modelo, metodo) == ("project.project", "search_read"):
            return [copy.deepcopy(r) for r in self.datos["project.project"]
                    if all(self._cumple(r, t) for t in cuerpo["domain"])]
        if (modelo, metodo) == ("project.milestone", "read"):
            por_id = {h["id"]: h for h in self.datos["project.milestone"]}
            return [copy.deepcopy(por_id[i]) for i in cuerpo["ids"] if i in por_id]
        raise AssertionError(f"llamada no esperada: {modelo}/{metodo}")

    @staticmethod
    def _cumple(registro, termino):
        if list(termino[:2]) == ["active", "="] and len(termino) == 3:
            return registro["active"] == termino[2]
        if list(termino[:2]) == ["tag_ids.name", "="] and len(termino) == 3:
            return termino[2] in registro["etiquetas"]
        raise AssertionError(f"término del dominio no esperado: {termino!r}")


@pytest.fixture
def datos():
    return json.loads(DATOS.read_text(encoding="utf-8"))


def hojas(valor):
    """Los valores sueltos (textos y números) que hay dentro de un valor de Odoo."""
    if isinstance(valor, list):
        for v in valor:
            yield from hojas(v)
    elif isinstance(valor, (str, int)) and not isinstance(valor, bool):
        yield valor


def proyecto(ficha, ident):
    return next(p for p in ficha["proyectos"] if p["id"] == ident)


# ---------- Qué sale ----------

def test_sin_la_etiqueta_publico_no_sale(datos):
    odoo = OdooFalso(datos)
    ficha = a.exporta(odoo)
    ids = [p["id"] for p in ficha["proyectos"]]
    assert ids == ["agenda-compartida", "biblioteca-de-semillas"]
    assert "contabilidad-interna" not in ids
    assert "huerto-archivado" not in ids
    busquedas = [c for c in odoo.llamadas if c[:2] == ("project.project", "search_read")]
    assert len(busquedas) == 1
    dominio = busquedas[0][2]["domain"]
    assert ["tag_ids.name", "=", "publico"] in dominio
    assert ["active", "=", True] in dominio


def test_un_campo_de_mas_no_pasa_a_la_ficha(datos):
    odoo = OdooFalso(datos)
    ficha = a.exporta(odoo)
    assert set(ficha) <= contrato.CLAVES_FICHA
    for p in ficha["proyectos"]:
        assert set(p) <= contrato.CLAVES_PROYECTO
        for h in p["hitos"]:
            assert set(h) <= contrato.CLAVES_HITO
    texto = contrato.escribe(ficha)
    registros = datos["project.project"] + datos["project.milestone"]
    de_mas = {v for r in registros for k in CLAVES_DE_MAS if k in r for v in hojas(r[k])}
    assert de_mas
    for v in de_mas:
        assert str(v) not in texto, v
    for modelo, metodo, cuerpo in odoo.llamadas:
        assert modelo in ("project.project", "project.milestone")
        esperados = list(a.CAMPOS_PROYECTO) if modelo == "project.project" else list(a.CAMPOS_HITO)
        assert cuerpo["fields"] == esperados
    assert {c[0] for c in odoo.llamadas} == {"project.project", "project.milestone"}


def test_la_descripcion_html_sale_en_texto_plano_con_su_repositorio_aparte(datos, tmp_path):
    ficha = a.exporta(OdooFalso(datos))
    agenda = proyecto(ficha, "agenda-compartida")
    assert agenda["descripcion"] == "Un calendario & algo\nmás texto\n\nuno\ndos"
    assert agenda["repositorios"] == ["https://github.com/ejemplo/agenda"]
    assert agenda["hitos"][0]["referencia"] == "ejemplo/agenda#3"
    salida = tmp_path / "f.json"
    assert a.main(["--salida", str(salida)], llama=OdooFalso(datos)) == 0
    assert salida.read_bytes() == ESPERADA.read_bytes()


# ---------- Qué para ----------

def test_un_hito_sin_referencia_para_el_adaptador(datos, tmp_path, capsys):
    datos = copy.deepcopy(datos)
    hito = next(h for h in datos["project.milestone"] if h["name"] == "Primera versión (agenda#3)")
    hito["name"] = "Primera versión"
    with pytest.raises(contrato.Contrato) as e:
        a.exporta(OdooFalso(datos))
    assert "Agenda compartida" in str(e.value)
    assert "Primera versión" in str(e.value)
    assert a.main(["--salida", str(tmp_path / "f.json")], llama=OdooFalso(datos)) == 1
    assert "ERROR:" in capsys.readouterr().err
    assert list(tmp_path.iterdir()) == []


def test_si_para_no_crea_la_carpeta_de_salida(datos, tmp_path, capsys):
    datos = copy.deepcopy(datos)
    hito = next(h for h in datos["project.milestone"] if h["name"] == "Primera versión (agenda#3)")
    hito["name"] = "Primera versión"
    assert a.main(["--salida", str(tmp_path / "datos" / "f.json")], llama=OdooFalso(datos)) == 1
    assert "ERROR:" in capsys.readouterr().err
    assert list(tmp_path.iterdir()) == []


def test_un_proyecto_publico_sin_etapa_para(datos):
    datos = copy.deepcopy(datos)
    next(p for p in datos["project.project"] if p["name"] == "Biblioteca de semillas")["stage_id"] = False
    with pytest.raises(contrato.Contrato) as e:
        a.exporta(OdooFalso(datos))
    assert "no tiene etapa" in str(e.value)
    assert "Biblioteca de semillas" in str(e.value)


def test_una_etapa_fuera_de_la_tabla_para(datos):
    datos = copy.deepcopy(datos)
    next(p for p in datos["project.project"] if p["name"] == "Agenda compartida")["stage_id"] = [9, "In Progress"]
    with pytest.raises(contrato.Contrato):
        a.exporta(OdooFalso(datos))


# ---------- Salida determinista ----------

def test_dos_pasadas_dan_el_mismo_fichero(datos, tmp_path):
    uno, dos, tres = tmp_path / "uno.json", tmp_path / "dos.json", tmp_path / "tres.json"
    assert a.main(["--salida", str(uno)], llama=OdooFalso(datos)) == 0
    assert a.main(["--salida", str(dos)], llama=OdooFalso(datos)) == 0
    assert uno.read_bytes() == dos.read_bytes()
    al_reves = copy.deepcopy(datos)
    al_reves["project.project"].reverse()
    al_reves["project.milestone"].reverse()
    assert a.main(["--salida", str(tres)], llama=OdooFalso(al_reves)) == 0
    assert tres.read_bytes() == uno.read_bytes()


def test_crea_la_carpeta_de_salida_si_no_existe(datos, tmp_path):
    salida = tmp_path / "datos" / "sub" / "f.json"
    assert a.main(["--salida", str(salida)], llama=OdooFalso(datos)) == 0
    assert salida.read_bytes() == ESPERADA.read_bytes()
    assert sorted(p.name for p in salida.parent.iterdir()) == ["f.json"]


# ---------- Transporte (sin red) ----------

class _Respuesta:
    def __init__(self, cuerpo):
        self.cuerpo = cuerpo

    def read(self):
        return self.cuerpo

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def test_el_transporte_habla_json2(monkeypatch):
    peticiones = []

    def urlopen(peticion, *args, **kwargs):
        peticiones.append(peticion)
        return _Respuesta(b"[]")

    monkeypatch.setattr(urllib.request, "urlopen", urlopen)
    llama = a.conexion("https://odoo.ejemplo.test", "bd-ejemplo", "clave-de-prueba")
    resultado = llama("project.project", "search_read",
                      {"domain": a.DOMINIO, "fields": list(a.CAMPOS_PROYECTO), "context": a.CONTEXTO})
    assert resultado == []
    assert len(peticiones) == 1
    p = peticiones[0]
    assert p.get_method() == "POST"
    assert p.full_url == "https://odoo.ejemplo.test/json/2/project.project/search_read"
    assert p.get_header("Authorization") == "bearer clave-de-prueba"
    assert p.get_header("X-odoo-database") == "bd-ejemplo"
    assert p.get_header("Content-type").startswith("application/json")
    cuerpo = json.loads(p.data.decode("utf-8"))
    assert cuerpo["context"]["lang"] == "es_ES"


def test_un_401_da_un_mensaje_claro_sin_la_clave(monkeypatch):
    def urlopen(peticion, *args, **kwargs):
        cuerpo = json.dumps({"name": "werkzeug.exceptions.Unauthorized", "message": "Invalid apikey"})
        raise urllib.error.HTTPError(peticion.full_url, 401, "UNAUTHORIZED", {},
                                     io.BytesIO(cuerpo.encode("utf-8")))

    monkeypatch.setattr(urllib.request, "urlopen", urlopen)
    llama = a.conexion("https://odoo.ejemplo.test", "bd-ejemplo", "clave-de-prueba")
    with pytest.raises(a.ErrorOdoo) as e:
        llama("project.project", "search_read", {"domain": a.DOMINIO, "fields": list(a.CAMPOS_PROYECTO)})
    mensaje = str(e.value)
    assert "401" in mensaje
    assert "caducado" in mensaje
    assert "clave-de-prueba" not in mensaje


# ---------- Configuración ----------

COMPLETA = {"ODOO_URL": "https://odoo.ejemplo.test", "ODOO_BD": "bd-ejemplo", "ODOO_CLAVE": "clave-de-prueba"}


@pytest.mark.parametrize("entorno, para_con", [
    ({}, "ODOO_URL"),
    ({k: v for k, v in COMPLETA.items() if k != "ODOO_CLAVE"}, "ODOO_CLAVE"),
    ({**COMPLETA, "ODOO_URL": "http://odoo.ejemplo.test"}, "ODOO_URL"),
    ({**COMPLETA, "ODOO_URL": "http://localhost:8069"}, None),
    (COMPLETA, None),
])
def test_la_configuracion_se_para_si_falta_algo(entorno, para_con):
    if para_con is None:
        assert callable(a.configura(entorno))
    else:
        with pytest.raises(a.ErrorOdoo) as e:
            a.configura(entorno)
        assert para_con in str(e.value)
        assert "clave-de-prueba" not in str(e.value)


def test_la_orden_sin_entorno_sale_con_1():
    entorno = {k: v for k, v in os.environ.items() if k not in ("ODOO_URL", "ODOO_BD", "ODOO_CLAVE")}
    r = subprocess.run([sys.executable, "-B", str(SCRIPT)], env=entorno,
                       capture_output=True, text=True, timeout=60)
    assert r.returncode == 1
    assert "ODOO_URL" in r.stderr
