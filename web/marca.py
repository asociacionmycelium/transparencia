# SPDX-License-Identifier: AGPL-3.0-or-later
"""Dibuja la marca y la guarda en marca.json (#48, D39).

La marca es «Asociación» pequeña y, debajo, «Mycelium» en Recursive Casual. La
«y» cruza el suelo (la línea de base) y su asta sigue bajo tierra como una hifa
que adelgaza y echa ramas, el mismo gesto que la página.

genera.py lee marca.json para dibujar la tarjeta al compartir. Por eso aquí todo
sale ya aplanado en polígonos: genera.py no depende de fontTools ni sabe de
curvas cúbicas. Las coordenadas van en unidades de la fuente (1000 por em), con
la x hacia la derecha, la y hacia abajo y la línea de base en y = 0.

Es una herramienta para cuando cambie la marca, como fuentes.py: necesita
fontTools y la misma fuente de origen, fijada por commit (ver fuentes.py).

  python3 web/marca.py <ruta a Recursive[CASL,CRSV,MONO,slnt,wght].ttf>

Es una primera iteración: se revisa cuando haya logotipo (D39).
"""
import json
import math
import sys
from pathlib import Path

from fontTools.pens.basePen import BasePen
from fontTools.ttLib import TTFont
from fontTools.varLib import instancer

SALIDA = Path(__file__).resolve().parent / "marca.json"
EJES = {"CASL": 1, "MONO": 0, "slnt": 0, "CRSV": 0.5}
NOMBRE, PESO = "Mycelium", 750
ENCIMA, PESO_ENCIMA, ESCALA_ENCIMA, ALTURA_ENCIMA = "Asociación", 560, 0.34, 0.86


class Plano(BasePen):
    """Aplana los contornos de un glifo en polígonos."""

    def __init__(self, glifos):
        super().__init__(glifos)
        self.contornos, self.actual = [], None

    def _moveTo(self, p):
        self.actual = [p]
        self.contornos.append(self.actual)

    def _lineTo(self, p):
        self.actual.append(p)

    def _curveToOne(self, a, b, c):
        self.actual.extend(cubica(self.actual[-1], a, b, c, 16)[1:])

    def _qCurveToOne(self, a, b):
        p0 = self.actual[-1]
        for i in range(1, 9):
            t = i / 8
            self.actual.append(((1 - t) ** 2 * p0[0] + 2 * (1 - t) * t * a[0] + t * t * b[0],
                                (1 - t) ** 2 * p0[1] + 2 * (1 - t) * t * a[1] + t * t * b[1]))


def cubica(p0, c1, c2, p1, n=24):
    out = []
    for i in range(n + 1):
        t = i / n
        u = 1 - t
        out.append((u ** 3 * p0[0] + 3 * u * u * t * c1[0] + 3 * u * t * t * c2[0] + t ** 3 * p1[0],
                    u ** 3 * p0[1] + 3 * u * u * t * c1[1] + 3 * u * t * t * c2[1] + t ** 3 * p1[1]))
    return out


def cortes(glifos, nombre, y):
    """Las x donde el contorno del glifo cruza la horizontal y (en coordenadas de la fuente)."""
    pl = Plano(glifos)
    glifos[nombre].draw(pl)
    xs = []
    for c in pl.contornos:
        for (x0, y0), (x1, y1) in zip(c, c[1:] + c[:1]):
            if (y0 - y) * (y1 - y) < 0:
                xs.append(x0 + (y - y0) * (x1 - x0) / (y1 - y0))
    return sorted(xs)


def letras(fuente, texto, x0=0.0, escala=1.0, base=0.0):
    """Los contornos de cada letra, con la y hacia abajo, y dónde cae cada una."""
    glifos, cmap = fuente.getGlyphSet(), fuente.getBestCmap()
    x, salida, donde = x0, [], []
    for ch in texto:
        g = cmap[ord(ch)]
        pl = Plano(glifos)
        glifos[g].draw(pl)
        salida.append([[(x + escala * px, base - escala * py) for px, py in c] for c in pl.contornos])
        donde.append((x, g))
        x += glifos[g].width * escala
    return salida, x, donde


def trazo(puntos, w0, w1, mantiene=0.0):
    """Un trazo que adelgaza de w0 a w1 (mantiene w0 hasta «mantiene»), con la punta redonda."""
    largo = [0.0]
    for a, b in zip(puntos, puntos[1:]):
        largo.append(largo[-1] + math.dist(a, b))
    izq, der = [], []
    for i, p in enumerate(puntos):
        a, b = puntos[max(i - 1, 0)], puntos[min(i + 1, len(puntos) - 1)]
        dx, dy = b[0] - a[0], b[1] - a[1]
        n = math.hypot(dx, dy) or 1
        nx, ny = -dy / n, dx / n
        t = max(0.0, largo[i] - mantiene) / (largo[-1] - mantiene)
        w = (w0 + (w1 - w0) * t ** 0.8) / 2
        izq.append((p[0] + nx * w, p[1] + ny * w))
        der.append((p[0] - nx * w, p[1] - ny * w))
    # La punta: media vuelta de un extremo al otro.
    (fx, fy), (ex, ey) = puntos[-1], izq[-1]
    a0 = math.atan2(ey - fy, ex - fx)
    punta = [(fx + w1 / 2 * math.cos(a0 - math.pi * k / 8), fy + w1 / 2 * math.sin(a0 - math.pi * k / 8))
             for k in range(1, 8)]
    return izq + punta + der[::-1]


def hifa(glifos, gy, xy, u):
    """La hifa, saliendo del corte de la «y» con el suelo.

    Un collar encaja con el corte: arriba es el corte exacto del asta, y cada borde
    sale con la pendiente del borde de la letra (no son paralelos) hasta fundirse
    con el trazo, que sigue la dirección del asta y luego baja y se ramifica."""
    def borde(y):
        c = cortes(glifos, gy, y)
        return c[0], c[-1]
    xL0, xR0 = borde(0)
    xL1, xR1 = borde(5)
    dL, dR = (xL0 - xL1) / 5, (xR0 - xR1) / 5             # x por unidad hacia abajo
    c0 = (xy + (xL0 + xR0) / 2, 0.0)
    th = math.atan(-(dL + dR) / 2)                         # ángulo del asta con la vertical
    d = (-math.sin(th), math.cos(th))
    n = (math.cos(th), math.sin(th))
    w = (xR0 - xL0) * math.cos(th)                         # el grosor del corte, perpendicular

    def at(p, k):
        return (p[0] + d[0] * k, p[1] + d[1] * k)

    def tan(dx):
        m = math.hypot(dx, 1)
        return (dx / m, 1 / m)
    s = 0.16 * u                                           # donde el collar se funde con el trazo
    L = (c0[0] - n[0] * w / 2 + d[0] * s, c0[1] - n[1] * w / 2 + d[1] * s)
    R = (c0[0] + n[0] * w / 2 + d[0] * s, c0[1] + n[1] * w / 2 + d[1] * s)
    A, B = (xy + xL0, 0.0), (xy + xR0, 0.0)
    k = s * 0.38
    tA, tB = tan(dL), tan(dR)
    collar = (cubica(A, (A[0] + tA[0] * k, A[1] + tA[1] * k), (L[0] - d[0] * k, L[1] - d[1] * k), L, 16)
              + cubica(R, (R[0] - d[0] * k, R[1] - d[1] * k), (B[0] + tB[0] * k, B[1] + tB[1] * k), B, 16))

    x, y = c0

    def P(a, b):
        return (x + a * u, y + b * u)
    E = at(c0, 0.22 * u)
    tronco = (cubica(at(c0, -0.05 * u), at(c0, 0.03 * u), at(c0, 0.13 * u), E)
              + cubica(E, at(E, 0.10 * u), P(-0.17, 0.30), P(-0.17, 0.42))[1:]
              + cubica(P(-0.17, 0.42), P(-0.17, 0.54), P(-0.08, 0.64), P(-0.09, 0.80))[1:]
              + cubica(P(-0.09, 0.80), P(-0.10, 0.92), P(-0.04, 1.0), P(-0.02, 1.08))[1:])
    a = (cubica(P(-0.17, 0.44), P(-0.06, 0.46), P(0.08, 0.44), P(0.20, 0.55))
         + cubica(P(0.20, 0.55), P(0.27, 0.62), P(0.36, 0.62), P(0.46, 0.60))[1:])
    a2 = cubica(P(0.195, 0.545), P(0.23, 0.65), P(0.17, 0.73), P(0.20, 0.84))
    b = cubica(P(-0.10, 0.68), P(-0.19, 0.72), P(-0.30, 0.78), P(-0.38, 0.92))
    b2 = cubica(P(-0.245, 0.76), P(-0.29, 0.74), P(-0.36, 0.73), P(-0.43, 0.76))
    return [collar,
            trazo(tronco, w, w * 0.2, mantiene=0.24 * u),
            trazo(a, w * 0.45, w * 0.12),
            trazo(a2, w * 0.27, w * 0.1),
            trazo(b, w * 0.4, w * 0.12),
            trazo(b2, w * 0.22, w * 0.09)]


def redondea(contorno):
    """En enteros: en la tarjeta, una unidad es una décima de píxel."""
    salida = []
    for x, y in contorno:
        p = [round(x), round(y)]
        if not salida or p != salida[-1]:
            salida.append(p)
    return salida


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    fuente = instancer.instantiateVariableFont(TTFont(sys.argv[1]), dict(EJES, wght=PESO))
    u = fuente["head"].unitsPerEm
    nombre, ancho, donde = letras(fuente, NOMBRE)
    xy, gy = donde[NOMBRE.index("y")]
    ramas = hifa(fuente.getGlyphSet(), gy, xy, u)
    fina = instancer.instantiateVariableFont(TTFont(sys.argv[1]), dict(EJES, wght=PESO_ENCIMA))
    encima, _, _ = letras(fina, ENCIMA, x0=0.03 * u, escala=ESCALA_ENCIMA, base=-ALTURA_ENCIMA * u)
    marca = {
        "nota": "La genera web/marca.py; no se edita a mano. Unidades de la fuente, y hacia abajo, base en 0.",
        "upm": u,
        "ancho": round(ancho, 1),
        "letras": [[redondea(c) for c in letra] for letra in encima + nombre],
        "hifa": [redondea(c) for c in ramas],
    }
    SALIDA.write_text(json.dumps(marca, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    print(f"{SALIDA.name}: {SALIDA.stat().st_size // 1024} KB")


if __name__ == "__main__":
    main()
