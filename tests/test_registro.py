"""El registro de cuentas de la v1 (docs/08) con su script de referencia (docs/registro/).

Comprueba que el ejemplo guardado verifica, que uno recién generado también, y que cada
manipulación se detecta con su mensaje. Usa claves Ed25519 temporales de `ssh-keygen`.
"""
import copy
import json
import subprocess
import sys
from pathlib import Path

import pytest

import registro_ejemplo as r

DIR = Path(r.__file__).resolve().parent
SCRIPT = DIR / "registro_ejemplo.py"


@pytest.fixture(scope="module")
def generado(tmp_path_factory):
    d = tmp_path_factory.mktemp("registro")
    r.genera(d)
    return json.loads((d / "ejemplo.json").read_text(encoding="utf-8")), d / "ejemplo.firmantes"


@pytest.fixture
def registro(generado):
    return copy.deepcopy(generado[0])


@pytest.fixture
def firmantes(generado):
    return generado[1]


def errores(registro, firmantes):
    return r.comprueba(registro, firmantes)[0]


def recompromete(entrada):
    """Rehace el compromiso de la cabecera tras tocar el contenido, como haría quien falsifica."""
    entrada["cabecera"]["contenido"] = r.compromiso(entrada["nonce"], entrada["contenido"])


def test_el_ejemplo_guardado_verifica_con_el_script():
    p = subprocess.run([sys.executable, "-B", str(SCRIPT), "--comprobar", str(DIR / "ejemplo.json"),
                        "--firmantes", str(DIR / "ejemplo.firmantes")], capture_output=True, text=True)
    assert p.returncode == 0, p.stderr
    assert "OK: 7 entradas en 2 lotes firmados" in p.stdout
    assert "n=4: contenido borrado" in p.stdout


def test_un_ejemplo_nuevo_verifica(registro, firmantes):
    errs, avisos = r.comprueba(registro, firmantes)
    assert errs == []
    assert any("n=4: contenido borrado" in a for a in avisos)
    assert not any("borrado sin sustitución" in a for a in avisos)


def test_cambiar_un_importe_se_detecta(registro, firmantes):
    registro["entradas"][1]["contenido"]["lineas"][0]["debe"] = 300
    assert any("n=2: el contenido no es el que compromete la cabecera" in e for e in errores(registro, firmantes))


def test_cambiar_un_importe_y_su_compromiso_rompe_la_cadena(registro, firmantes):
    e = registro["entradas"][1]
    e["contenido"]["lineas"][0]["debe"] = e["contenido"]["lineas"][1]["haber"] = 300
    recompromete(e)
    assert any("n=3: no encadena" in x for x in errores(registro, firmantes))


def test_rehacer_toda_la_cadena_no_pasa_la_firma_del_lote(registro, firmantes):
    e = registro["entradas"][1]
    e["contenido"]["lineas"][0]["debe"] = e["contenido"]["lineas"][1]["haber"] = 300
    recompromete(e)
    anterior = None
    for x in registro["entradas"]:
        x["cabecera"]["anterior"] = anterior
        anterior = r.hash_entrada(x["cabecera"])
    assert any("lote 1: la cabeza firmada no es la del registro" in x for x in errores(registro, firmantes))


def test_quitar_una_entrada_deja_un_hueco(registro, firmantes):
    del registro["entradas"][2]
    assert any("dice n=4: falta una entrada o están desordenadas" in e for e in errores(registro, firmantes))


def test_reordenar_se_detecta(registro, firmantes):
    registro["entradas"][1], registro["entradas"][2] = registro["entradas"][2], registro["entradas"][1]
    assert any("falta una entrada o están desordenadas" in e for e in errores(registro, firmantes))


def test_cambiar_la_cabeza_firmada_se_detecta(registro, firmantes):
    registro["lotes"][0]["cabeza"] = registro["lotes"][1]["cabeza"]
    assert any("lote 1: la cabeza firmada no es la del registro" in e for e in errores(registro, firmantes))


def test_una_firma_de_otra_clave_no_vale(registro, firmantes, tmp_path):
    privada = tmp_path / "otra"
    subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", str(privada)], check=True, capture_output=True)
    lote = registro["lotes"][1]
    lote["firma"] = r.firma_ssh(privada, r.jcs(r.objeto_lote(lote)))
    assert any("lote 2: la firma no es de un firmante autorizado" in e for e in errores(registro, firmantes))


def test_la_firma_de_un_lote_no_vale_para_otro(registro, firmantes):
    registro["lotes"][1]["firma"] = registro["lotes"][0]["firma"]
    assert any("lote 2: la firma no es de un firmante autorizado" in e for e in errores(registro, firmantes))


def test_entradas_fuera_de_un_lote_firmado(registro, firmantes):
    registro["lotes"].pop()
    assert any("desde n=6 no están en ningún lote firmado" in e for e in errores(registro, firmantes))


def test_una_correccion_a_un_asiento_que_no_existe(registro, firmantes):
    e = registro["entradas"][5]
    e["contenido"]["corrige"] = 9
    recompromete(e)
    assert any("n=6: corrige apunta a 9" in x for x in errores(registro, firmantes))


def test_un_asiento_que_no_cuadra(registro, firmantes):
    e = registro["entradas"][1]
    e["contenido"]["lineas"][0]["debe"] = 2999
    recompromete(e)
    assert any("n=2: no cuadra: debe 2999 y haber 3000" in x for x in errores(registro, firmantes))


def test_un_importe_con_decimales_no_es_canonico(registro, firmantes):
    registro["entradas"][1]["contenido"]["lineas"][0]["debe"] = 30.0
    assert any("número decimal" in x for x in errores(registro, firmantes))


def test_persona_fisica_con_nombre_sin_consentimiento(registro, firmantes):
    e = registro["entradas"][1]
    e["contenido"]["contraparte"]["nombre"] = "Alguien"
    recompromete(e)
    assert any("n=2: una persona física solo sale con nombre si consta su consentimiento" in x
               for x in errores(registro, firmantes))


def test_contenido_sin_nonce_es_un_error(registro, firmantes):
    registro["entradas"][1]["nonce"] = None
    assert any("n=2: contenido y nonce van juntos" in x for x in errores(registro, firmantes))


def test_borrado_sin_sustitucion_es_un_aviso(registro, firmantes):
    e = registro["entradas"][4]
    e["contenido"] = e["nonce"] = None
    errs, avisos = r.comprueba(registro, firmantes)
    assert errs == []
    assert "n=5: borrado sin sustitución; las sumas no lo incluyen" in avisos


def test_sustituir_dos_veces_el_mismo_asiento(registro, firmantes):
    e = registro["entradas"][5]
    e["contenido"]["sustituye"] = 4
    recompromete(e)
    assert any("el asiento 4 ya lo sustituyó el 6" in x for x in errores(registro, firmantes))


def test_un_sello_que_no_cuadra(registro, firmantes):
    registro["sellos"][0]["c"] = "0" * 64
    assert any("sello hasta n=5: el compromiso sellado no cuadra" in e for e in errores(registro, firmantes))


def test_la_firma_se_verifica_con_ssh_keygen_sin_el_script(registro, firmantes, tmp_path):
    lote = registro["lotes"][0]
    (tmp_path / "lote.sig").write_text(lote["firma"], encoding="ascii")
    p = subprocess.run(["ssh-keygen", "-Y", "verify", "-f", str(firmantes), "-I", lote["firmante"],
                        "-n", r.ESPACIO_FIRMA, "-s", str(tmp_path / "lote.sig")],
                       input=r.jcs(r.objeto_lote(lote)), capture_output=True)
    assert p.returncode == 0, p.stderr
