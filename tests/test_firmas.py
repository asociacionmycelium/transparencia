"""Tests de web/firmas.py: el squash de un pull request de documentos en la puerta y en la tabla.

GitHub es un repositorio de tmp_path: git cambia la dirección pública de documentos por la suya
(url.….insteadOf, por entorno), así que los tests no salen a la red. El commit de squash va sin
firmar, que para la puerta es lo mismo que la firma de GitHub: ninguna de las dos está en firmantes.
"""
import subprocess

import pytest

import firmas
import genera as genera_py
from test_contenido import (FICHEROS, N_CAMBIOS, anade, clave, codigo, commit, docs, genera, git,  # noqa: F401
                            sin_salidas_de_github, vacia)

FUENTE = "privacidad.md"


def redirige(monkeypatch, destino):
    monkeypatch.setenv("GIT_CONFIG_COUNT", "1")
    monkeypatch.setenv("GIT_CONFIG_KEY_0", f"url.{destino}.insteadOf")
    monkeypatch.setenv("GIT_CONFIG_VALUE_0", firmas.DOCUMENTOS_GITHUB)


@pytest.fixture
def github(tmp_path, docs, monkeypatch):  # noqa: F811
    d = tmp_path / "github.git"
    git(tmp_path, "init", "-q", "--bare", str(d))
    redirige(monkeypatch, d)
    return d


@pytest.fixture
def otra_clave(tmp_path):
    privada = tmp_path / "otra"
    subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C", "otra", "-f", str(privada)],
                   check=True, capture_output=True)
    return privada


def pull_request(docs, github, n, cambios, desde="HEAD"):  # noqa: F811
    """Un pull request con un commit por cambio (fuente, texto, clave o None): solo queda en github, como en un clon de main."""
    principal = git(docs, "rev-parse", "--abbrev-ref", "HEAD")
    git(docs, "checkout", "-q", "-b", f"pr-{n}", desde)
    for ruta, texto, con in cambios:
        anade(docs, ruta, texto)
        commit(docs, con, f"Cambio de rama: {texto}", firmado=con is not None)
    git(docs, "push", "-q", str(github), f"HEAD:refs/pull/{n}/head")
    git(docs, "checkout", "-q", principal)


def squash(docs, n, asunto=None, de_mas=None):  # noqa: F811
    """El squash del pull request n en la principal, con otro texto de más si se pide; devuelve su hash."""
    git(docs, "merge", "-q", "--squash", f"pr-{n}")
    if de_mas:
        anade(docs, FUENTE, de_mas)
    h = commit(docs, None, asunto or f"Un cambio por pull request (#{n})", firmado=False)
    git(docs, "branch", "-q", "-D", f"pr-{n}")
    return h


def no_pasa(r, h, salida):
    assert r.returncode == 1
    assert "puerta de firmas" in r.stderr and h[:7] in r.stderr.split("::error::")[-1]
    assert vacia(salida)


def test_squash_con_su_pull_request_firmado_pasa(codigo, docs, clave, github, tmp_path):  # noqa: F811
    pull_request(docs, github, 7, [(FUENTE, "Primer párrafo.", clave), ("manifiesto.md", "Segundo párrafo.", clave)])
    squash(docs, 7)
    refs = git(docs, "for-each-ref")
    salida = tmp_path / "salida"
    r = genera(codigo, salida)
    assert r.returncode == 0, r.stderr
    assert "Primer párrafo." in (salida / "privacidad.html").read_text(encoding="utf-8")
    html = (salida / "index.html").read_text(encoding="utf-8")
    assert 'class="firmada"' in html and 'class="sin-firma"' not in html
    assert git(docs, "for-each-ref") == refs   # no deja referencias en documentos


def test_squash_de_una_rama_que_no_estaba_al_dia_pasa(codigo, docs, clave, github, tmp_path):  # noqa: F811
    pull_request(docs, github, 7, [(FUENTE, "Desde una base vieja.", clave)])
    anade(docs, "manifiesto.md", "Entró antes.")
    commit(docs, clave, "Cambio firmado en la principal")
    squash(docs, 7)
    r = genera(codigo, tmp_path / "salida")
    assert r.returncode == 0, r.stderr


def test_squash_con_un_commit_de_la_rama_sin_firmar_para(codigo, docs, clave, github, tmp_path):  # noqa: F811
    pull_request(docs, github, 7, [(FUENTE, "Firmado.", clave), (FUENTE, "Sin firmar.", None)])
    h = squash(docs, 7)
    no_pasa(genera(codigo, tmp_path / "salida"), h, tmp_path / "salida")


def test_squash_con_la_rama_firmada_por_otra_clave_para(codigo, docs, github, otra_clave, tmp_path):  # noqa: F811
    pull_request(docs, github, 7, [(FUENTE, "De otra clave.", otra_clave)])
    h = squash(docs, 7)
    no_pasa(genera(codigo, tmp_path / "salida"), h, tmp_path / "salida")


def test_squash_con_algo_que_no_esta_en_el_pull_request_para(codigo, docs, clave, github, tmp_path):  # noqa: F811
    pull_request(docs, github, 7, [(FUENTE, "Lo firmado.", clave)])
    h = squash(docs, 7, de_mas="Lo que nadie firmó.")
    no_pasa(genera(codigo, tmp_path / "salida"), h, tmp_path / "salida")


def test_squash_que_dice_el_numero_de_otro_pull_request_para(codigo, docs, clave, github, tmp_path):  # noqa: F811
    pull_request(docs, github, 7, [(FUENTE, "El firmado.", clave)])
    pull_request(docs, github, 8, [(FUENTE, "El que no.", None)])
    h = squash(docs, 8, asunto="Me hago pasar por otro (#7)")
    no_pasa(genera(codigo, tmp_path / "salida"), h, tmp_path / "salida")


def test_squash_de_un_pull_request_en_conflicto_para(codigo, docs, clave, github, tmp_path):  # noqa: F811
    pull_request(docs, github, 7, [(FUENTE, "Una versión.", clave)])
    anade(docs, FUENTE, "Otra versión.")
    commit(docs, clave, "Cambio firmado que choca")
    anade(docs, FUENTE, "Una versión.")
    h = commit(docs, None, "Resuelto a mano (#7)", firmado=False)
    no_pasa(genera(codigo, tmp_path / "salida"), h, tmp_path / "salida")


@pytest.mark.parametrize("asunto", ["Un cambio sin número", "Un cambio (#7) con el número en medio", "Un pull request que no existe (#99)"])
def test_squash_sin_pull_request_que_mirar_para(asunto, codigo, docs, clave, github, tmp_path):  # noqa: F811
    pull_request(docs, github, 7, [(FUENTE, "Firmado.", clave)])
    h = squash(docs, 7, asunto=asunto)
    no_pasa(genera(codigo, tmp_path / "salida"), h, tmp_path / "salida")


def test_squash_antiguo_fuera_de_la_tabla_tambien_se_mira(codigo, docs, clave, github, tmp_path):  # noqa: F811
    pull_request(docs, github, 7, [(FUENTE, "Firmado.", clave), (FUENTE, "Sin firmar.", None)])
    h = squash(docs, 7)
    for n in range(N_CAMBIOS + 1):
        commit(docs, clave, f"Cambio firmado {n}", vacio=True)
    no_pasa(genera(codigo, tmp_path / "salida"), h, tmp_path / "salida")


def test_sin_red_no_se_publica_y_lo_dice(codigo, docs, clave, github, tmp_path, monkeypatch):  # noqa: F811
    """Sin poder mirar el pull request no se dice que la firma sea mala, ni se publica nada."""
    pull_request(docs, github, 7, [(FUENTE, "Firmado.", clave)])
    squash(docs, 7)
    redirige(monkeypatch, tmp_path / "no-existe.git")
    salida = tmp_path / "salida"
    r = genera(codigo, salida)
    assert r.returncode != 0
    assert "no puedo comprobar las firmas" in r.stderr and "no están firmados" not in r.stderr
    assert not any((salida / n).exists() for n in FICHEROS)


def test_sin_ningun_squash_no_sale_a_la_red(docs, codigo, tmp_path, monkeypatch):  # noqa: F811
    redirige(monkeypatch, tmp_path / "no-existe.git")
    r = genera(codigo, tmp_path / "salida")
    assert r.returncode == 0, r.stderr


def test_la_tabla_no_da_por_bueno_un_squash_con_la_rama_sin_firmar(docs, codigo, github, monkeypatch, capsys):  # noqa: F811
    pull_request(docs, github, 7, [(FUENTE, "Sin firmar.", None)])
    h = squash(docs, 7)
    monkeypatch.setattr(genera_py, "DOCUMENTOS", docs)
    monkeypatch.setattr(genera_py, "FIRMANTES", codigo / "web" / "firmantes")
    filas = genera_py.cambios().splitlines()
    assert h[:7] in filas[0] and "No comprobada" in filas[0]
    assert "Verificada" in filas[1]
    assert h[:7] in capsys.readouterr().err
