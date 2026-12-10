#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Comprueba que la página servida lleva las cabeceras de web/cabeceras (#15, #12).

    python3 web/imagen/comprueba.py http://127.0.0.1:8080

Lo usa el CI contra la imagen recién construida, y sirve igual contra QA desde la red local. Mira
la raíz, privacidad.html, una fuente y una ruta que no existe (un 404 también tiene que llevar la CSP). Compara cada
cabecera con web/cabeceras, con el nonce como 32 caracteres hexadecimales que cambian en cada
petición, y además que no hay cookies y que el servidor no dice su versión.

La raíz y privacidad.html solo dan 200 con el contenido montado en /srv/contenido (D38, #54): la
imagen de código no lleva las páginas, y sin el contenido las dos dan 404 y esta comprobación
falla. En local se monta el que deja genera.py en web/contenido (web/README.md, «Imagen»).

Con `--contenido DIR` (D38, #54), además pide /, /index.html, /privacidad.html y /tarjeta.png y
comprueba que cada cuerpo es byte a byte su fichero de DIR (/ contra index.html): que la imagen
sirve justo el contenido generado.

    python3 web/imagen/comprueba.py http://127.0.0.1:8080 --contenido web/contenido

No vale tal cual contra prod ni contra la dirección pública de QA: allí responde Cloudflare, que
puede poner sus cookies (__cf_bm, cf_clearance). Lo que llega por Cloudflare lo miran los casos
del borde de validar-qa (web/README.md, «Imagen»).

Sale con 0 si todo está bien; si no, dice qué falla y sale con 1. Solo biblioteca estándar.
"""

import argparse
import http.client
import pathlib
import re
import sys
import urllib.parse

AQUI = pathlib.Path(__file__).resolve().parent
sys.dont_write_bytecode = True  # no dejar __pycache__ en web/imagen
sys.path.insert(0, str(AQUI))
import nginx  # noqa: E402  (mismo lector de web/cabeceras que el generador)

NONCE = re.compile(r"[0-9a-f]{32}")
# Ruta servida → fichero del contenido generado que tiene que devolver, byte a byte (D38).
CONTENIDO = {
    "/": "index.html",
    "/index.html": "index.html",
    "/privacidad.html": "privacidad.html",
    "/tarjeta.png": "tarjeta.png",
}


def pedir_con_cuerpo(base, ruta):
    u = urllib.parse.urlsplit(base)
    clase = http.client.HTTPSConnection if u.scheme == "https" else http.client.HTTPConnection
    c = clase(u.netloc, timeout=10)
    c.request("GET", ruta, headers={"User-Agent": "comprueba.py"})
    r = c.getresponse()
    cuerpo = r.read()
    c.close()
    return r.status, r.headers, cuerpo


def pedir(base, ruta):
    st, h, _ = pedir_con_cuerpo(base, ruta)
    return st, h


def comparar_contenido(base, directorio):
    """Pide cada ruta de CONTENIDO y devuelve los fallos: estado, o cuerpo distinto de su fichero."""
    directorio = pathlib.Path(directorio)
    fallos = []
    for ruta, nombre in CONTENIDO.items():
        fichero = directorio / nombre
        try:
            esperado = fichero.read_bytes()
        except OSError as e:
            fallos.append(f"{ruta}: no puedo leer {fichero}: {e.strerror}")
            continue
        st, _, cuerpo = pedir_con_cuerpo(base, ruta)
        if st != 200:
            fallos.append(f"{ruta}: estado {st}, esperaba 200 con {fichero}")
        elif cuerpo != esperado:
            fallos.append(
                f"{ruta}: el cuerpo no es {fichero} byte a byte "
                f"({len(cuerpo)} bytes servidos, {len(esperado)} en el fichero)"
            )
        else:
            print(f"{st} {ruta} = {nombre}")
    return fallos


def esperadas(bloques, ruta):
    """Las cabeceras que tocan en `ruta`: las de /* y, encima, las del bloque más largo que case."""
    generales = dict((n.lower(), v) for n, v in next(c for r, c in bloques if r == "/*"))
    cab = dict(generales)
    for r, c in bloques:
        if nginx.exacta(r):
            continue
        loc = nginx.location(r)
        if loc and ruta.startswith(loc):
            cab.update((n.lower(), v) for n, v in c)
    # Una ruta sin * vale solo para esa dirección, y va después de los prefijos.
    for r, c in bloques:
        if nginx.exacta(r) and r == ruta:
            cab.update((n.lower(), v) for n, v in c)
    return cab


def casa(esperado, recibido):
    """Igualdad exacta, salvo {NONCE}, que tiene que ser un nonce de 32 hex. Devuelve el nonce."""
    partes = esperado.split(nginx.MARCA_NONCE)
    patron = "(" + NONCE.pattern + ")"
    m = re.fullmatch(patron.join(map(re.escape, partes)), recibido or "")
    if not m:
        return False, None
    return True, (m.group(1) if len(partes) > 1 else None)


def main():
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("base", help="p. ej. http://127.0.0.1:8080")
    p.add_argument("--cabeceras", type=pathlib.Path, default=AQUI.parent / "cabeceras")
    p.add_argument("--fuente", default=None, help="ruta de una fuente; por defecto, la primera de publico/fuentes")
    p.add_argument("--contenido", type=pathlib.Path, default=None,
                   help="directorio del contenido generado: comprueba que se sirve byte a byte (D38)")
    a = p.parse_args()

    bloques = nginx.leer(a.cabeceras.read_text(encoding="utf-8"))
    nginx.comprobar(bloques)
    fuente = a.fuente
    if fuente is None:
        woff = sorted((AQUI.parent / "publico" / "fuentes").glob("*.woff2"))
        fuente = "/fuentes/" + woff[0].name if woff else None

    fallos, nonces = [], []
    casos = [("/", 200), ("/privacidad.html", 200), ("/no-existe-" + "x" * 8, 404)] + ([(fuente, 200)] if fuente else [])
    if a.contenido is not None:
        # Las demás rutas del contenido llevan también las cabeceras de /*.
        casos += [("/index.html", 200), ("/tarjeta.png", 200)]
    for ruta, estado in casos + [("/", 200)]:
        st, h = pedir(a.base, ruta)
        if st != estado:
            fallos.append(f"{ruta}: estado {st}, esperaba {estado}")
        for nombre, valor in esperadas(bloques, ruta).items():
            bien, nonce = casa(valor, h.get(nombre))
            if not bien:
                fallos.append(f"{ruta}: {nombre} es {h.get(nombre)!r}, esperaba {valor!r}")
            if nonce:
                nonces.append(nonce)
        if h.get_all("Set-Cookie"):
            fallos.append(f"{ruta}: pone cookies: {h.get_all('Set-Cookie')}")
        if re.search(r"\d", h.get("Server", "")):
            fallos.append(f"{ruta}: el servidor dice su versión: {h.get('Server')!r}")
        print(f"{st} {ruta}")
    if len(nonces) != len(set(nonces)):
        fallos.append(f"el nonce se repite entre peticiones: {nonces}")
    if a.contenido is not None:
        fallos += comparar_contenido(a.base, a.contenido)

    for f in fallos:
        print("FALLA", f, file=sys.stderr)
    if fallos:
        sys.exit(1)
    print(f"bien: {len(casos) + 1} peticiones, cabeceras de {a.cabeceras.name}, {len(nonces)} nonces distintos")
    if a.contenido is not None:
        print(f"bien: el contenido servido es byte a byte el de {a.contenido}")


if __name__ == "__main__":
    main()
