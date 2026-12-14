"""Tests de web/contenido.py y de web/imagen/contenido.sh (D38, #54).

El documentos de prueba va en tmp_path, con commits firmados con una clave ssh temporal, y el
código de la versión es una copia de web/ con su web/firmantes cambiado por esa clave. Nada de
esto toca el web/publico/ ni el web/contenido/ reales, ni la configuración de git de quien los
corre (conftest.git_aislado).
"""
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
CONTENIDO_PY = RAIZ / "web" / "contenido.py"
CONTENIDO_SH = RAIZ / "web" / "imagen" / "contenido.sh"
IMAGEN_YML = RAIZ / ".github" / "workflows" / "imagen.yml"
FUENTES = Path(__file__).resolve().parent / "fuentes"
IMAGEN_WEB = "ghcr.io/asociacionmycelium/transparencia-web"
IMAGEN_CONTENIDO = "ghcr.io/asociacionmycelium/transparencia-contenido"
VERSION = "v9.9.9"
FICHEROS = ("index.html", "privacidad.html", "tarjeta.png")
N_CAMBIOS = 8   # los que enseña la tabla de cambios (genera.N_CAMBIOS)
DIGEST_A = "sha256:" + "a" * 64
DIGEST_B = "sha256:" + "b" * 64
DIGEST_C = "sha256:" + "c" * 64
FOTO_PRUEBA = Path(__file__).resolve().parent / "github" / "foto.json"
FICHA_EJEMPLO = RAIZ / "docs" / "proyectos" / "ejemplo-ficha.json"


@pytest.fixture(autouse=True)
def sin_salidas_de_github(monkeypatch):
    """En el CI, GITHUB_OUTPUT y compañía son los del job: los tests no escriben en ellos."""
    for nombre in ("GITHUB_OUTPUT", "GITHUB_ENV", "GITHUB_STEP_SUMMARY"):
        monkeypatch.delenv(nombre, raising=False)


# --- Ayudas -----------------------------------------------------------------------------------

def git(repo, *args, env=None):
    r = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, env=env)
    assert r.returncode == 0, r.stderr
    return r.stdout.strip()


def commit(repo, clave, mensaje, firmado=True, fecha=None, vacio=False):
    """Un commit en repo, firmado con la clave ssh de prueba o sin firmar; devuelve su hash."""
    if firmado:
        orden = ["-c", "gpg.format=ssh", "-c", f"user.signingkey={clave}", "commit", "-S"]
    else:
        orden = ["-c", "commit.gpgsign=false", "commit"]
    orden += ["-q", "-m", mensaje] + (["--allow-empty"] if vacio else [])
    env = None
    if fecha:
        env = dict(os.environ, GIT_AUTHOR_DATE=fecha, GIT_COMMITTER_DATE=fecha)
    git(repo, *orden, env=env)
    return git(repo, "rev-parse", "HEAD")


def merge(repo, clave, rama, mensaje, firmado=True):
    """Une rama en la rama actual con -s ours (el cambio de rama no sobrevive); devuelve el hash del merge."""
    if firmado:
        orden = ["-c", "gpg.format=ssh", "-c", f"user.signingkey={clave}", "merge", "-S"]
    else:
        orden = ["-c", "commit.gpgsign=false", "merge", "--no-gpg-sign"]
    git(repo, *orden, "-q", "-s", "ours", "-m", mensaje, rama)
    return git(repo, "rev-parse", "HEAD")


def anade(repo, ruta, texto):
    """Añade un párrafo al final de una fuente de documentos y lo deja en el índice."""
    with open(repo / ruta, "a", encoding="utf-8") as f:
        f.write(f"\n{texto}\n")
    git(repo, "add", ruta)


def con_ficha(docs, clave, firmado=True):
    """La ficha de ejemplo del contrato en docs/datos/proyectos.json, en un commit; devuelve su hash."""
    destino = docs / "datos" / "proyectos.json"
    destino.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(FICHA_EJEMPLO, destino)
    git(docs, "add", "datos/proyectos.json")
    return commit(docs, clave, "La ficha de proyectos", firmado=firmado)


def linea_firmantes(clave, opciones='namespaces="git"'):
    tipo, cuerpo = Path(f"{clave}.pub").read_text(encoding="utf-8").split()[:2]
    return f"documentos {opciones} {tipo} {cuerpo}\n"


def contenido_py(*args):
    return subprocess.run([sys.executable, "-B", str(CONTENIDO_PY), *map(str, args)],
                          capture_output=True, text=True, timeout=600)


def genera(codigo, salida, *extra, version=VERSION):
    return contenido_py("genera", "--codigo", codigo, "--version", version, "--salida", salida, *extra)


def salidas(fichero):
    return dict(l.split("=", 1) for l in fichero.read_text(encoding="utf-8").splitlines() if l)


def vacia(salida):
    return not any((salida / n).exists() for n in FICHEROS)


def overlay(directorio, etiqueta_contenido="sin-imagen", con_contenido=True, repetida=False, sin=None):
    """Un kustomization.yaml como el de los overlays, en una ruta que no debe salir en ningún mensaje."""
    entradas = [
        "images:",
        f"  - name: {IMAGEN_WEB}",
        "    newTag: v9.9.8",
        f"    digest: {DIGEST_A}",
    ]
    if con_contenido:
        for _ in range(2 if repetida else 1):
            entradas.append(f"  - name: {IMAGEN_CONTENIDO}")
            if sin != "newTag":
                entradas.append(f"    newTag: {etiqueta_contenido}  # la escribe contenido")
            if sin != "digest":
                entradas.append(f"    digest: {DIGEST_B}")
    texto = "\n".join([
        "apiVersion: kustomize.config.k8s.io/v1beta1",
        "kind: Kustomization",
        "resources:",
        "  - ../../base",
        "patches:",
        "  - target:",
        "      kind: Deployment",
        "      name: transparencia",
        "    path: replicas.yaml",
        *entradas,
        "configMapGenerator:",
        "  - name: otra",
        "    literals: [a=b]",
        "",
    ])
    ruta = directorio / "repo-gitops-privado" / "overlays" / "qa" / "kustomization.yaml"
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_text(texto, encoding="utf-8")
    return ruta


# --- Fixtures ---------------------------------------------------------------------------------

@pytest.fixture(scope="module")
def clave(tmp_path_factory):
    """Una clave ssh ed25519 temporal, sin frase: la ruta de la privada (la pública, en .pub)."""
    privada = tmp_path_factory.mktemp("clave") / "firma"
    subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C", "pruebas", "-f", str(privada)],
                   check=True, capture_output=True)
    return privada


@pytest.fixture
def codigo(tmp_path, clave):
    """El código de una versión: una copia de web/ con la clave temporal en web/firmantes, en su propio git."""
    d = tmp_path / "codigo"
    shutil.copytree(RAIZ / "web", d / "web", ignore=shutil.ignore_patterns("__pycache__", "contenido"))
    (d / "web" / "firmantes").write_text(linea_firmantes(clave), encoding="utf-8")
    git(d.parent, "init", "-q", str(d))
    git(d, "add", "-A")
    git(d, "-c", "commit.gpgsign=false", "commit", "-q", "-m", "Versión de prueba")
    return d


@pytest.fixture
def docs(tmp_path, clave, monkeypatch):
    """Un documentos de prueba con un primer commit firmado, hacia el que apunta MYCELIUM_DOCUMENTOS."""
    d = tmp_path / "documentos"
    shutil.copytree(FUENTES, d)
    git(d.parent, "init", "-q", str(d))
    git(d, "add", "-A")
    commit(d, clave, "Primer cambio de ejemplo")
    monkeypatch.setenv("MYCELIUM_DOCUMENTOS", str(d))
    return d


# --- genera y la puerta de firmas -------------------------------------------------------------

def test_todo_firmado_pasa_y_escribe_los_tres_ficheros(codigo, docs, clave, tmp_path):
    anade(docs, "privacidad.md", "Un párrafo firmado más.")
    commit(docs, clave, "Cambio firmado")
    salida = tmp_path / "salida"
    r = genera(codigo, salida)
    assert r.returncode == 0, r.stderr
    for nombre in FICHEROS:
        assert (salida / nombre).stat().st_size > 0, nombre
    assert "Un párrafo firmado más." in (salida / "privacidad.html").read_text(encoding="utf-8")


def test_firma_sin_firmar_en_privacidad_para_y_deja_la_salida_vacia(codigo, docs, tmp_path):
    anade(docs, "privacidad.md", "Un párrafo sin firmar.")
    h = commit(docs, None, "Cambio sin firmar", firmado=False)
    salida = tmp_path / "salida"
    r = genera(codigo, salida)
    assert r.returncode == 1
    assert "::error::" in r.stderr and "puerta de firmas" in r.stderr
    assert h[:7] in r.stderr
    assert vacia(salida)


def test_firma_sin_firmar_fuera_de_las_fuentes_pero_en_la_tabla_para(codigo, docs, tmp_path):
    h = commit(docs, None, "Cambio sin firmar que no toca las fuentes", firmado=False, vacio=True)
    salida = tmp_path / "salida"
    r = genera(codigo, salida)
    assert r.returncode == 1
    assert h[:7] in r.stderr
    assert vacia(salida)


def test_firma_sin_firmar_antiguo_en_manifiesto_fuera_de_la_tabla_para(codigo, docs, clave, tmp_path):
    anade(docs, "manifiesto.md", "Un párrafo antiguo sin firmar.")
    h = commit(docs, None, "Cambio antiguo sin firmar", firmado=False)
    for n in range(N_CAMBIOS + 1):
        commit(docs, clave, f"Cambio firmado {n}", vacio=True)
    # Ya no sale en la tabla: lo encuentra porque toca una fuente.
    assert h not in git(docs, "log", f"-n{N_CAMBIOS}", "--format=%H").split()
    salida = tmp_path / "salida"
    r = genera(codigo, salida)
    assert r.returncode == 1
    assert h[:7] in r.stderr
    assert vacia(salida)


def test_firma_sin_firmar_en_una_rama_que_entro_por_merge_para(codigo, docs, clave, tmp_path):
    principal = git(docs, "rev-parse", "--abbrev-ref", "HEAD")
    git(docs, "checkout", "-q", "-b", "lateral")
    anade(docs, "manifiesto.md", "Un párrafo lateral sin firmar.")
    h = commit(docs, None, "Cambio lateral sin firmar", firmado=False)
    git(docs, "checkout", "-q", principal)
    commit(docs, clave, "Cambio firmado en la principal", vacio=True)
    merge(docs, clave, "lateral", "Merge firmado de lateral")
    for n in range(N_CAMBIOS + 1):
        commit(docs, clave, f"Cambio firmado {n}", vacio=True)
    # Así muerde el código de antes: no sale en la tabla, la simplificación de historia por
    # defecto no lo lista y su cambio no sobrevivió al merge.
    assert h not in git(docs, "log", f"-n{N_CAMBIOS}", "--format=%H").split()
    assert h not in git(docs, "log", "--format=%H", "--",
                        "manifiesto.md", "junta/pendientes.md", "privacidad.md").split()
    assert "Un párrafo lateral sin firmar." not in (docs / "manifiesto.md").read_text(encoding="utf-8")
    salida = tmp_path / "salida"
    r = genera(codigo, salida)
    assert r.returncode == 1
    assert "puerta de firmas" in r.stderr
    assert h[:7] in r.stderr
    assert vacia(salida)


def test_firma_merge_sin_firmar_que_toca_una_fuente_para(codigo, docs, clave, tmp_path):
    principal = git(docs, "rev-parse", "--abbrev-ref", "HEAD")
    git(docs, "checkout", "-q", "-b", "lateral")
    anade(docs, "privacidad.md", "Un párrafo lateral firmado.")
    commit(docs, clave, "Cambio lateral firmado")
    git(docs, "checkout", "-q", principal)
    commit(docs, clave, "Cambio firmado en la principal", vacio=True)
    m = merge(docs, clave, "lateral", "Merge sin firmar de lateral", firmado=False)
    for n in range(N_CAMBIOS + 1):
        commit(docs, clave, f"Cambio firmado {n}", vacio=True)
    # Ya no sale en la tabla: lo encuentra porque el merge difiere en una fuente de un padre.
    assert m not in git(docs, "log", f"-n{N_CAMBIOS}", "--format=%H").split()
    salida = tmp_path / "salida"
    r = genera(codigo, salida)
    assert r.returncode == 1
    assert m[:7] in r.stderr
    assert vacia(salida)


def test_valid_before_respeta_los_commits_anteriores(codigo, docs, clave, tmp_path):
    """Una clave retirada con valid-before: lo firmado antes de esa fecha sigue pasando."""
    (codigo / "web" / "firmantes").write_text(
        linea_firmantes(clave, 'namespaces="git",valid-before="20260601"'), encoding="utf-8")
    antes = git(docs, "rev-parse", "HEAD")   # su fecha de commit es 2026-01-01 (conftest)
    r = genera(codigo, tmp_path / "antes")
    assert r.returncode == 0, r.stderr

    despues = commit(docs, clave, "Firmado tras retirar la clave", fecha="2026-07-01T12:00:00+00:00", vacio=True)
    salida = tmp_path / "despues"
    r = genera(codigo, salida)
    assert r.returncode == 1
    assert despues[:7] in r.stderr
    assert antes[:7] not in r.stderr
    assert vacia(salida)


def test_etiqueta_es_version_doc7_y_publica_si_el_overlay_lleva_otra(codigo, docs, tmp_path, monkeypatch):
    fichero = tmp_path / "github_output"
    monkeypatch.setenv("GITHUB_OUTPUT", str(fichero))
    ov = overlay(tmp_path, etiqueta_contenido="v9.9.8-doc0000000")
    r = genera(codigo, tmp_path / "salida", "--overlay", ov, "--entorno", "qa")
    assert r.returncode == 0, r.stderr
    cabeza = git(docs, "rev-parse", "HEAD")
    assert salidas(fichero) == {
        "publica": "true",
        "etiqueta": f"{VERSION}-doc{cabeza[:7]}",
        "documentos": cabeza,
        "revision": git(codigo, "rev-parse", "HEAD"),
    }


def test_sin_cambios_si_el_overlay_ya_declara_la_etiqueta(codigo, docs, tmp_path, monkeypatch):
    fichero = tmp_path / "github_output"
    monkeypatch.setenv("GITHUB_OUTPUT", str(fichero))
    etiqueta = f"{VERSION}-doc{git(docs, 'rev-parse', 'HEAD')[:7]}"
    ov = overlay(tmp_path, etiqueta_contenido=etiqueta)
    r = genera(codigo, tmp_path / "salida", "--overlay", ov, "--entorno", "qa")
    assert r.returncode == 0, r.stderr
    assert f"qa: sin cambios ({etiqueta})" in r.stdout
    assert salidas(fichero)["publica"] == "false"


def test_falla_si_el_overlay_no_tiene_la_entrada_de_contenido(codigo, docs, tmp_path, monkeypatch):
    fichero = tmp_path / "github_output"
    monkeypatch.setenv("GITHUB_OUTPUT", str(fichero))
    ov = overlay(tmp_path, con_contenido=False)
    r = genera(codigo, tmp_path / "salida", "--overlay", ov, "--entorno", "qa")
    assert r.returncode != 0
    assert "::error::" in r.stderr and "el overlay de qa" in r.stderr and IMAGEN_CONTENIDO in r.stderr
    assert not fichero.exists() or "publica=true" not in fichero.read_text(encoding="utf-8")


def test_version_anterior_al_canal_no_publica(tmp_path, monkeypatch):
    viejo = tmp_path / "viejo"
    (viejo / "web").mkdir(parents=True)
    (viejo / "web" / "genera.py").write_text("raise SystemExit('no debería correr')\n", encoding="utf-8")
    fichero = tmp_path / "github_output"
    monkeypatch.setenv("GITHUB_OUTPUT", str(fichero))
    r = genera(viejo, tmp_path / "salida", "--overlay", overlay(tmp_path), "--entorno", "prod", version="v0.3.0")
    assert r.returncode == 0, r.stderr
    assert "la versión v0.3.0 de prod es anterior al canal de contenido: nada que publicar" in r.stdout
    assert salidas(fichero) == {"publica": "false"}
    assert not (tmp_path / "salida").exists()


# --- la foto de GitHub (#81) ------------------------------------------------------------------

def huella_prueba():
    return hashlib.sha256(FOTO_PRUEBA.read_bytes()).hexdigest()[:7]


def test_con_foto_la_etiqueta_lleva_gh_y_el_contenido_la_foto(codigo, docs, clave, tmp_path, monkeypatch):
    con_ficha(docs, clave)
    fichero = tmp_path / "github_output"
    monkeypatch.setenv("GITHUB_OUTPUT", str(fichero))
    salida = tmp_path / "salida"
    r = genera(codigo, salida, "--github", FOTO_PRUEBA)
    assert r.returncode == 0, r.stderr
    cabeza = git(docs, "rev-parse", "HEAD")
    assert salidas(fichero)["etiqueta"] == f"{VERSION}-doc{cabeza[:7]}-gh{huella_prueba()}"
    assert salidas(fichero)["publica"] == "true"
    assert (salida / "proyectos-github.json").read_bytes() == FOTO_PRUEBA.read_bytes()


def test_con_la_misma_foto_no_hay_cambios(codigo, docs, clave, tmp_path, monkeypatch):
    con_ficha(docs, clave)
    fichero = tmp_path / "github_output"
    monkeypatch.setenv("GITHUB_OUTPUT", str(fichero))
    etiqueta = f"{VERSION}-doc{git(docs, 'rev-parse', 'HEAD')[:7]}-gh{huella_prueba()}"
    ov = overlay(tmp_path, etiqueta_contenido=etiqueta)
    r = genera(codigo, tmp_path / "salida", "--overlay", ov, "--entorno", "qa", "--github", FOTO_PRUEBA)
    assert r.returncode == 0, r.stderr
    assert f"qa: sin cambios ({etiqueta})" in r.stdout
    assert salidas(fichero)["publica"] == "false"


def test_sin_foto_la_etiqueta_es_la_de_siempre_y_no_queda_foto(codigo, docs, clave, tmp_path, monkeypatch):
    con_ficha(docs, clave)
    fichero = tmp_path / "github_output"
    monkeypatch.setenv("GITHUB_OUTPUT", str(fichero))
    salida = tmp_path / "salida"
    r = genera(codigo, salida, "--github", FOTO_PRUEBA)
    assert r.returncode == 0, r.stderr
    assert (salida / "proyectos-github.json").is_file()
    r = genera(codigo, salida)
    assert r.returncode == 0, r.stderr
    cabeza = git(docs, "rev-parse", "HEAD")
    assert salidas(fichero)["etiqueta"] == f"{VERSION}-doc{cabeza[:7]}"
    assert "-gh" not in salidas(fichero)["etiqueta"]
    assert not (salida / "proyectos-github.json").exists()


def test_con_foto_y_sin_ficha_genera_sin_la_foto(codigo, docs, tmp_path, monkeypatch):
    fichero = tmp_path / "github_output"
    monkeypatch.setenv("GITHUB_OUTPUT", str(fichero))
    salida = tmp_path / "salida"
    r = genera(codigo, salida, "--github", FOTO_PRUEBA)
    assert r.returncode == 0, r.stderr
    assert "-gh" not in salidas(fichero)["etiqueta"]
    assert "no tiene la ficha de proyectos" in r.stdout
    assert not (salida / "proyectos-github.json").exists()


def test_con_una_foto_que_no_existe_genera_sin_ella_y_avisa(codigo, docs, clave, tmp_path, monkeypatch):
    con_ficha(docs, clave)
    fichero = tmp_path / "github_output"
    monkeypatch.setenv("GITHUB_OUTPUT", str(fichero))
    salida = tmp_path / "salida"
    r = genera(codigo, salida, "--github", tmp_path / "no-esta.json")
    assert r.returncode == 0, r.stderr
    assert "-gh" not in salidas(fichero)["etiqueta"]
    assert "::warning::" in r.stdout
    assert not (salida / "proyectos-github.json").exists()


def test_una_version_sin_proyectos_py_genera_sin_foto(docs, clave, tmp_path, capsys):
    import contenido
    con_ficha(docs, clave)
    codigo_sin_proyectos = tmp_path / "sin-proyectos"
    (codigo_sin_proyectos / "web").mkdir(parents=True)
    (codigo_sin_proyectos / "web" / "contenido.py").write_text("", encoding="utf-8")
    assert contenido.foto_que_usa(FOTO_PRUEBA, codigo_sin_proyectos, docs, "v9.9.8") is None
    assert "anterior a la foto de GitHub" in capsys.readouterr().out


def test_firma_ficha_sin_firmar_para(codigo, docs, clave, tmp_path):
    h = con_ficha(docs, clave, firmado=False)
    for n in range(N_CAMBIOS + 1):
        commit(docs, clave, f"Cambio firmado {n}", vacio=True)
    # Ya no sale en la tabla: lo encuentra porque toca la ficha, que ahora lee el generador.
    assert h not in git(docs, "log", f"-n{N_CAMBIOS}", "--format=%H").split()
    salida = tmp_path / "salida"
    r = genera(codigo, salida)
    assert r.returncode != 0
    assert "puerta de firmas" in r.stderr
    assert h[:7] in r.stderr
    assert vacia(salida)


# --- lee y escribe ----------------------------------------------------------------------------

def test_escribe_cambia_exactamente_dos_lineas(tmp_path):
    ov = overlay(tmp_path)
    antes = ov.read_text(encoding="utf-8").split("\n")
    r = contenido_py("escribe", "--overlay", ov, "--entorno", "qa", "--imagen", IMAGEN_CONTENIDO,
                     "--etiqueta", "v1.2.3-doc1234567", "--digest", DIGEST_C)
    assert r.returncode == 0, r.stderr
    despues = ov.read_text(encoding="utf-8").split("\n")
    assert len(antes) == len(despues)
    cambiadas = [(a, d) for a, d in zip(antes, despues) if a != d]
    assert cambiadas == [
        ("    newTag: sin-imagen  # la escribe contenido", "    newTag: v1.2.3-doc1234567  # la escribe contenido"),
        (f"    digest: {DIGEST_B}", f"    digest: {DIGEST_C}"),
    ]
    for campo, esperado in (("newTag", "v1.2.3-doc1234567"), ("digest", DIGEST_C)):
        r = contenido_py("lee", "--overlay", ov, "--entorno", "qa", "--imagen", IMAGEN_CONTENIDO, "--campo", campo)
        assert r.returncode == 0 and r.stdout == f"{esperado}\n", r.stderr
    r = contenido_py("lee", "--overlay", ov, "--entorno", "qa", "--imagen", IMAGEN_WEB)
    assert r.stdout == "v9.9.8\n"


@pytest.mark.parametrize("orden", ["lee", "escribe"])
@pytest.mark.parametrize("caso, mensaje", [
    (dict(con_contenido=False), "no tiene la entrada"),
    (dict(repetida=True), "repetida"),
    (dict(sin="newTag"), "le falta newTag"),
    (dict(sin="digest"), "le falta digest"),
])
def test_lee_y_escribe_fallan_si_la_entrada_falta_o_esta_repetida(tmp_path, orden, caso, mensaje):
    ov = overlay(tmp_path, **caso)
    antes = ov.read_bytes()
    extra = ["--etiqueta", "v1.2.3-doc1234567", "--digest", DIGEST_C] if orden == "escribe" else []
    r = contenido_py(orden, "--overlay", ov, "--entorno", "qa", "--imagen", IMAGEN_CONTENIDO, *extra)
    assert r.returncode != 0
    assert mensaje in r.stderr and "el overlay de qa" in r.stderr
    assert r.stdout == ""
    assert ov.read_bytes() == antes


def test_escribe_rechaza_un_digest_o_una_etiqueta_malos(tmp_path):
    ov = overlay(tmp_path)
    antes = ov.read_bytes()
    for etiqueta, digest in (("v1.2.3-doc1234567", "sha256:corto"), ("", DIGEST_C)):
        r = contenido_py("escribe", "--overlay", ov, "--entorno", "qa", "--imagen", IMAGEN_CONTENIDO,
                         "--etiqueta", etiqueta, "--digest", digest)
        assert r.returncode != 0
    assert ov.read_bytes() == antes


def test_ningun_mensaje_dice_la_ruta_del_overlay(codigo, docs, tmp_path):
    ov = overlay(tmp_path)
    etiqueta = f"{VERSION}-doc{git(docs, 'rev-parse', 'HEAD')[:7]}"
    sin_entrada = overlay(tmp_path / "otro", con_contenido=False)
    no_existe = tmp_path / "repo-gitops-privado" / "overlays" / "prod" / "kustomization.yaml"
    llamadas = [
        ("lee", "--overlay", ov, "--entorno", "qa", "--imagen", IMAGEN_WEB),
        ("lee", "--overlay", sin_entrada, "--entorno", "qa", "--imagen", IMAGEN_CONTENIDO),
        ("lee", "--overlay", no_existe, "--entorno", "prod", "--imagen", IMAGEN_WEB),
        ("escribe", "--overlay", ov, "--entorno", "qa", "--imagen", IMAGEN_CONTENIDO,
         "--etiqueta", etiqueta, "--digest", DIGEST_C),
        ("escribe", "--overlay", ov, "--entorno", "qa", "--imagen", IMAGEN_CONTENIDO,
         "--etiqueta", etiqueta, "--digest", "sha256:malo"),
        ("escribe", "--overlay", no_existe, "--entorno", "prod", "--imagen", IMAGEN_CONTENIDO,
         "--etiqueta", etiqueta, "--digest", DIGEST_C),
        # Con la etiqueta ya escrita: «sin cambios».
        ("genera", "--codigo", codigo, "--version", VERSION, "--salida", tmp_path / "salida",
         "--overlay", ov, "--entorno", "qa"),
        ("genera", "--codigo", codigo, "--version", VERSION, "--salida", tmp_path / "salida",
         "--overlay", sin_entrada, "--entorno", "qa"),
        ("genera", "--codigo", codigo, "--version", VERSION, "--salida", tmp_path / "salida",
         "--overlay", no_existe, "--entorno", "prod"),
    ]
    for args in llamadas:
        r = contenido_py(*args)
        texto = r.stdout + r.stderr
        assert texto.strip(), args
        for rastro in (str(ov), "repo-gitops-privado", "kustomization", "overlays/"):
            assert rastro not in texto, (args[0], texto)


# --- contenido.sh -----------------------------------------------------------------------------

def docker_falso(tmp_path):
    """Un docker en PATH que solo deja una marca y falla."""
    bin_ = tmp_path / "bin"
    bin_.mkdir()
    marca = tmp_path / "docker-llamado"
    docker = bin_ / "docker"
    docker.write_text(f'#!/bin/sh\ntouch "{marca}"\nexit 1\n', encoding="utf-8")
    docker.chmod(0o755)
    return bin_, marca


def solo_prueba(tmp_path, auths):
    bin_, marca = docker_falso(tmp_path)
    config = tmp_path / "docker-config"
    config.mkdir()
    (config / "config.json").write_text(json.dumps({"auths": auths}), encoding="utf-8")
    contenido = tmp_path / "contenido"
    contenido.mkdir()
    for nombre in FICHEROS:
        (contenido / nombre).write_text("x", encoding="utf-8")
    codigo = tmp_path / "codigo"
    (codigo / "web" / "imagen").mkdir(parents=True)
    (codigo / "web" / "imagen" / "comprueba.py").write_text("", encoding="utf-8")
    env = dict(os.environ, PATH=f"{bin_}{os.pathsep}{os.environ['PATH']}", DOCKER_CONFIG=str(config),
               WEB_PRUEBA=f"{IMAGEN_WEB}@{DIGEST_A}")
    r = subprocess.run(["bash", str(CONTENIDO_SH), "--solo-prueba", str(contenido), str(codigo)],
                       capture_output=True, text=True, env=env, timeout=60)
    return r, marca


def test_solo_prueba_se_niega_con_una_sesion_de_ghcr_y_no_llama_a_docker(tmp_path):
    r, marca = solo_prueba(tmp_path, {"ghcr.io": {"auth": "eDp5"}})
    assert r.returncode != 0
    assert "::error::" in r.stderr and "ghcr.io" in r.stderr
    assert not marca.exists()


def test_solo_prueba_sin_sesion_de_ghcr_si_llega_a_docker(tmp_path):
    """El control del anterior: sin la sesión, el docker falso sí se llama."""
    r, marca = solo_prueba(tmp_path, {"otro.example": {"auth": "eDp5"}})
    assert r.returncode != 0
    assert marca.exists()


TEXTO_FOTO = '{"esquema": "foto de prueba"}\n'
H_FOTO = hashlib.sha256(TEXTO_FOTO.encode("utf-8")).hexdigest()[:7]


def publica(tmp_path, etiqueta, foto=None):
    """Lanza contenido.sh --publica con un docker falso; devuelve (resultado, marca de docker)."""
    bin_, marca = docker_falso(tmp_path)
    contenido = tmp_path / "contenido"
    contenido.mkdir()
    for nombre in FICHEROS:
        (contenido / nombre).write_text("x", encoding="utf-8")
    if foto is not None:
        (contenido / "proyectos-github.json").write_text(foto, encoding="utf-8")
    env = dict(os.environ, PATH=f"{bin_}{os.pathsep}{os.environ['PATH']}", VERSION="v9.9.9",
               ETIQUETA=etiqueta, CODIGO_SHA="a" * 40, DOCUMENTOS_SHA="1234567" + "0" * 33)
    r = subprocess.run(["bash", str(CONTENIDO_SH), "--publica", str(contenido)],
                       capture_output=True, text=True, env=env, timeout=60)
    return r, marca


@pytest.mark.parametrize("etiqueta, foto", [
    (f"v9.9.9-doc1234567-gh{H_FOTO}", TEXTO_FOTO),
    ("v9.9.9-doc1234567", None),
])
def test_publica_con_la_etiqueta_y_la_foto_que_cuadran_llega_a_docker(tmp_path, etiqueta, foto):
    r, marca = publica(tmp_path, etiqueta, foto)
    assert marca.exists(), r.stderr


@pytest.mark.parametrize("etiqueta, foto, mensaje", [
    ("v9.9.9-doc1234567-gh0000000", TEXTO_FOTO, "no es la de la etiqueta"),
    (f"v9.9.9-doc1234567-gh{H_FOTO}", None, "le falta proyectos-github.json"),
    ("v9.9.9-doc1234567", TEXTO_FOTO, "no lo dice"),
    (f"v9.9.9-doc7654321-gh{H_FOTO}", TEXTO_FOTO, "no es del commit de documentos"),
    ("v9.9.9-doc1234567-ghzzzzzzz", TEXTO_FOTO, "no es v9.9.9-doc<7>"),
])
def test_publica_rechaza_la_etiqueta_o_la_foto_que_no_cuadran_sin_llegar_a_docker(tmp_path, etiqueta, foto, mensaje):
    r, marca = publica(tmp_path, etiqueta, foto)
    assert r.returncode != 0
    assert "::error::" in r.stderr and mensaje in r.stderr, r.stderr
    assert not marca.exists()


def variable_sh(nombre):
    lineas = [l for l in CONTENIDO_SH.read_text(encoding="utf-8").splitlines() if l.startswith(f"{nombre}=")]
    assert len(lineas) == 1, lineas
    return lineas[0].split("=", 1)[1]


def test_uv_es_una_version_exacta():
    assert re.fullmatch(r'"uv==\d+\.\d+\.\d+"', variable_sh("UV"))


def test_buildkit_es_el_de_imagen_yml():
    m = re.search(r"^\s+BUILDKIT:\s*(\S+)\s*$", IMAGEN_YML.read_text(encoding="utf-8"), re.M)
    assert m
    assert variable_sh("BUILDKIT") == m.group(1)
    assert "@sha256:" in m.group(1)
