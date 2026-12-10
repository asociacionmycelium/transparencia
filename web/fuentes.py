# SPDX-License-Identifier: AGPL-3.0-or-later
"""Genera las fuentes de la marca en publico/fuentes/ (#49, D39).

La principal es Recursive en su modo Casual (CASL 1), y las huellas van en su
monoespaciada casual. Recursive es de Arrow Type, con licencia SIL OFL 1.1
(publico/fuentes/LICENSE-recursive.txt). Fontsource no la ofrece con el eje
Casual fijado, así que se recorta aquí: se fijan los ejes, se deja el peso
variable de la principal y se queda el subconjunto latino, el mismo que usa
Fontsource para Atkinson Hyperlegible Next.

Es una herramienta para cuando cambien las fuentes, no parte de la página:
genera.py no la usa y la imagen no la lleva. Necesita fontTools y brotli
(pip install fonttools brotli). La fuente de origen, fijada por commit:

  https://github.com/google/fonts/raw/3f9e79e3200d8a22a785491f8eca87fc0af073a8/ofl/recursive/Recursive%5BCASL,CRSV,MONO,slnt,wght%5D.ttf

  python3 web/fuentes.py <ruta a Recursive[CASL,CRSV,MONO,slnt,wght].ttf>

/fuentes/* se sirve con caché inmutable de un año (cabeceras), pero cada
dirección lleva la huella del fichero, que pone genera.py (#71): una fuente
recortada de nuevo se pide de nuevo aunque conserve el nombre.
"""
import sys
from pathlib import Path

from fontTools import subset
from fontTools.ttLib import TTFont
from fontTools.varLib import instancer

SALIDA = Path(__file__).resolve().parent / "publico" / "fuentes"
LATIN = ("U+0000-00FF,U+0131,U+0152-0153,U+02BB-02BC,U+02C6,U+02DA,U+02DC,U+0304,U+0308,"
         "U+0329,U+2000-206F,U+20AC,U+2122,U+2191,U+2193,U+2212,U+2215,U+FEFF,U+FFFD")
FUENTES = {
    # La principal: nombre, títulos. Pesos 400 a 800.
    "recursive-casual-latin-wght-normal.woff2": {"CASL": 1, "MONO": 0, "slnt": 0, "CRSV": 0.5, "wght": (400, 800)},
    # Las huellas de los commits.
    "recursive-mono-casual-latin-400-normal.woff2": {"CASL": 1, "MONO": 1, "slnt": 0, "CRSV": 0.5, "wght": 400},
}
SIGNOS = "áéíóúÁÉÍÓÚñÑüÜ¿¡«»€"


def recorta(origen, ejes, destino):
    fuente = TTFont(origen)
    # Primero el subconjunto y después los ejes: al revés, el instanciador deja
    # variaciones de glifos que el subconjunto ya no encuentra.
    opciones = subset.Options()
    opciones.layout_features = ["*"]
    opciones.name_IDs = ["*"]
    opciones.notdef_outline = True
    s = subset.Subsetter(opciones)
    s.populate(unicodes=subset.parse_unicodes(LATIN))
    s.subset(fuente)
    fuente = instancer.instantiateVariableFont(fuente, ejes)
    falta = [c for c in SIGNOS if ord(c) not in fuente.getBestCmap()]
    if falta:
        sys.exit(f"{destino.name}: faltan {''.join(falta)}")
    fuente.flavor = "woff2"
    fuente.save(destino)
    print(f"{destino.name}: {destino.stat().st_size // 1024} KB")


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    for nombre, ejes in FUENTES.items():
        recorta(sys.argv[1], ejes, SALIDA / nombre)


if __name__ == "__main__":
    main()
