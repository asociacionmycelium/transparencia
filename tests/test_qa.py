"""Los casos del borde de validar-qa (`.claude/skills/validar-qa/scripts/qa.py`, D40, #73).

Sin red ni clúster: las partes que deciden, con respuestas construidas a mano como las da
Cloudflare.
"""
import hashlib

import qa

NONCE = "0123456789abcdef0123456789abcdef"
# Lo que Cloudflare inserta antes de </body> con Bot Fight Mode (JS Detections), recortado.
SCRIPT_CF = (f'<script nonce="{NONCE}">(function(){{function c(){{var b=a.contentDocument;'
             f"d.innerHTML=\"window.__CF$cv$params={{r:'0000000000000000',t:'AAAA'}};\"}}}})();</script>")
PAGINA = '<!DOCTYPE html>\n<html lang="es">\n<body>\n<p>Hola</p>\n</body>\n</html>\n'


def con_script(pagina, script=SCRIPT_CF):
    return pagina.replace("</body>", script + "</body>")


# ── B1 ───────────────────────────────────────────────────────────────────────────────────────────
def test_quita_el_script_de_cloudflare_y_queda_la_pagina():
    limpio, n = qa.quitar_scripts_cloudflare(con_script(PAGINA))
    assert (limpio, n) == (PAGINA, 1)


def test_quita_tambien_el_que_pide_cdn_cgi():
    script = f'<script nonce="{NONCE}" src="/cdn-cgi/challenge-platform/scripts/jsd/main.js"></script>'
    assert qa.quitar_scripts_cloudflare(con_script(PAGINA, script)) == (PAGINA, 1)


def test_no_quita_un_script_de_la_pagina():
    for script in ("<script>alert(1)</script>",
                   f'<script nonce="{NONCE}">console.log("propio")</script>',
                   '<script nonce="corto">window.__CF$cv$params={}</script>'):
        limpio, n = qa.quitar_scripts_cloudflare(con_script(PAGINA, script))
        assert n == 0 and limpio != PAGINA


def test_sin_no_transform_solo_se_admite_el_script_de_cloudflare():
    esperado = PAGINA.encode()
    assert qa.html_publicado(con_script(PAGINA).encode(), esperado, False) == (True, 1)
    assert qa.html_publicado(PAGINA.encode(), esperado, False) == (True, 0)
    cambiada = con_script(PAGINA).replace("Hola", "Adiós").encode()
    assert qa.html_publicado(cambiada, esperado, False)[0] is False


def test_con_no_transform_el_borde_da_los_bytes_publicados():
    esperado = PAGINA.encode()
    assert qa.html_publicado(esperado, esperado, True) == (True, 0)
    # D41: si Cloudflare vuelve a insertar su script, B1 falla
    assert qa.html_publicado(con_script(PAGINA).encode(), esperado, True)[0] is False


# ── B3 ───────────────────────────────────────────────────────────────────────────────────────────
HTML_HUELLA = ('<link rel="icon" href="favicon.svg" type="image/svg+xml">\n'
               '<link rel="preload" href="fuentes/a.woff2?v=111" as="font" type="font/woff2" crossorigin>\n'
               '<link rel="stylesheet" href="estilo.css?v=abc">\n')
CSS_HUELLA = ('@font-face { src: url("fuentes/a.woff2?v=111") format("woff2"); }\n'
              '@font-face { src: url("fuentes/b.woff2?v=222") format("woff2"); }\n'
              '.x { background: url("data:image/svg+xml,%3Csvg%3E") }\n')


def test_recursos_con_su_huella_sin_repetir():
    assert qa.recursos_del_borde(HTML_HUELLA, CSS_HUELLA) == [
        "fuentes/a.woff2?v=111", "estilo.css?v=abc", "fuentes/b.woff2?v=222"]


def test_recursos_sin_huella_como_en_la_v0_5_0():
    html = '<link rel="preload" href="fuentes/a.woff2" as="font">\n<link rel="stylesheet" href="estilo.css">\n'
    css = '@font-face { src: url("fuentes/a.woff2") }\n@font-face { src: url(fuentes/b.woff2) }\n'
    assert qa.recursos_del_borde(html, css) == ["fuentes/a.woff2", "estilo.css", "fuentes/b.woff2"]


def test_detecta_el_estilo_viejo_en_la_cache_de_borde():
    """Lo que pasó el 10/12/2026 con la v0.5.0 en prod: el HTML nuevo y el estilo.css de la v0.4.0."""
    etiqueta = {"web/publico/estilo.css": b"nuevo", "web/publico/fuentes/a.woff2": b"fuente"}
    borde = {"estilo.css": (200, {"cf-cache-status": "HIT", "age": "4456"}, b"viejo"),
             "fuentes/a.woff2": (200, {"cf-cache-status": "HIT"}, b"fuente")}
    viejos = qa.recursos_distintos(["estilo.css", "fuentes/a.woff2"], borde.__getitem__, etiqueta.__getitem__)
    assert viejos == ["estilo.css (200, cf-cache-status HIT, age 4456)"]


def test_con_huella_la_direccion_nueva_trae_el_fichero_nuevo():
    etiqueta = {"web/publico/estilo.css": b"nuevo"}
    nuevo = hashlib.sha256(b"nuevo").hexdigest()[:12]
    borde = {f"estilo.css?v={nuevo}": (200, {"cf-cache-status": "MISS"}, b"nuevo")}
    assert qa.recursos_distintos([f"estilo.css?v={nuevo}"], borde.__getitem__, etiqueta.__getitem__) == []


# ── B4 ───────────────────────────────────────────────────────────────────────────────────────────
def test_reto():
    assert qa.reto(403, {"cf-mitigated": "challenge"}) is True
    assert qa.reto(200, {}) is None          # desde esa red no sale el reto: no se puede medir
    assert qa.reto(403, {}) is False         # un 403 que no es el reto
    assert qa.reto(200, {"cf-mitigated": "challenge"}) is False


def test_cabeceras_de_curl_toma_la_ultima_respuesta():
    texto = ("HTTP/1.1 200 Connection established\r\n\r\n"
             "HTTP/2 403 \r\ncontent-type: text/html\r\ncf-mitigated: challenge\r\nserver: cloudflare\r\n\r\n")
    estado, cab = qa.cabeceras_texto(texto)
    assert estado == 403 and cab["cf-mitigated"] == "challenge" and qa.reto(estado, cab) is True
    assert qa.cabeceras_texto("") == (None, {})


# ── F0g, F0h y C5 con la foto de GitHub (D48, #81, #88) ────────────────────────────────────────────
def capa(ficheros, modo="w:gz"):
    """Una capa como la de `COPY . /contenido/`: un tar con el directorio y sus ficheros."""
    import io
    import tarfile
    datos = io.BytesIO()
    with tarfile.open(fileobj=datos, mode=modo) as tar:
        d = tarfile.TarInfo("contenido")
        d.type = tarfile.DIRTYPE
        tar.addfile(d)
        for nombre, contenido in ficheros.items():
            info = tarfile.TarInfo(nombre)
            info.size = len(contenido)
            tar.addfile(info, io.BytesIO(contenido))
    return datos.getvalue()


FOTO = b'{"epicas": {}, "esquema": "transparencia/v1/proyectos-github", "versiones": {}}\n'
GH = hashlib.sha256(FOTO).hexdigest()[:7]


def test_etiqueta_de_contenido_con_y_sin_foto():
    assert qa.lee_etiqueta_contenido("v0.7.0-docd32cf21", "v0.7.0") == {"doc": "d32cf21", "gh": None}
    assert qa.lee_etiqueta_contenido(f"v0.7.0-docd32cf21-gh{GH}", "v0.7.0") == {"doc": "d32cf21", "gh": GH}


def test_etiqueta_de_contenido_de_otra_version_o_mal_formada():
    for etiqueta in ("v0.6.0-docd32cf21", "v0.7.0-docd32cf2", "v0.7.0-docd32cf21-gh", "v0.7.0-docd32cf21-ghABCDEF0",
                     "v0.7.0-docd32cf21-gh1234567-x", "v0.7.0"):
        assert qa.lee_etiqueta_contenido(etiqueta, "v0.7.0") is None, etiqueta


def test_la_foto_sale_de_la_capa_del_contenido():
    ficheros = {"contenido/index.html": b"<!DOCTYPE html>", "contenido/proyectos-github.json": FOTO}
    assert qa.foto_de_capa(capa(ficheros)) == FOTO
    assert qa.foto_de_capa(capa(ficheros, "w")) == FOTO
    assert qa.foto_de_capa(capa({"./contenido/proyectos-github.json": FOTO})) == FOTO


def test_sin_foto_en_la_capa():
    assert qa.foto_de_capa(capa({"contenido/index.html": b"<!DOCTYPE html>"})) is None
    assert qa.foto_de_capa(capa({"otro/proyectos-github.json": FOTO})) is None


def test_la_foto_cuadra_con_la_etiqueta():
    assert qa.foto_cuadra(GH, FOTO)
    assert qa.foto_cuadra(None, None)
    assert not qa.foto_cuadra(GH, None)            # la etiqueta dice foto y la imagen no la lleva
    assert not qa.foto_cuadra(None, FOTO)          # la imagen lleva una foto que la etiqueta no dice
    assert not qa.foto_cuadra("0000000", FOTO)     # otra foto
