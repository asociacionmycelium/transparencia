"""La página: con las mismas fuentes sale igual, nunca se escribe en el web/publico/ real y no promete el voto de cada cargo (D37)."""
import subprocess

import pytest

import genera
from conftest import RAIZ, instantanea


def test_con_las_mismas_fuentes_la_pagina_sale_igual(documentos, publico):
    genera.main()
    antes = instantanea(publico)
    genera.main()
    assert instantanea(publico) == antes
    # Leyó las fuentes de ejemplo, no las de ../documentos.
    html = (publico / "index.html").read_text(encoding="utf-8")
    assert "Una frase de cabecera para las pruebas." in html
    assert "P-901" in html


def test_no_escribe_en_web_publico(documentos, publico):
    real = instantanea(RAIZ / "web" / "publico")
    genera.main()
    assert instantanea(RAIZ / "web" / "publico") == real


def test_privacidad_sale_de_documentos_y_cumple_la_csp(documentos, publico):
    genera.main()
    html = (publico / "privacidad.html").read_text(encoding="utf-8")
    assert "<h1>Privacidad de ejemplo</h1>" in html
    assert "Actualizada el 1 de enero de 2026." in html
    assert "<li>Un dato de ejemplo, que sigue en otra línea.</li>" in html
    assert [s for s in genera.SECCIONES_PRIVACIDAD if f"<h2>{s}</h2>" not in html] == []
    # main() ya la ha pasado por cumple_csp; aquí, lo que se ve desde fuera.
    assert "<script" not in html and "style=" not in html


def test_las_dos_paginas_llevan_el_mismo_pie_con_privacidad(documentos, publico):
    genera.main()
    pies = []
    for nombre in ("index.html", "privacidad.html"):
        html = (publico / nombre).read_text(encoding="utf-8")
        pies.append(html[html.index("<!--G:pie-->"):html.index("<!--/G:pie-->")])
    assert pies[0] == pies[1]
    assert '<a href="privacidad.html">Privacidad</a>' in pies[0]


def test_para_si_falta_una_seccion_de_privacidad(documentos, publico):
    ruta = documentos / "privacidad.md"
    ruta.write_text(ruta.read_text(encoding="utf-8").replace("## Cookies\n\nNinguna.\n\n", ""), encoding="utf-8")
    antes = instantanea(publico)
    with pytest.raises(SystemExit, match="las secciones de privacidad.md no son las que espera"):
        genera.main()
    assert instantanea(publico) == antes


def test_para_si_privacidad_no_esta_en_el_historial(documentos, publico):
    """Un privacidad.md que nunca se ha subido no se publica."""
    subprocess.run(["rm", "-rf", ".git"], cwd=documentos, check=True)
    for orden in (["git", "init", "-q"], ["git", "add", "-A", "--", ".", ":!privacidad.md"],
                  ["git", "-c", "commit.gpgsign=false", "commit", "-q", "-m", "Sin privacidad"]):
        subprocess.run(orden, cwd=documentos, check=True, capture_output=True)
    with pytest.raises(SystemExit, match="no está en el historial"):
        genera.main()


def test_para_si_la_pagina_promete_el_voto_de_cada_cargo(documentos, publico):
    """D37: si la plantilla vuelve a prometer el voto de cada cargo, el generador se para sin escribir nada (#51)."""
    ruta = publico / "index.html"
    html = ruta.read_text(encoding="utf-8")
    assert "<h2>Decisiones</h2>" in html
    ruta.write_text(html.replace("<h2>Decisiones</h2>", "<h2>Decisiones</h2>\n      <p>Cada acuerdo, con qué votó cada cargo y quién se apartó.</p>", 1), encoding="utf-8")
    antes = instantanea(publico)
    with pytest.raises(SystemExit, match="D37"):
        genera.main()
    assert instantanea(publico) == antes


def test_un_cambio_de_documentos_que_nombra_el_voto_de_cada_cargo_se_publica(documentos, publico):
    """Lo que llega de documentos, en un bloque G, no lo mira el invariante: es el registro de la Junta (#51)."""
    subprocess.run(["git", "-c", "commit.gpgsign=false", "commit", "-q", "--allow-empty", "-m", "D37 no publica el voto de cada cargo"],
                   cwd=documentos, check=True, capture_output=True)
    genera.main()
    assert "D37 no publica el voto de cada cargo" in (publico / "index.html").read_text(encoding="utf-8")
