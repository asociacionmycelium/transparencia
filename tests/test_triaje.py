"""El triaje del backlog (`.claude/skills/revisar-backlog/scripts/triaje.py`) con épicas y flujo (D36).

No llama a `gh`: construye las issues como las devuelve `gh issue list --json`.
"""
import triaje


def issue(n, *etiquetas, padre=None, hijas=None, cuerpo="", comentarios=()):
    datos = {
        "number": n,
        "title": f"Issue {n}",
        "body": cuerpo,
        "labels": [{"name": e} for e in etiquetas],
        "comments": [{"body": c, "createdAt": "2026-12-01T00:00:00Z"} for c in comentarios],
        "createdAt": "2026-11-01T00:00:00Z",
        "updatedAt": "2026-11-01T00:00:00Z",
    }
    if padre is not None:
        numero, estado = padre if isinstance(padre, tuple) else (padre, "OPEN")
        datos["parent"] = {"number": numero, "state": estado, "title": f"Issue {numero}"}
    if hijas is not None:
        datos["subIssues"] = {
            "nodes": [{"number": h, "state": s} for h, s in hijas],
            "totalCount": len(hijas),
        }
    return datos


def test_la_epica_no_tiene_ficha_y_sale_en_su_bloque():
    texto = triaje.informe([
        issue(8, "prioridad-3", "épica", hijas=[(2, "OPEN"), (3, "CLOSED")]),
        issue(2, "prioridad-3", padre=8),
    ])
    assert "## #8" not in texto
    assert "# — Épicas: 1" in texto
    assert "- #8 — Issue 8 · prioridad-3 · hijas cerradas 1/2: abiertas #2" in texto
    assert "- prioridad-3: 1 (1 con trabajo" in texto


def test_las_hijas_van_juntas_bajo_su_epica():
    texto = triaje.informe([
        issue(8, "prioridad-3", "épica", hijas=[(2, "OPEN"), (5, "OPEN")]),
        issue(5, "prioridad-3", padre=8),
        issue(2, "prioridad-3", padre=8),
        issue(4, "prioridad-3"),
    ])
    # Primero la suelta, después la subcabecera de la épica y sus hijas en orden.
    suelta, cabecera = texto.index("## #4 "), texto.index("### De la épica #8")
    assert suelta < cabecera < texto.index("## #2 ") < texto.index("## #5 ")
    assert texto.count("### De la épica #8") == 1
    assert "- épica: #8" in texto


def test_avisos_de_epicas():
    texto = triaje.informe([
        issue(8, "prioridad-3", "épica", hijas=[(2, "CLOSED")]),
        issue(9, "prioridad-3", "épica", hijas=[(4, "OPEN")]),
        issue(4, "prioridad-1", padre=9),
        issue(10, "prioridad-2", "épica"),
        issue(6, "prioridad-3", padre=(7, "CLOSED")),
        issue(11, "prioridad-3", padre=12),
        issue(12, "prioridad-3"),
    ])
    assert "⚠ La épica #8 tiene todas sus hijas cerradas" in texto
    assert "⚠ #4 (prioridad-1) está por encima de su épica #9 (prioridad-3)" in texto
    assert "⚠ La épica #10 no tiene sub-issues" in texto
    assert "⚠ #6 sigue abierta y cuelga de la épica #7, que está cerrada" in texto
    assert "⚠ #11 cuelga de #12, que no lleva la etiqueta `épica`" in texto


def test_lo_que_lleva_el_flujo_no_es_candidato():
    texto = triaje.informe([
        issue(35, "flow:seguimiento", "flow:release-lista", cuerpo="- [ ] #23"),
        issue(23, "prioridad-3", "flow:confirmando"),
        issue(38, "prioridad-3"),
    ])
    assert "## #35" not in texto and "## #23" not in texto
    assert "⚠ Sin `prioridad-N`" not in texto
    assert "# — En el flujo: 2" in texto
    assert "- #35 — Issue 35 · flow:seguimiento, flow:release-lista" in texto
    assert "- #23 — Issue 23 · flow:confirmando · prioridad-3" in texto
    assert "- prioridad-3: 1 (1 con trabajo" in texto


def test_sin_prioridad_sigue_avisando_fuera_del_flujo():
    assert "⚠ Sin `prioridad-N`: #40" in triaje.informe([issue(40)])


def test_la_lista_de_hijas_de_una_epica_no_es_taponamiento():
    texto = triaje.informe([
        issue(8, "prioridad-3", "épica", cuerpo="Hijas: #2", hijas=[(2, "OPEN")]),
        issue(2, "prioridad-3", padre=8),
        issue(3, "prioridad-3", cuerpo="Depende de #4"),
        issue(4, "prioridad-3"),
    ])
    ficha_2 = texto[texto.index("## #2 "):texto.index("## #3 ")]
    assert "ref<-" not in ficha_2
    assert "- ref<- 1: #3" in texto


def test_una_cache_sin_relaciones_no_rompe():
    datos = issue(3, "prioridad-3")
    datos.pop("parent", None)
    datos.pop("subIssues", None)
    texto = triaje.informe([datos])
    assert "## #3 " in texto
    assert "- épica:" not in texto and "### De la épica" not in texto


def test_la_espera_sigue_funcionando_y_dice_su_epica():
    texto = triaje.informe([
        issue(8, "prioridad-3", "épica", hijas=[(4, "OPEN")]),
        issue(4, "prioridad-3", padre=8, comentarios=["Espera a la Junta: P-006"]),
    ])
    assert "### Esperan algo de fuera (1)" in texto
    assert "- #4 — Issue 4 (épica #8)" in texto
    assert "> Espera a la Junta: P-006" in texto
