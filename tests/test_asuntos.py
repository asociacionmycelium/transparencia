"""Asuntos de la Junta: agrupados por estado, con su cuenta y su dirección (#52)."""
import re

import pytest

import genera
from conftest import instantanea

CABECERA = "| Id | Asunto | Tipo | Origen | Estado |\n|---|---|---|---|---|\n"

FILAS = [
    ("P-101", "Aprobar el calendario de reuniones del año.", "en orden del día"),
    ("P-102", "Revisar la guía para quien quiera contribuir.", "pendiente (antes de la primera contribución externa)"),
    ("P-103", "Elegir dónde se guardan las copias de seguridad.", "en orden del día"),
    ("P-104", "Estudiar si conviene abrir un foro propio.", "en estudio"),
    ("P-105", "Pedir el número de identificación fiscal.", "aplazado (tras la inscripción)"),
    ("P-106", "Ordenar el archivo de documentos antiguos.", "pendiente"),
]


def escribe_pendientes(documentos, filas=FILAS):
    """Sobrescribe junta/pendientes.md de la copia temporal con la tabla de asuntos dada."""
    texto = "# Pendientes de la Junta\n\n" + CABECERA + "".join(
        f"| {id_} | {asunto} | Acuerdo | Ejemplo | {estado} |\n" for id_, asunto, estado in filas)
    (documentos / "junta" / "pendientes.md").write_text(texto, encoding="utf-8")


def fila(html, id_):
    """La fila <tr> del asunto con ese id."""
    direccion = id_.lower()
    return re.search(rf'<tr id="{direccion}">.*?</tr>', html, re.S).group(0)


def test_agrupa_por_estado_en_orden_de_aparicion_con_su_cuenta(documentos):
    escribe_pendientes(documentos)
    html = genera.asuntos()
    assert re.findall(r"<summary>([^<]*)</summary>", html) == [
        "En orden del día (2)", "Pendiente (2)", "En estudio (1)", "Aplazado (1)"]


def test_solo_en_orden_del_dia_sale_abierto(documentos):
    escribe_pendientes(documentos)
    html = genera.asuntos()
    abiertos = re.findall(r'<details class="asuntos-grupo" open>\s*<summary>([^<]*)</summary>', html)
    assert abiertos == ["En orden del día (2)"]
    assert html.count(" open>") == 1
    assert re.search(r'<details class="asuntos-grupo">\s*<summary>En estudio \(1\)</summary>', html)


def test_un_estado_nuevo_crea_su_grupo(documentos):
    escribe_pendientes(documentos)
    html = genera.asuntos()
    bloques = html.split("</details>")
    con_p104 = [b for b in bloques if '<tr id="p-104">' in b]
    assert len(con_p104) == 1
    assert "<summary>En estudio (1)</summary>" in con_p104[0]


def test_sin_columna_estado_y_con_matiz(documentos):
    escribe_pendientes(documentos)
    html = genera.asuntos()
    assert ">Estado</th>" not in html
    assert "<small>Antes de la primera contribución externa</small>" in fila(html, "P-102")
    assert "<small>" not in fila(html, "P-106")


def test_cada_asunto_tiene_su_direccion(documentos):
    escribe_pendientes(documentos)
    html = genera.asuntos()
    for id_, _, _ in FILAS:
        direccion = id_.lower()
        assert f'<tr id="{direccion}">' in html
        assert f'<a href="#{direccion}">{id_}</a>' in html
    ids = re.findall(r'<tr id="([^"]+)"', html)
    assert len(ids) == len(set(ids)) == len(FILAS)


@pytest.mark.parametrize("filas, mensaje", [
    (FILAS + [("P-101", "Otra vez el calendario.", "pendiente")], "sale dos veces"),
    (FILAS + [("X-1", "Un asunto con un id raro.", "pendiente")], "no es P-NNN"),
    (FILAS + [("P-107", "Un asunto sin estado.", "")], "no tiene estado"),
    (FILAS + [("P-107", "Un asunto con el estado entre paréntesis.", "(tras la inscripción)")], "P-107 de pendientes.md no tiene estado, solo un paréntesis"),
], ids=["id-repetido", "id-mal-formado", "estado-vacio", "estado-solo-parentesis"])
def test_para_sin_escribir_nada(documentos, publico, contenido, filas, mensaje):
    escribe_pendientes(documentos, filas)
    antes = instantanea(publico)
    with pytest.raises(SystemExit, match=mensaje):
        genera.main()
    assert instantanea(publico) == antes
    assert not contenido.exists()


def test_la_pagina_sale_con_los_grupos(documentos, contenido):
    escribe_pendientes(documentos)
    genera.main()
    html = (contenido / "index.html").read_text(encoding="utf-8")
    bloque = html[html.index("<!--G:asuntos-->"):html.index("<!--/G:asuntos-->")]
    assert '<details class="asuntos-grupo"' in bloque
    assert "<script" not in html
    assert "<tbody>\n<!--G:asuntos-->" not in html
    assert "<tbody><!--G:asuntos-->" not in html
