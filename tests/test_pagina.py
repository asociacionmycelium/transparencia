"""La página: con las mismas fuentes sale igual, y nunca se escribe en el web/publico/ real."""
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
