"""Tests de la imagen de código y de la imagen de contenido de la página (D38, #54).

La imagen de código no lleva las páginas que genera.py escribe con documentos: nginx las sirve
desde /srv/contenido, donde las deja el despliegue. La imagen de contenido tiene la misma base y
ningún RUN. comprueba.py --contenido mira que lo servido es byte a byte lo generado.
"""
import http.server
import re
import secrets
import subprocess
import sys
import threading
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
IMAGEN = RAIZ / "web" / "imagen"
CABECERAS = RAIZ / "web" / "cabeceras"
RUTAS_CONTENIDO = ("/", "/index.html", "/privacidad.html", "/tarjeta.png")


def lineas(fichero):
    return (IMAGEN / fichero).read_text(encoding="utf-8").splitlines()


def conf_nginx():
    r = subprocess.run(
        [sys.executable, "-I", "-B", str(IMAGEN / "nginx.py"), "--cabeceras", str(CABECERAS)],
        capture_output=True, text=True, check=True,
    )
    return r.stdout


def cabeceras_generales():
    """Las cabeceras del bloque /* de web/cabeceras, como [(nombre, valor), …]."""
    generales, dentro = [], False
    for linea in CABECERAS.read_text(encoding="utf-8").splitlines():
        if not linea.strip() or linea.lstrip().startswith("#"):
            continue
        if not linea[0].isspace():
            dentro = linea.strip() == "/*"
            continue
        if dentro:
            nombre, _, valor = linea.strip().partition(":")
            generales.append((nombre.strip(), valor.strip()))
    assert generales
    return generales


def bloque(conf, cabecera):
    """El cuerpo de la location que empieza por `cabecera` (`location = / {`)."""
    m = re.search(re.escape(cabecera) + r"\n(.*?)\n        \}", conf, re.S)
    assert m, f"no está «{cabecera}» en la configuración"
    return m.group(1)


# --- Dockerfiles ------------------------------------------------------------------------------

def test_contenido_tiene_la_misma_base_y_ningun_run():
    desde_codigo = [l for l in lineas("Dockerfile") if l.startswith("FROM ")]
    desde_contenido = [l for l in lineas("Dockerfile.contenido") if l.startswith("FROM ")]
    assert len(desde_contenido) == 1
    assert desde_contenido[0] == desde_codigo[-1]
    assert "@sha256:" in desde_contenido[0]
    instrucciones = [l.split()[0] for l in lineas("Dockerfile.contenido") if l.strip() and not l.startswith("#")]
    assert instrucciones == ["FROM", "COPY"]
    assert not [l for l in lineas("Dockerfile.contenido") if l.lstrip().upper().startswith("RUN")]
    assert "COPY . /contenido/" in lineas("Dockerfile.contenido")


def test_codigo_no_copia_las_paginas():
    copias = [l for l in lineas("Dockerfile") if l.startswith("COPY ")]
    assert copias
    for linea in copias:
        origenes = [t for t in linea.split()[1:-1] if not t.startswith("--")]
        for origen in origenes:
            assert origen.rstrip("/") != "publico", linea
            for pagina in ("index.html", "privacidad.html", "tarjeta.png"):
                assert pagina not in origen, linea
    texto = "\n".join(copias)
    for codigo in ("publico/estilo.css", "publico/favicon.svg", "publico/fuentes/"):
        assert codigo in texto


# --- nginx ------------------------------------------------------------------------------------

def test_nginx_sirve_el_contenido_desde_srv_contenido():
    conf = conf_nginx()
    servidor = conf.split("        location ", 1)[0]
    assert "root /srv/pagina;" in servidor
    # Las cabeceras de /* van al nivel server, con always.
    for nombre, valor in cabeceras_generales():
        assert re.search(rf"^        add_header {re.escape(nombre)} \".*\" always;$", servidor, re.M), nombre
    for ruta in RUTAS_CONTENIDO:
        cuerpo = bloque(conf, f"location = {ruta} {{")
        assert "root /srv/contenido;" in cuerpo, ruta
        # Sin add_header propio: nginx hereda las de server, las mismas que el resto de la página.
        assert "add_header" not in cuerpo, ruta
    assert "try_files /index.html =404;" in bloque(conf, "location = / {")
    # Lo demás, desde /srv/pagina.
    resto = bloque(conf, "location / {")
    assert "root" not in resto and "try_files $uri $uri/ =404;" in resto
    assert conf.count("root /srv/contenido;") == len(RUTAS_CONTENIDO)
    assert "/srv/contenido" not in bloque(conf, "location /fuentes/ {")


# --- comprueba.py --contenido -----------------------------------------------------------------

FUENTE = "/fuentes/prueba.woff2"


def servidor(rutas):
    """Un http.server local que sirve `rutas` (ruta → bytes) con las cabeceras de web/cabeceras."""
    generales = cabeceras_generales()

    class Manejador(http.server.BaseHTTPRequestHandler):
        def version_string(self):
            return "prueba"

        def log_message(self, *args):
            pass

        def do_GET(self):
            cuerpo = rutas.get(self.path)
            self.send_response(200 if cuerpo is not None else 404)
            nonce = secrets.token_hex(16)
            for nombre, valor in generales:
                self.send_header(nombre, valor.replace("{NONCE}", nonce))
            if self.path.startswith("/fuentes/"):
                self.send_header("Cache-Control", "public, max-age=31536000, immutable")
            cuerpo = cuerpo if cuerpo is not None else b"no"
            self.send_header("Content-Length", str(len(cuerpo)))
            self.end_headers()
            self.wfile.write(cuerpo)

    s = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Manejador)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    return s


@pytest.fixture
def contenido(tmp_path):
    d = tmp_path / "contenido"
    d.mkdir()
    (d / "index.html").write_bytes("<!doctype html><title>índice</title>\n".encode())
    (d / "privacidad.html").write_bytes("<!doctype html><title>privacidad</title>\n".encode())
    (d / "tarjeta.png").write_bytes(b"\x89PNG\r\n\x1a\n" + bytes(range(256)))
    return d


def servido(d):
    """Lo que serviría la imagen con el contenido `d` montado, más una fuente."""
    return {
        "/": (d / "index.html").read_bytes(),
        "/index.html": (d / "index.html").read_bytes(),
        "/privacidad.html": (d / "privacidad.html").read_bytes(),
        "/tarjeta.png": (d / "tarjeta.png").read_bytes(),
        FUENTE: b"wOF2",
    }


def comprueba(s, *extra):
    base = f"http://127.0.0.1:{s.server_address[1]}"
    return subprocess.run(
        [sys.executable, "-I", "-B", str(IMAGEN / "comprueba.py"), base, "--fuente", FUENTE, *extra],
        capture_output=True, text=True, timeout=60,
    )


def test_comprueba_acepta_el_contenido_igual(contenido):
    s = servidor(servido(contenido))
    try:
        r = comprueba(s, "--contenido", str(contenido))
    finally:
        s.shutdown()
    assert r.returncode == 0, r.stderr
    assert "byte a byte" in r.stdout


@pytest.mark.parametrize("ruta", ["/", "/tarjeta.png"])
def test_comprueba_rechaza_un_contenido_distinto(contenido, ruta):
    s = servidor(servido(contenido) | {ruta: b"otra cosa"})
    try:
        r = comprueba(s, "--contenido", str(contenido))
    finally:
        s.shutdown()
    assert r.returncode == 1
    assert f"FALLA {ruta}: el cuerpo no es" in r.stderr


def test_comprueba_rechaza_el_contenido_que_falta(contenido):
    rutas = servido(contenido)
    del rutas["/privacidad.html"]
    s = servidor(rutas)
    try:
        r = comprueba(s, "--contenido", str(contenido))
    finally:
        s.shutdown()
    assert r.returncode == 1
    assert "/privacidad.html: estado 404" in r.stderr


def test_comprueba_sin_contenido_no_mira_los_cuerpos(contenido):
    s = servidor(servido(contenido) | {"/": b"otra cosa", "/tarjeta.png": b"otra"})
    try:
        r = comprueba(s)
    finally:
        s.shutdown()
    assert r.returncode == 0, r.stderr
    assert "byte a byte" not in r.stdout
