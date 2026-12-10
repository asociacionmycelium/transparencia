"""La página: con las mismas fuentes sale igual, nunca se escribe en el web/publico/ real, el contenido sale aparte de las plantillas (D38) y no promete el voto de cada cargo (D37)."""
import hashlib
import re
import subprocess

import pytest

import genera
from conftest import RAIZ, instantanea

MARCA = re.compile(r"<!--G:([\w-]+)-->(.*?)<!--/G:\1-->", re.S)


def test_con_las_mismas_fuentes_la_pagina_sale_igual(documentos, publico, contenido):
    genera.main()
    antes, antes_contenido = instantanea(publico), instantanea(contenido)
    genera.main()
    assert instantanea(publico) == antes
    assert instantanea(contenido) == antes_contenido
    # Leyó las fuentes de ejemplo, no las de ../documentos.
    html = (contenido / "index.html").read_text(encoding="utf-8")
    assert "Una frase de cabecera para las pruebas." in html
    assert "P-901" in html


def test_no_escribe_en_web_publico(documentos, publico):
    real = instantanea(RAIZ / "web" / "publico")
    genera.main()
    assert instantanea(RAIZ / "web" / "publico") == real


def test_privacidad_sale_de_documentos_y_cumple_la_csp(documentos, contenido):
    genera.main()
    html = (contenido / "privacidad.html").read_text(encoding="utf-8")
    assert "<h1>Privacidad de ejemplo</h1>" in html
    assert "Actualizada el 1 de enero de 2026." in html
    assert "<li>Un dato de ejemplo, que sigue en otra línea.</li>" in html
    assert [s for s in genera.SECCIONES_PRIVACIDAD if f"<h2>{s}</h2>" not in html] == []
    # main() ya la ha pasado por cumple_csp; aquí, lo que se ve desde fuera.
    assert "<script" not in html and "style=" not in html


def test_las_dos_paginas_llevan_el_mismo_pie_con_privacidad(documentos, contenido):
    genera.main()
    pies = []
    for nombre in ("index.html", "privacidad.html"):
        html = (contenido / nombre).read_text(encoding="utf-8")
        pies.append(html[html.index("<!--G:pie-->"):html.index("<!--/G:pie-->")])
    assert pies[0] == pies[1]
    assert '<a href="privacidad.html">Privacidad</a>' in pies[0]


def test_para_si_falta_una_seccion_de_privacidad(documentos, publico, contenido):
    ruta = documentos / "privacidad.md"
    ruta.write_text(ruta.read_text(encoding="utf-8").replace("## Cookies\n\nNinguna.\n\n", ""), encoding="utf-8")
    antes = instantanea(publico)
    with pytest.raises(SystemExit, match="las secciones de privacidad.md no son las que espera"):
        genera.main()
    assert instantanea(publico) == antes
    assert not contenido.exists()


def test_para_si_privacidad_no_esta_en_el_historial(documentos, publico):
    """Un privacidad.md que nunca se ha subido no se publica."""
    subprocess.run(["rm", "-rf", ".git"], cwd=documentos, check=True)
    for orden in (["git", "init", "-q"], ["git", "add", "-A", "--", ".", ":!privacidad.md"],
                  ["git", "-c", "commit.gpgsign=false", "commit", "-q", "-m", "Sin privacidad"]):
        subprocess.run(orden, cwd=documentos, check=True, capture_output=True)
    with pytest.raises(SystemExit, match="no está en el historial"):
        genera.main()


def test_para_si_la_pagina_promete_el_voto_de_cada_cargo(documentos, publico, contenido):
    """D37: si la plantilla vuelve a prometer el voto de cada cargo, el generador se para sin escribir nada (#51)."""
    ruta = publico / "index.html"
    html = ruta.read_text(encoding="utf-8")
    assert "<h2>Decisiones</h2>" in html
    ruta.write_text(html.replace("<h2>Decisiones</h2>", "<h2>Decisiones</h2>\n      <p>Cada acuerdo, con qué votó cada cargo y quién se apartó.</p>", 1), encoding="utf-8")
    antes = instantanea(publico)
    with pytest.raises(SystemExit, match="D37"):
        genera.main()
    assert instantanea(publico) == antes
    assert not contenido.exists()


def test_un_cambio_de_documentos_que_nombra_el_voto_de_cada_cargo_se_publica(documentos, contenido):
    """Lo que llega de documentos, en un bloque G, no lo mira el invariante: es el registro de la Junta (#51)."""
    subprocess.run(["git", "-c", "commit.gpgsign=false", "commit", "-q", "--allow-empty", "-m", "D37 no publica el voto de cada cargo"],
                   cwd=documentos, check=True, capture_output=True)
    genera.main()
    assert "D37 no publica el voto de cada cargo" in (contenido / "index.html").read_text(encoding="utf-8")


# ---------- Código y contenido por separado (D38, #54) ----------

def test_las_plantillas_quedan_con_las_marcas_vacias_y_el_contenido_sale_aparte(documentos, publico, contenido):
    genera.main()
    for nombre in ("index.html", "privacidad.html"):
        plantilla = (publico / nombre).read_text(encoding="utf-8")
        marcas = MARCA.findall(plantilla)
        assert marcas, nombre
        assert [m for m, c in marcas if c] == [], nombre
        assert "Llega cuando" not in plantilla, nombre
        pagina = (contenido / nombre).read_text(encoding="utf-8")
        rellenas = dict(MARCA.findall(pagina))
        for m, _ in marcas:
            assert m in rellenas, (nombre, m)
            assert rellenas[m], (nombre, m)
        # Fuera de las marcas, la página es la plantilla tal cual (también el <head>).
        sin_marcas = MARCA.sub(lambda x: f"<!--G:{x.group(1)}--><!--/G:{x.group(1)}-->", genera.LINEA_LLEGA.sub("", pagina))
        assert sin_marcas == plantilla, nombre
    assert "Una frase de cabecera para las pruebas." in (contenido / "index.html").read_text(encoding="utf-8")
    assert (contenido / "tarjeta.png").read_bytes()[:8] == genera.FIRMA_PNG


def test_no_escribe_la_tarjeta_en_publico(documentos, publico, contenido):
    (publico / "tarjeta.png").unlink(missing_ok=True)
    genera.main()
    assert not (publico / "tarjeta.png").exists()
    assert (contenido / "tarjeta.png").is_file()


def test_salida_escribe_en_otro_directorio(documentos, publico, contenido, tmp_path):
    otro = tmp_path / "otro" / "sitio"
    genera.main(["--salida", str(otro)])
    assert sorted(f.name for f in otro.iterdir()) == ["index.html", "privacidad.html", "tarjeta.png"]
    assert "Una frase de cabecera para las pruebas." in (otro / "index.html").read_text(encoding="utf-8")
    assert not contenido.exists()


def test_para_si_una_marca_de_la_plantilla_no_esta_en_la_pagina(documentos, publico, contenido, monkeypatch):
    """Invariante (#11): una marca que la página generada no lleva para el generador sin escribir nada."""
    monkeypatch.setattr(genera, "con_llega_cuando", lambda html: html.replace("<!--G:pie-->", "<!--pie-->", 1))
    antes = instantanea(publico)
    with pytest.raises(SystemExit, match="no está en la página generada"):
        genera.main()
    assert instantanea(publico) == antes
    assert not contenido.exists()


def test_para_si_una_marca_de_la_plantilla_no_queda_vacia(publico):
    with pytest.raises(SystemExit, match="tienen que quedar vacías"):
        genera.comprobar_plantilla("<!--G:pie-->algo<!--/G:pie-->", "<!--G:pie-->algo<!--/G:pie-->", publico / "index.html")


# ---------- Llega cuando (#53) ----------

SIN_DATOS = ("cuentas", "decisiones", "propuestas", "datos")
LINEA_LLEGA = r'\s*<h2>[^<]*</h2>\n      <!--G:llega--><p class="menor llega"><strong>Llega cuando:</strong> '


def secciones(contenido):
    """El cuerpo de cada <section> de la página generada, por su id."""
    html = (contenido / "index.html").read_text(encoding="utf-8")
    return dict(re.findall(r'<section id="([a-z-]+)">(.*?)</section>', html, re.S))


def test_llega_cuando_bajo_el_titulo_de_cada_seccion_sin_datos(documentos, contenido):
    genera.main()
    cuerpos = secciones(contenido)
    for id_ in SIN_DATOS:
        cuerpo = cuerpos[id_]
        assert cuerpo.count("Llega cuando:") == 1, id_
        assert re.match(LINEA_LLEGA, cuerpo), id_
        assert genera.LLEGA_CUANDO[id_][0] in cuerpo, id_
    for id_ in ("a-la-vista", "invitacion"):
        assert "Llega cuando:" not in cuerpos[id_], id_
    assert (contenido / "index.html").read_text(encoding="utf-8").count("Llega cuando:") == 4
    assert "Llega cuando" not in (contenido / "privacidad.html").read_text(encoding="utf-8")
    genera.main()
    assert (contenido / "index.html").read_text(encoding="utf-8").count("Llega cuando:") == 4


def test_llega_cuando_desaparece_cuando_la_seccion_tiene_datos(documentos, publico, contenido):
    ruta = publico / "index.html"
    html, n = re.subn(r'\n[ \t]*<div class="hueco" hidden><!--[^\n]*Issue #3\.[^\n]*</div>', "",
                      ruta.read_text(encoding="utf-8"))
    assert n == 1
    ruta.write_text(html, encoding="utf-8")
    genera.main()
    cuerpos = secciones(contenido)
    assert "Llega cuando:" not in cuerpos["datos"]
    for id_ in ("cuentas", "decisiones", "propuestas"):
        assert cuerpos[id_].count("Llega cuando:") == 1, id_


def test_llega_cuando_para_si_una_seccion_sin_datos_no_lo_dice(documentos, publico, contenido, monkeypatch):
    monkeypatch.setattr(genera, "LLEGA_CUANDO", {k: v for k, v in genera.LLEGA_CUANDO.items() if k != "propuestas"})
    antes = instantanea(publico)
    with pytest.raises(SystemExit, match="no dice cuándo llegan"):
        genera.main()
    assert instantanea(publico) == antes
    assert not contenido.exists()


def test_llega_cuando_para_si_habla_de_una_seccion_que_no_esta(documentos, publico, contenido, monkeypatch):
    monkeypatch.setitem(genera.LLEGA_CUANDO, "no-existe", ("algo", ["#2"]))
    antes = instantanea(publico)
    with pytest.raises(SystemExit, match="no está en la página"):
        genera.main()
    assert instantanea(publico) == antes
    assert not contenido.exists()


def test_llega_cuando_enlaza_cada_referencia():
    assert 'href="https://github.com/asociacionmycelium/transparencia/blob/main/docs/01-vision-y-decisiones.md"' in genera.referencia("D25")
    assert 'href="https://github.com/asociacionmycelium/transparencia/issues/5"' in genera.referencia("#5")
    assert 'href="https://github.com/asociacionmycelium/votaciones/issues/7"' in genera.referencia("votaciones#7")
    with pytest.raises(SystemExit):
        genera.referencia("D-25")
    decisiones = (RAIZ / "docs" / "01-vision-y-decisiones.md").read_text(encoding="utf-8")
    for _, refs in genera.LLEGA_CUANDO.values():
        for ref in refs:
            if re.fullmatch(r"D\d+", ref):
                assert f"| {ref} |" in decisiones, ref


def test_llega_cuando_no_promete_fechas():
    for id_, (texto, _) in genera.LLEGA_CUANDO.items():
        assert not re.search(r"\d", texto), id_
        assert not any(mes in texto.lower() for mes in genera.MESES), id_
        assert texto[:1].islower(), id_
        assert not texto.endswith("."), id_


# El noindex se queda hasta que la Junta vea el texto de privacidad (D33, P-012). Cuando lo
# decida y se quite de las plantillas, este test se quita en el mismo commit (#59).
NOINDEX = '<meta name="robots" content="noindex">'


@pytest.mark.parametrize("nombre", ["index.html", "privacidad.html"])
def test_las_plantillas_llevan_el_noindex(nombre):
    assert NOINDEX in (RAIZ / "web" / "publico" / nombre).read_text(encoding="utf-8"), nombre


def test_las_paginas_generadas_llevan_el_noindex(documentos, contenido):
    genera.main()
    for nombre in ("index.html", "privacidad.html"):
        assert NOINDEX in (contenido / nombre).read_text(encoding="utf-8"), nombre


def test_la_direccion_de_la_tarjeta_cambia_con_sus_pixeles(documentos, contenido):
    """og:image lleva ?v= con la huella de los píxeles: una tarjeta nueva tiene una dirección
    nueva, y las redes no se quedan con la vieja en caché."""
    genera.main()
    html = (contenido / "index.html").read_text(encoding="utf-8")
    m = re.search(r'<meta property="og:image" content="([^"]+)">', html)
    assert m, "sin og:image"
    crudo = genera.crudo_png(contenido / "tarjeta.png")
    assert m.group(1) == f"{genera.URL}tarjeta.png?v={genera.version_tarjeta(crudo)}"
    assert genera.version_tarjeta(crudo) != genera.version_tarjeta(crudo + b"\x00")


# ---------- Huellas en la dirección (#71) ----------

FUENTE_CON_HUELLA = re.compile(r'url\("fuentes/([^"?]+)\?v=([0-9a-f]+)"\)')
URL_CSS = re.compile(r"url\(\s*['\"]?([^'\")]*)")
LINK_HREF = re.compile(r'<link [^>]*href="([^"]+)"')
PRECARGA_HREF = re.compile(r'<link rel="preload" href="([^"]+)"')
ITALICA = "atkinson-hyperlegible-next-latin-wght-italic.woff2"
RECURSIVE = "recursive-casual-latin-wght-normal.woff2"


def huella_de(ruta):
    """La huella de un fichero, calculada aquí y no con genera.huella."""
    return hashlib.sha256(ruta.read_bytes()).hexdigest()[:12]


def direcciones_de_fuentes(publico):
    """Cada fuente que pide estilo.css, con su dirección entera (fuentes/X?v=H)."""
    css = (publico / "estilo.css").read_text(encoding="utf-8")
    return {nombre: f"fuentes/{nombre}?v={v}" for nombre, v in FUENTE_CON_HUELLA.findall(css)}


def test_huella_de_cada_direccion_es_la_del_fichero_que_se_sirve(documentos, publico, contenido):
    genera.main()
    css = (publico / "estilo.css").read_text(encoding="utf-8")
    fuentes = FUENTE_CON_HUELLA.findall(css)
    assert fuentes, "estilo.css no pide ninguna fuente"
    for nombre, v in fuentes:
        assert v == huella_de(publico / "fuentes" / nombre), nombre
    sin_huella = [u for u in URL_CSS.findall(css) if u.strip().startswith("fuentes/") and "?v=" not in u]
    assert sin_huella == []
    estilo = f'<link rel="stylesheet" href="estilo.css?v={huella_de(publico / "estilo.css")}">'
    for nombre in ("index.html", "privacidad.html"):
        html = (contenido / nombre).read_text(encoding="utf-8")
        assert estilo in html, nombre
        precargas = PRECARGA_HREF.findall(html)
        assert len(precargas) == 2, (nombre, precargas)
        for href in precargas:
            assert f'url("{href}")' in css, (nombre, href)
        for href in LINK_HREF.findall(html):
            if href.startswith(("estilo.css", "fuentes/")):
                assert "?v=" in href, (nombre, href)


def test_huella_cambia_cuando_cambia_una_fuente(documentos, publico, contenido):
    genera.main()
    antes = direcciones_de_fuentes(publico)
    html_antes = (contenido / "index.html").read_text(encoding="utf-8")
    estilo_antes = re.search(r'href="(estilo\.css\?v=[0-9a-f]+)"', html_antes).group(1)
    assert antes[RECURSIVE] in PRECARGA_HREF.findall(html_antes)
    ruta = publico / "fuentes" / RECURSIVE
    ruta.write_bytes(ruta.read_bytes() + b"\x00")
    genera.main()
    despues = direcciones_de_fuentes(publico)
    html_despues = (contenido / "index.html").read_text(encoding="utf-8")
    estilo_despues = re.search(r'href="(estilo\.css\?v=[0-9a-f]+)"', html_despues).group(1)
    assert despues[RECURSIVE] != antes[RECURSIVE]
    assert despues[RECURSIVE] in PRECARGA_HREF.findall(html_despues)
    assert antes[RECURSIVE] not in PRECARGA_HREF.findall(html_despues)
    assert estilo_despues != estilo_antes
    assert despues[ITALICA] == antes[ITALICA]


def para_sin_escribir(publico, contenido, match):
    antes = instantanea(publico)
    with pytest.raises(SystemExit, match=match):
        genera.main()
    assert instantanea(publico) == antes
    assert not contenido.exists()


def test_huella_para_si_el_estilo_pide_una_fuente_que_no_esta(documentos, publico, contenido):
    ruta = publico / "estilo.css"
    css = ruta.read_text(encoding="utf-8")
    assert f"fuentes/{ITALICA}" in css
    ruta.write_text(css.replace(f"fuentes/{ITALICA}", "fuentes/no-esta.woff2", 1), encoding="utf-8")
    para_sin_escribir(publico, contenido, "no está en publico/fuentes")


def test_huella_para_si_una_fuente_se_pide_sin_comillas(documentos, publico, contenido):
    ruta = publico / "estilo.css"
    # Con o sin la huella que ya le haya puesto una pasada anterior del generador.
    css, n = re.subn(rf'url\("fuentes/{re.escape(ITALICA)}(?:\?v=[0-9a-f]*)?"\)', f"url(fuentes/{ITALICA})",
                     ruta.read_text(encoding="utf-8"), count=1)
    assert n == 1
    ruta.write_text(css, encoding="utf-8")
    para_sin_escribir(publico, contenido, "se quedaría sin huella")


def test_huella_para_si_se_precarga_una_fuente_que_el_estilo_no_pide(documentos, publico, contenido, monkeypatch):
    monkeypatch.setattr(genera, "PRECARGA", (*genera.PRECARGA, "no-esta.woff2"))
    para_sin_escribir(publico, contenido, "no la pide")
