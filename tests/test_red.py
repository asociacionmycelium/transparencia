"""Invariantes de la red de filamentos: brotes, ramas y determinismo."""
import hashlib
import re

import pytest

import genera

# La misma semilla que usa main() mientras no haya lotes.
SEMILLA = hashlib.sha256("Asociación Mycelium".encode()).hexdigest()


def test_cada_seta_tiene_su_brote():
    assert sorted(genera.BROTES) == sorted(x for x, _, _ in genera.SETAS)
    genera.red(SEMILLA, genera.BROTES, densa=False)


@pytest.mark.parametrize("x", [x for x, _, _ in genera.SETAS], ids=lambda x: f"x={x}")
def test_la_red_para_si_falta_un_brote(x):
    brotes = [b for b in genera.BROTES if b != x]
    with pytest.raises(SystemExit, match=rf"la seta de x={x} no tiene filamento"):
        genera.red(SEMILLA, brotes, densa=False)


@pytest.mark.parametrize("densa", [False, True], ids=["sin-lotes", "con-lotes"])
@pytest.mark.parametrize("semilla", [SEMILLA, "0", "1", "2", "abc"])
def test_ninguna_rama_empieza_antes_que_su_madre(semilla, densa):
    trazos = genera.filamentos(semilla, genera.BROTES, densa)
    ti = genera.tiempos(trazos)
    ramas = [n for n, (_, _, madre, _) in enumerate(trazos) if madre is not None]
    assert ramas, "la red no tiene ninguna rama: la comprobación no miraría nada"
    for n in ramas:
        llega = genera._llega(trazos, ti, n)
        assert ti[n][0] >= llega - 1e-9, (
            f"la rama {n} empieza en {ti[n][0]} y su madre llega a donde nace en {llega}")


def test_la_red_para_si_una_rama_se_adelanta(monkeypatch):
    original = genera.tiempos

    def adelantada(trazos):
        ti = original(trazos)
        n = next(n for n, (_, _, madre, _) in enumerate(trazos) if madre is not None)
        ti[n] = (ti[n][0] - 1, ti[n][1])
        return ti

    monkeypatch.setattr(genera, "tiempos", adelantada)
    with pytest.raises(SystemExit, match="empieza a crecer antes"):
        genera.red(SEMILLA, genera.BROTES, densa=False)


@pytest.mark.parametrize("densa", [False, True], ids=["sin-lotes", "con-lotes"])
def test_la_red_es_determinista(densa):
    assert genera.filamentos(SEMILLA, genera.BROTES, densa) == genera.filamentos(SEMILLA, genera.BROTES, densa)
    assert genera.red(SEMILLA, genera.BROTES, densa) == genera.red(SEMILLA, genera.BROTES, densa)
    # Con otra semilla sale otra red: la semilla se usa de verdad.
    assert genera.red("0", genera.BROTES, densa) != genera.red(SEMILLA, genera.BROTES, densa)


def test_cada_seta_tiene_su_hilo_en_la_franja_de_tierra():
    """El suelo que baja con la pantalla (#10) lleva el arranque de cada filamento."""
    svg = genera.setas()
    alto = genera.ALTO_SETAS + genera.FRANJA
    assert f'viewBox="0 0 {genera.ANCHO} {alto}"' in svg
    assert re.search(r'<rect x="-\d+" y="\d+" width="\d+" height="\d+"/>', svg)
    hilos = re.findall(r'<path class="hilo" d="M(\d+) (\d+)V(\d+)"/>', svg)
    assert sorted(int(x) for x, _, _ in hilos) == sorted(genera.BROTES)
    assert all((int(a), int(b)) == (genera.ALTO_SETAS, alto) for _, a, b in hilos)
