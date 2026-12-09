"""Fixtures de los tests del generador de la página (web/genera.py).

Los tests no dependen del repositorio documentos de al lado ni escriben en el
web/publico/ ni en el web/contenido/ reales: usan las fuentes de ejemplo de
tests/fuentes, una copia de web/publico/ en tmp_path (donde quedan las plantillas
y estilo.css) y un directorio de salida aparte en tmp_path (fixture `contenido`,
donde genera.py escribe la página rellena y la tarjeta; D38). Un fixture de sesión
comprueba además que, al terminar la batería, ni web/publico/ ni web/contenido/
han cambiado.
"""
import os
import shutil
import subprocess
from pathlib import Path

import pytest

import genera

RAIZ = Path(__file__).resolve().parent.parent
FUENTES = Path(__file__).resolve().parent / "fuentes"


@pytest.fixture(autouse=True)
def git_aislado(monkeypatch):
    """La configuración de git de quien los corre (firmas, `log.showSignature`) no debe cambiar lo que lee `cambios()`."""
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    monkeypatch.setenv("GIT_AUTHOR_NAME", "Pruebas")
    monkeypatch.setenv("GIT_AUTHOR_EMAIL", "administracion@asociacionmycelium.org")
    monkeypatch.setenv("GIT_COMMITTER_NAME", "Pruebas")
    monkeypatch.setenv("GIT_COMMITTER_EMAIL", "administracion@asociacionmycelium.org")
    monkeypatch.setenv("GIT_AUTHOR_DATE", "2026-01-01T12:00:00+00:00")
    monkeypatch.setenv("GIT_COMMITTER_DATE", "2026-01-01T12:00:00+00:00")


@pytest.fixture(scope="session", autouse=True)
def web_publico_intacto():
    """Hace fallar la batería si algún test escribe en el web/publico/ o en el web/contenido/ reales (p. ej. llama a `genera.main()` sin pedir el fixture `publico`)."""
    real = RAIZ / "web" / "publico"
    contenido_real = RAIZ / "web" / "contenido"
    antes = instantanea(real)
    antes_contenido = instantanea(contenido_real) if contenido_real.exists() else None
    yield
    despues = instantanea(real)
    cambiados = sorted(r for r in antes.keys() | despues.keys() if antes.get(r) != despues.get(r))
    if cambiados:
        pytest.fail(
            f"web/publico/ ha cambiado durante la batería: {', '.join(cambiados)}. "
            "Algún test escribe en la página real sin pedir el fixture `publico`; "
            "`git checkout -- web/publico` la devuelve.",
            pytrace=False,
        )
    despues_contenido = instantanea(contenido_real) if contenido_real.exists() else None
    if despues_contenido != antes_contenido:
        pytest.fail(
            "web/contenido/ se ha creado o ha cambiado durante la batería. "
            "Algún test escribe el contenido real sin pedir el fixture `publico`.",
            pytrace=False,
        )


@pytest.fixture
def documentos(tmp_path, monkeypatch):
    """Un repositorio documentos de ejemplo, con dos cambios, hacia el que apunta el generador."""
    ruta = tmp_path / "documentos"
    shutil.copytree(FUENTES, ruta)
    for orden in (
        ["git", "init", "-q"],
        ["git", "add", "-A"],
        ["git", "-c", "commit.gpgsign=false", "commit", "-q", "-m", "Primer cambio de ejemplo"],
        ["git", "-c", "commit.gpgsign=false", "commit", "-q", "--allow-empty", "-m", "Segundo cambio de ejemplo"],
    ):
        subprocess.run(orden, cwd=ruta, check=True, capture_output=True)
    monkeypatch.setattr(genera, "DOCUMENTOS", ruta)
    return ruta


@pytest.fixture
def publico(tmp_path, monkeypatch):
    """Una copia de web/publico/ hacia la que se redirige toda ruta del generador que cuelgue de él.

    Así no se escribe nunca en el web/publico/ real, ni siquiera con rutas que añada otra issue.
    La salida por defecto (genera.SALIDA) va también a tmp_path: ver el fixture `contenido`.
    """
    origen = (genera.AQUI / "publico").resolve()
    copia = tmp_path / "publico"
    shutil.copytree(origen, copia)
    for nombre, valor in list(vars(genera).items()):
        if isinstance(valor, Path) and valor.resolve().is_relative_to(origen):
            monkeypatch.setattr(genera, nombre, copia / valor.resolve().relative_to(origen))
    monkeypatch.setattr(genera, "SALIDA", tmp_path / "contenido")
    return copia


@pytest.fixture
def contenido(publico, tmp_path):
    """El directorio donde `genera.main()` escribe la página rellena y la tarjeta (D38). Puede no existir aún."""
    return tmp_path / "contenido"


def instantanea(directorio):
    """Los bytes de cada fichero del directorio, por su ruta relativa."""
    directorio = Path(directorio)
    return {str(f.relative_to(directorio)): f.read_bytes() for f in sorted(directorio.rglob("*")) if f.is_file()}
