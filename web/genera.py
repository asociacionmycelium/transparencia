#!/usr/bin/env python3
"""Escribe el contenido de la página con lo que existe de verdad hoy.

Todo lo que hay entre <!--G:nombre--> y <!--/G:nombre--> lo escribe este
guion a partir de las fuentes reales, nunca a mano:

  manifiesto, a-la-vista, invitacion   documentos/manifiesto.md
  cambios                              git log de documentos (sin autor)
  asuntos                              documentos/junta/pendientes.md
  proyectos                            documentos/datos/proyectos.json y la foto de --github (D48, #86)
  red, setas (y el final de publico/estilo.css)   la red de filamentos (sin lotes todavía)
  tarjeta (y tarjeta.png)               publico/estilo.css, las setas, la red y marca.json
  recursos (en las dos páginas)         publico/estilo.css y publico/fuentes/: la huella de cada uno en su dirección (#71)
  privacidad (en privacidad.html)       documentos/privacidad.md (#26)
  pie (en las dos páginas)              PIE, aquí
  llega (en cada sección sin datos (al final en Proyectos, junto a su hueco))     LLEGA_CUANDO, aquí (#53)

Código y contenido van por separado (D38, #54). El contenido (index.html y
privacidad.html rellenos, y tarjeta.png) va a web/contenido/, que no se versiona,
o al directorio de --salida; se publica aparte. En web/publico/ queda el código:
las plantillas publico/index.html y publico/privacidad.html, que este guion deja
con todas las marcas vacías (<!--G:x--><!--/G:x-->), y el tramo /*G:red*/ de
publico/estilo.css, que solo depende de este guion y se sigue escribiendo allí.
Así web/publico/ no cambia cuando cambia documentos.

Los únicos datos escritos aquí son ESTADO (constitución e inscripción) y LLEGA_CUANDO (qué falta en cada sección sin datos y dónde consta), porque no tienen otra fuente. La maqueta de demo/ es la guía de diseño y no se toca: lo
que aquí falta (cuentas, acuerdos, propuestas, datos) está allí con datos de
ejemplo, y llega a esta página cuando haya datos de verdad (issues #2 a #5).

Las firmas de documentos se comprueban contra las claves de web/firmantes, pero
este guion no se para si una firma no es buena: solo marca cada cambio de la
tabla como «Verificada» o «No comprobada». El squash de un pull request lo firma
GitHub: sale «Verificada» si los commits de ese pull request están firmados y el
contenido es el mismo (web/firmas.py). Para mirarlo hace falta red; si no la hay, el
guion se para, porque la página diría «No comprobada» de un cambio bien firmado. La puerta que no deja publicar nada si
un cambio que la página usa o enseña no está firmado es puerta() en
web/contenido.py (D38, #54).

La sección «Proyectos» (D48) lee la ficha de documentos/datos/proyectos.json y, con --github, la foto de los datos públicos de GitHub que escribe web/contenido.py foto (#81), y las comprueba con el contrato de docs/proyectos (web/proyectos.py). El guion se para si una de las dos no cumple el contrato o si la foto no cubre la ficha justo; sin ficha o sin foto no se para, y lo dice. La foto se guarda en la salida como proyectos-github.json, para que con el contenido publicado se pueda regenerar la misma página.

El guion se para si una fuente cambia de forma, si una seta se queda sin filamento
o si un hueco (class="hueco") pierde hidden, si una sección con hueco no dice cuándo llegan sus datos, si el texto escrito a mano de una página promete el voto de cada cargo o quién se apartó (D37), si la página lleva algo que la CSP de web/cabeceras bloquearía o si web/cabeceras no lleva exactamente las cabeceras de CABECERAS: mejor no publicar que publicar algo roto.
También se para si una marca de una plantilla no queda vacía o no está en la página generada.
También se para si estilo.css pide una fuente que no está en publico/fuentes/ o de una forma que se quedaría sin huella, o si se precarga una fuente que estilo.css no pide (#71).

La página no lleva JavaScript: lo que haya que calcular se calcula aquí.

Uso: python3 web/genera.py   (solo biblioteca estándar; se puede repetir)
     python3 web/genera.py --salida /otro/directorio
     python3 web/genera.py --github /ruta/a/proyectos-github.json
     MYCELIUM_DOCUMENTOS=/ruta/a/documentos python3 web/genera.py
"""
import argparse
import hashlib
import json
import math
import os
import random
import re
import struct
import subprocess
import sys
import urllib.parse
import zlib
from html import escape
from html.parser import HTMLParser
from pathlib import Path

import firmas   # web/firmas.py: qué cambios de documentos valen como firmados
import proyectos   # web/proyectos.py: el contrato de la sección Proyectos (D48, #79)

AQUI = Path(__file__).parent
PAGINA = AQUI / "publico" / "index.html"
PRIVACIDAD = AQUI / "publico" / "privacidad.html"
FIRMANTES = AQUI / "firmantes"
DOCUMENTOS = Path(os.environ.get("MYCELIUM_DOCUMENTOS", AQUI.parent.parent / "documentos")).resolve()
GITHUB_DOCUMENTOS = "https://github.com/asociacionmycelium/documentos"
GITHUB_TRANSPARENCIA = "https://github.com/asociacionmycelium/transparencia"
GITHUB_VOTACIONES = "https://github.com/asociacionmycelium/votaciones"
NOMBRE = "Asociación Mycelium"
URL = "https://asociacionmycelium.org/"   # dominio previsto (doc 07); si #15 decide otro, se cambia aquí
TARJETA = "tarjeta.png"            # va en el directorio de salida, nunca en publico/
SALIDA = AQUI / "contenido"        # el contenido, por defecto (en .gitignore; D38)
ESTILO = AQUI / "publico" / "estilo.css"
DIR_FUENTES = AQUI / "publico" / "fuentes"
MARCA = AQUI / "marca.json"        # la escribe web/marca.py (#48)
CABECERAS_FICHERO = AQUI / "cabeceras"
FICHA = Path("datos") / "proyectos.json"   # la ficha de proyectos, en documentos (D48)
FOTO = "proyectos-github.json"             # la foto de GitHub, en la salida junto al contenido (#81)

# Las fuentes que se piden antes que el CSS: la del texto y la de la marca (#71). Cada una va
# con la misma dirección que en estilo.css; si no, el navegador la baja dos veces y avisa.
PRECARGA = ("atkinson-hyperlegible-next-latin-wght-normal.woff2", "recursive-casual-latin-wght-normal.woff2")

# Las cabeceras HTTP de la página (#12). web/cabeceras tiene que llevar exactamente
# estas; el servidor (#15) las toma de allí y cambia la marca {NONCE} por un valor
# aleatorio en cada respuesta. El HTML va con no-transform para que Cloudflare no
# inserte su script de detección de bots (D41); el nonce se queda por si vuelve a
# insertar algo. La página no lleva ningún script.
CABECERAS = {
    "/*": {
        "Content-Security-Policy": (
            "default-src 'self'; script-src 'nonce-{NONCE}' 'strict-dynamic'; object-src 'none'; "
            "base-uri 'none'; frame-ancestors 'none'; form-action 'none'"),
        "Strict-Transport-Security": "max-age=31536000",
        "Referrer-Policy": "no-referrer",
        "X-Content-Type-Options": "nosniff",
    },
    "/fuentes/*": {
        "Cache-Control": "public, max-age=31536000, immutable",
    },
    "/": {"Cache-Control": "no-transform"},
    "/index.html": {"Cache-Control": "no-transform"},
    "/privacidad.html": {"Cache-Control": "no-transform"},
}

# Estado del registro. Con LLEGA_CUANDO, es lo único que se escribe a mano: cambia cuando el
# Registro Nacional de Asociaciones resuelva (ver docs/07-landing.md).
ESTADO = dict(constituida="2026-11-09", inscrita=None)
# La otra cosa escrita a mano: qué falta en cada sección sin datos y dónde consta (#53).
LLEGA_CUANDO = {
    "cuentas": ("haya cuenta bancaria y el sistema contable esté en marcha", ["D25"]),
    "decisiones": ("la plataforma votaciones entregue los acuerdos", ["D37", "votaciones#7"]),
    "propuestas": ("se decida dónde se hace la votación ciudadana", ["D37", "#5"]),
    "datos": ("haya cuentas que descargar", ["#2", "#3"]),
    "proyectos": ("el coste y las horas de cada proyecto, cuando haya cuenta bancaria y la Junta acuerde cómo se apuntan las horas", ["D48", "#84"]),
}
# Las secciones cuya línea «Llega cuando» va al final, justo antes de su hueco, y no bajo el <h2> (#86).
LLEGA_AL_FINAL = {"proyectos"}

N_CAMBIOS = 8
MESES = "enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre".split()


def para(mensaje):
    raise SystemExit(f"genera.py: {mensaje}")


def fecha_corta(iso):
    a, m, d = iso.split("-")
    return f"{int(d)}/{int(m)}/{a}"


def fecha_larga(iso):
    a, m, d = iso.split("-")
    return f"{int(d)} de {MESES[int(m) - 1]} de {a}"


def en_linea(texto):
    """Markdown en línea mínimo: enlaces, **negrita**, *cursiva* y `código`."""
    out = escape(texto, quote=False)
    out = re.sub(r"\[([^\]]+)\]\(([^)\s]+)\)", lambda m: f'<a href="{escape(m.group(2))}">{m.group(1)}</a>', out)
    out = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", out)
    out = re.sub(r"(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?![\w*])", r"<em>\1</em>", out)
    out = re.sub(r"`([^`]+)`", r"<code>\1</code>", out)
    return out


def texto_plano(texto):
    """Lo mismo, pero sin marcas: para frases cortas en una tabla."""
    texto = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", texto)
    return re.sub(r"[*`]", "", texto).strip()


# ---------- Manifiesto ----------

def leer(ruta):
    try:
        return ruta.read_text(encoding="utf-8")
    except FileNotFoundError:
        para(f"no encuentro {ruta}. ¿Está el repositorio documentos al lado? (MYCELIUM_DOCUMENTOS)")


def manifiesto():
    """Divide manifiesto.md en la frase de cabecera y sus secciones ##.

    Antes de la primera sección, el párrafo en negrita es el h1; los demás
    párrafos de entrada (la nota de que no es un texto jurídico) se quedan en
    el documento enlazado.
    """
    entrada, secciones, actual = [], [], None
    for bloque in re.split(r"\n\s*\n", leer(DOCUMENTOS / "manifiesto.md").strip()):
        bloque = " ".join(l.strip() for l in bloque.splitlines())
        if bloque.startswith("# "):
            continue
        if bloque.startswith("## "):
            actual = (bloque[3:].strip(), [])
            secciones.append(actual)
        elif actual:
            actual[1].append(bloque)
        else:
            entrada.append(bloque)
    titular = next((b[2:-2] for b in entrada if re.fullmatch(r"\*\*[^*]+\*\*", b)), None)
    if not titular:
        para("manifiesto.md no tiene la frase de cabecera en negrita")
    return titular, secciones


def parrafos(lista, sangria="      "):
    return "\n".join(f"{sangria}<p>{en_linea(p)}</p>" for p in lista)


def bloques_manifiesto():
    titular, secciones = manifiesto()
    nombres = [n for n, _ in secciones]
    for fija in ("A la vista de todos", "Una invitación"):
        if fija not in nombres:
            para(f"manifiesto.md no tiene la sección «{fija}»; la página la necesita")
    corte = nombres.index("A la vista de todos")
    sobrantes = [n for n in nombres[corte:] if n not in ("A la vista de todos", "Una invitación")]
    if sobrantes:
        para(f"no sé dónde poner estas secciones del manifiesto: {', '.join(sobrantes)}")

    inscripcion = ("La inscripción en el Registro Nacional de Asociaciones está en trámite."
                   if not ESTADO["inscrita"] else
                   f"Inscrita en el Registro Nacional de Asociaciones el {fecha_larga(ESTADO['inscrita'])}.")
    superficie = [
        f"\n    <h1>{en_linea(titular)}</h1>",
        f'    <p class="estado">Constituida el {fecha_larga(ESTADO["constituida"])}. {inscripcion}</p>',
    ]
    for nombre, ps in secciones[:corte]:
        superficie.append(f'    <section class="tramo">\n      <h2>{en_linea(nombre)}</h2>\n'
                          f'      <div>\n{parrafos(ps, "        ")}\n      </div>\n    </section>')
    dict_secciones = dict(secciones)
    return {
        "manifiesto": "\n\n".join(superficie) + "\n  ",
        "a-la-vista": "\n" + parrafos(dict_secciones["A la vista de todos"]) + "\n      ",
        "invitacion": "\n" + parrafos(dict_secciones["Una invitación"]) + "\n      ",
    }


# ---------- Cambios firmados de documentos ----------

def cambios():
    """Últimos commits de documentos: fecha, qué cambió y si la firma es buena.

    Sin autor a propósito: junto al cargo, identificaría a una persona.
    La firma (%G?) se comprueba contra las claves de web/firmantes, que se
    pasan a git solo para esta llamada (-c gpg.ssh.allowedSignersFile=): ni la
    configuración de git de esta máquina ni la de documentos cuentan, así que
    sale igual aquí y en el CI. Si no da «G», ni ella ni las de su pull request
    si es un squash (firmas.comprueba), la página no la da por buena.
    """
    if not FIRMANTES.is_file():
        para(f"no encuentro {FIRMANTES}: sin la lista de claves no se puede comprobar ninguna firma")
    try:
        salida = subprocess.run(
            ["git", "-c", f"gpg.ssh.allowedSignersFile={FIRMANTES}", "-C", str(DOCUMENTOS), "log",
             f"-n{N_CAMBIOS}", "--format=%H%x1f%cs%x1f%G?%x1f%s"],
            check=True, capture_output=True, text=True).stdout
    except (subprocess.CalledProcessError, FileNotFoundError) as e:
        para(f"no puedo leer el historial de {DOCUMENTOS}: {e}")
    lineas = [linea.split("\x1f", 3) for linea in salida.splitlines()]
    try:
        estados = firmas.comprueba(DOCUMENTOS, FIRMANTES, {h: firma for h, _, firma, _ in lineas})
    except firmas.ErrorFirmas as e:
        para(f"no puedo comprobar las firmas de documentos: {e}")
    filas = []
    for h, dia, _, asunto in lineas:
        firma = estados[h]
        if firma == "G":
            celda = '<span class="firmada">Verificada</span>'
        else:
            print(f"aviso: el cambio {h[:7]} no tiene una firma comprobada aquí ({firma})", file=sys.stderr)
            celda = '<span class="sin-firma">No comprobada</span>'
        filas.append(
            f'<tr><td><a href="{GITHUB_DOCUMENTOS}/commit/{h}"><code>{h[:7]}</code></a></td>'
            f"<td>{fecha_corta(dia)}</td><td>{escape(asunto)}</td><td>{celda}</td></tr>")
    if not filas:
        para("documentos no tiene ningún cambio")
    return "\n".join(filas)


# ---------- Asuntos de la Junta ----------

CABECERA_ASUNTOS = ["Id", "Asunto", "Tipo", "Origen", "Estado"]
# El único grupo de asuntos que sale abierto en la página (#52); los demás, cerrados.
ESTADO_ABIERTO = "en orden del día"


def primera_frase(texto):
    # Corta en un punto seguido de mayúscula: «art. 46.3» no corta.
    return re.split(r"\.\s+(?=[A-ZÁÉÍÓÚÑ¿¡])", texto, maxsplit=1)[0].rstrip(".") + "."


def desde_fuera(texto):
    """pendientes.md vive en documentos: «este repositorio» se lee raro en la página (#6)."""
    texto = re.sub(r"\beste repositorio\b", "el repositorio documentos", texto)
    return re.sub(r"\bEste repositorio\b", "El repositorio documentos", texto)


def asuntos():
    """Los asuntos de junta/pendientes.md, agrupados por estado en el orden en que aparece cada uno (#52): un <details> por estado con su cuenta, abierto solo el de ESTADO_ABIERTO, y cada asunto con su dirección (#p-001). Para si un id no es P-NNN, si se repite o si un asunto no tiene estado o solo tiene un paréntesis (#64)."""
    grupos, vistos, cabecera = {}, set(), None
    for linea in leer(DOCUMENTOS / "junta" / "pendientes.md").splitlines():
        if not linea.startswith("|"):
            continue
        celdas = [c.strip() for c in linea.strip().strip("|").split("|")]
        if cabecera is None:
            cabecera = celdas
            if cabecera != CABECERA_ASUNTOS:
                para(f"la tabla de pendientes.md ha cambiado de columnas: {cabecera}")
            continue
        if set("".join(celdas)) <= set("-: "):
            continue
        if len(celdas) != len(CABECERA_ASUNTOS):
            para(f"fila de pendientes.md con {len(celdas)} columnas: {linea[:60]}…")
        a = dict(zip(CABECERA_ASUNTOS, celdas))
        id_ = a["Id"]
        if not re.fullmatch(r"P-\d+", id_):
            para(f"asunto de pendientes.md con un id que no es P-NNN: {id_}")
        if id_ in vistos:
            para(f"el asunto {id_} sale dos veces en pendientes.md")
        vistos.add(id_)
        estado = texto_plano(a["Estado"])
        if not estado:
            para(f"el asunto {id_} de pendientes.md no tiene estado")
        grupo, matiz = estado, ""
        m = re.fullmatch(r"(.*?)\s*\((.+)\)", estado)
        if m:
            grupo, dentro = m.group(1), m.group(2)
            matiz = f"<small>{escape(dentro[:1].upper() + dentro[1:])}</small>"
        if not grupo:
            para(f"el asunto {id_} de pendientes.md no tiene estado, solo un paréntesis: {estado}")
        clave = grupo.casefold()
        if clave not in grupos:
            grupos[clave] = (grupo, [])
        direccion = id_.lower()
        grupos[clave][1].append(
            f'<tr id="{direccion}"><td><a href="#{direccion}">{escape(id_)}</a></td>'
            f'<td>{escape(desde_fuera(primera_frase(texto_plano(a["Asunto"]))))}{matiz}</td></tr>')
    if not grupos:
        para("pendientes.md no tiene asuntos")
    bloques = []
    for clave, (texto, filas) in grupos.items():
        abierto = " open" if clave == ESTADO_ABIERTO else ""
        bloques.append("\n".join([
            f'<details class="asuntos-grupo"{abierto}>',
            f"<summary>{escape(texto[:1].upper() + texto[1:])} ({len(filas)})</summary>",
            '<table class="registro asuntos">',
            '<thead><tr><th scope="col">Asunto</th><th scope="col">Qué es</th></tr></thead>',
            "<tbody>",
            *filas,
            "</tbody>",
            "</table>",
            "</details>",
        ]))
    return "\n" + "\n".join(bloques) + "\n"


# ---------- Privacidad (#26) ----------

# Las secciones de documentos/privacidad.md, en este orden. Si cambian, el
# generador se para: la página de privacidad no sale a medias.
SECCIONES_PRIVACIDAD = ["Quién es responsable", "Qué datos y para qué", "Quién más los trata",
                        "Cuánto tiempo", "Cookies", "Tus derechos"]


def bloque_md(bloque, sangria):
    """Un bloque de Markdown mínimo: una lista con «- » o un párrafo."""
    lineas = [l.strip() for l in bloque.strip().splitlines()]
    if lineas[0].startswith("#"):
        para(f"privacidad.md lleva un título que la página no sabe colocar: {lineas[0]}")
    if lineas[0].startswith("- "):
        elementos = []
        for l in lineas:
            if l.startswith("- "):
                elementos.append([l[2:]])
            else:
                elementos[-1].append(l)
        return (f"{sangria}<ul>\n"
                + "\n".join(f"{sangria}  <li>{en_linea(' '.join(e))}</li>" for e in elementos)
                + f"\n{sangria}</ul>")
    return f"{sangria}<p>{en_linea(' '.join(lineas))}</p>"


def privacidad():
    """La página de privacidad, desde documentos/privacidad.md.

    El texto es institucional (lo conoce la Junta, P-012) y por eso vive en
    documentos, con su historial firmado. La fecha de «Actualizada» es la del
    último commit que lo cambió: si no está en el historial, no se publica.
    """
    titulo, entrada, secciones = None, [], []
    for bloque in re.split(r"\n\s*\n", leer(DOCUMENTOS / "privacidad.md").strip()):
        primera, _, resto = bloque.strip().partition("\n")
        if primera.startswith("# "):
            titulo = primera[2:].strip()
            if resto.strip():
                para("privacidad.md lleva texto pegado al título: deja una línea en blanco")
        elif primera.startswith("## "):
            secciones.append((primera[3:].strip(), [resto] if resto.strip() else []))
        elif secciones:
            secciones[-1][1].append(bloque)
        else:
            entrada.append(bloque)
    if not titulo:
        para("privacidad.md no tiene título (# …)")
    nombres = [n for n, _ in secciones]
    if nombres != SECCIONES_PRIVACIDAD:
        para(f"las secciones de privacidad.md no son las que espera la página: {nombres}; "
             f"esperaba {SECCIONES_PRIVACIDAD}")
    vacias = [n for n, bloques in secciones if not bloques]
    if vacias:
        para(f"privacidad.md tiene secciones vacías: {', '.join(vacias)}")
    try:
        dia = subprocess.run(["git", "-C", str(DOCUMENTOS), "log", "-1", "--format=%cs", "--", "privacidad.md"],
                             check=True, capture_output=True, text=True).stdout.strip()
    except (subprocess.CalledProcessError, FileNotFoundError) as e:
        para(f"no puedo leer el historial de {DOCUMENTOS}: {e}")
    if not dia:
        para("privacidad.md no está en el historial de documentos: súbelo antes de publicarlo")
    partes = [
        f"\n    <h1>{en_linea(titulo)}</h1>",
        f'    <p class="actualizada">Actualizada el {fecha_larga(dia)}. '
        f'<a href="{GITHUB_DOCUMENTOS}/commits/main/privacidad.md">Cambios de este texto</a>.</p>',
        *(bloque_md(b, "    ") for b in entrada),
    ]
    for nombre, bloques in secciones:
        partes.append(f"    <section>\n      <h2>{en_linea(nombre)}</h2>\n"
                      + "\n".join(bloque_md(b, "      ") for b in bloques) + "\n    </section>")
    return "\n".join(partes) + "\n  "


# ---------- Pie ----------

# El mismo pie en todas las páginas: se escribe aquí una vez.
PIE = [
    ("Manifiesto", f"{GITHUB_DOCUMENTOS}/blob/main/manifiesto.md"),
    ("Estatutos", f"{GITHUB_DOCUMENTOS}/blob/main/estatutos.md"),
    ("Asuntos de la Junta", f"{GITHUB_DOCUMENTOS}/tree/main/junta"),
    ("Código de esta plataforma", "https://github.com/asociacionmycelium/transparencia"),
    ("Privacidad", "privacidad.html"),
    ("Información general (por escribir)", None),   # #19, espera a la Junta (P-012)
]


def pie():
    items = "\n".join(f'        <li><a href="{escape(u)}">{escape(t)}</a></li>' if u else f"        <li>{escape(t)}</li>"
                      for t, u in PIE)
    # La información básica de privacidad (art. 11 LOPDGDD: responsable, finalidad y
    # derechos) va en el pie de cada página; el resto, en privacidad.html (#26).
    return (f"\n      <ul>\n{items}\n      </ul>\n"
            '      <p>Cloudflare ve tu IP para servir y proteger esta página. Responsable: Asociación Mycelium. '
            'Tus derechos y lo demás, en <a href="privacidad.html">Privacidad</a>.</p>\n'
            "      <p>El programa es libre (AGPL-3.0-or-later) y los textos también (CC BY-SA 4.0). "
            "Cualquier asociación puede montar el suyo.</p>\n    ")


# ---------- Red de filamentos (de demo/genera.py) ----------

ANCHO, ALTO = 1000, 6000
# La red ocupa solo la franja derecha (de IZQ a ANCHO): el texto queda limpio.
IZQ = 570
SETAS = [(835, 106, 52), (715, 80, 40), (940, 60, 30), (610, 44, 24)]  # x, alto, radio
BROTES = [x for x, _, _ in SETAS]                # cada seta tiene su filamento (#9)


def trazo(pts, desde=0, hasta=None):
    """Curva suave que pasa por los puntos medios (cuadráticas encadenadas).

    Dibuja el trozo entre los nudos `desde` y `hasta`: el primer y el último punto
    y los puntos medios entre vecinos. Sin argumentos, la curva entera.
    """
    n = len(pts) - 1
    if hasta is None:
        hasta = n
    if n == 1:
        return "M" + "L".join(f"{x:.0f} {y:.0f}" for x, y in pts)

    def nudo(j):
        if j == 0 or j == n:
            return pts[j]
        return ((pts[j][0] + pts[j + 1][0]) / 2, (pts[j][1] + pts[j + 1][1]) / 2)

    x0, y0 = nudo(desde)
    cx, cy = pts[desde + 1]
    x1, y1 = nudo(desde + 1)
    d = f"M{x0:.0f} {y0:.0f}Q{cx:.0f} {cy:.0f} {x1:.0f} {y1:.0f}"
    for j in range(desde + 2, hasta + 1):
        x, y = nudo(j)
        d += f"T{x:.0f} {y:.0f}"
    return d


def filamentos(semilla, brotes, densa):
    """Geometría de la red: densa cuando haya lotes (semilla: huella del último, issue #2);
    escasa sin ellos, y entonces se apaga poco a poco hacia el fondo.

    Devuelve (pts, gen, madre, nace) por trazo: `madre` es el índice del trazo del que
    nace (None en los troncos) y `nace`, el índice del punto de la madre donde nace.
    """
    rng = random.Random(int(semilla, 16))
    paso = 30
    if densa:
        vida0, ramifica, max_gen = 400, [0.06, 0.04, 0.025], 3
        vida = [None, (22, 60), (10, 30), (5, 14)]
    else:
        vida0, ramifica, max_gen = 400, [0.07, 0.0, 0.0], 1
        vida = [None, (6, 18)]
    cola = []
    for x in brotes:
        ang = math.pi / 2 + rng.uniform(-0.2, 0.2)
        # Sin lotes, cada tronco baja hasta una profundidad propia y ahí se acaba.
        fondo = ALTO if densa else rng.uniform(0.55, 0.65) * ALTO
        cola.append((x, 0.0, ang, 0, vida0, fondo, None, 0))
    trazos = []
    while cola and len(trazos) < 520:
        x, y, ang, gen, pasos, fondo, madre, nace = cola.pop(0)
        pts = [(x, y)]
        for _ in range(pasos):
            ang += rng.gauss(0, 0.2)
            ang += (math.pi / 2 - ang) * (0.06 if gen == 0 else 0.012)
            # Cerca de los bordes se aparta poco a poco, como junto al texto.
            if x < IZQ + 90:
                ang += (0.12 + 0.18 * (IZQ + 90 - x) / 90) * math.sin(0 - ang)
            if x > ANCHO - 15 - 90:
                ang += (0.12 + 0.18 * (x - (ANCHO - 15 - 90)) / 90) * math.sin(math.pi - ang)

            def cabe(a):
                nx = x + math.cos(a) * paso
                ny = y + math.sin(a) * paso
                return IZQ <= nx <= ANCHO - 15 and ny >= 12

            # Si aun así se saldría, gira lo justo para quedarse dentro.
            if not cabe(ang):
                for n in range(1, 64):
                    d = n * 0.05
                    if cabe(ang + d):
                        ang += d
                        break
                    if cabe(ang - d):
                        ang -= d
                        break
            x += math.cos(ang) * paso
            y += math.sin(ang) * paso
            if y > fondo:
                break
            pts.append((x, y))
            if gen < max_gen:
                p = ramifica[gen] * (1 if densa else 1 - y / fondo)   # cuanto más hondo, menos ramas
                if rng.random() < p:
                    lo, hi = vida[gen + 1]
                    cola.append((x, y, ang + rng.choice([-1, 1]) * rng.uniform(0.5, 1.15),
                                 gen + 1, rng.randint(lo, hi), ALTO, len(trazos), len(pts) - 1))
        if len(pts) > 1:
            trazos.append((pts, gen, madre, nace))
    return trazos


def _llega(trazos, ti, n):
    """Momento (en %) en que la madre del trazo n llega al punto donde nace."""
    _, _, madre, nace = trazos[n]
    i_m, f_m = ti[madre]
    return i_m + (f_m - i_m) * nace / (len(trazos[madre][0]) - 1)


def tiempos(trazos):
    """Tramo del scroll (--i, --f, en %) en el que crece cada trazo, ya redondeado.

    Los troncos, por su profundidad; cada rama empieza cuando su madre llega a donde
    nace y crece a su ritmo, así el crecimiento sigue unido.
    """
    ti = []
    for n, (pts, gen, madre, nace) in enumerate(trazos):
        if madre is None:
            y1 = max(p[1] for p in pts)
            i = round(pts[0][1] / ALTO * 88 + 2, 1)
            f = round(max(y1 / ALTO * 88 + 7, i + 3), 1)
        else:
            i_m, f_m = ti[madre]
            n_m = len(trazos[madre][0]) - 1
            i = math.ceil(_llega(trazos, ti, n) * 10 - 1e-9) / 10
            f = round(i + max((f_m - i_m) * (len(pts) - 1) / n_m, 3), 1)
        ti.append((i, f))
    return ti


def red(semilla, brotes, densa):
    """SVG de la red. Las puntas se dibujan en tramos cada vez más finos y tenues (--p).

    Devuelve (svg, número de trazos, reglas). Cada <path> lleva su clase tN, y sus
    variables (--i, --f, --p) van en las reglas, que acaban al final de estilo.css:
    la CSP de web/cabeceras no deja atributos style.
    """
    trazos = filamentos(semilla, brotes, densa)
    ti = tiempos(trazos)

    for x, _, _ in SETAS:
        if not any(gen == 0 and madre is None and pts[0] == (x, 0.0) for pts, gen, madre, _ in trazos):
            para(f"la seta de x={x} no tiene filamento")
    for n, (pts, gen, madre, nace) in enumerate(trazos):
        if not all(IZQ <= x <= ANCHO - 15 and y >= 0 for x, y in pts):
            para(f"el filamento {n} se sale de la franja de la red")
        if madre is not None and ti[n][0] < _llega(trazos, ti, n) - 1e-9:
            para(f"la rama {n} empieza a crecer antes de que su madre llegue a donde nace")

    partes = [f'<svg viewBox="0 0 {ANCHO} {ALTO}" role="presentation">']
    reglas = []
    for n, (gen, p, d, ia, fb) in enumerate(tramos_red(trazos, ti)):
        estilo = f"--i:{ia:.1f}%;--f:{fb:.1f}%" + ("" if p is None else f";--p:{p:.2f}")
        partes.append(f'<path class="g{gen} t{n}" pathLength="1" d="{d}"/>')
        reglas.append(f".red .t{n}{{{estilo}}}")
    partes.append("</svg>")
    return "\n".join(partes), len(trazos), reglas


def tramos_red(trazos, ti):
    """Un tramo por cada <path> de la red, en orden: (gen, p, d, --i, --f).

    p es None en el tramo sin afinar. Lo usan el SVG de la página y la tarjeta.
    """
    tramos = []
    for (pts, gen, _, _), (i, f) in zip(trazos, ti):
        N = len(pts) - 1
        m = min(3, N // 4)

        def fr(j):
            return 0 if j == 0 else min(j + 0.5, N) / N

        trozos = [(0, N - 2 * m, None)]
        for q in range(1, m + 1):
            trozos.append((N - 2 * (m - q + 1), N - 2 * (m - q), 1 - q / (m + 1)))
        for a, b, p in trozos:
            ia = round(i + (f - i) * fr(a), 1)
            fb = round(i + (f - i) * fr(b), 1)
            tramos.append((gen, p, trazo(pts, a, b), ia, fb))
    return tramos


ALTO_SETAS = 170
FRANJA = 30     # tierra bajo las setas: el suelo que acompaña la lectura de la superficie (#10)


def formas_setas():
    """La ruta d de cada seta, en el viewBox de las setas (ANCHO × ALTO_SETAS)."""
    alto = ALTO_SETAS
    formas = []
    for x, h, r in SETAS:
        base, pie, c = alto, r * 0.2, r * 0.82
        cy = base - h
        formas.append(
            f'M{x - pie:.0f} {base}L{x - pie * 0.7:.0f} {cy:.0f}L{x + pie * 0.7:.0f} {cy:.0f}L{x + pie:.0f} {base}Z'
            f'M{x - r} {cy:.0f}Q{x - r} {cy - c:.0f} {x} {cy - c * 1.06:.0f}Q{x + r} {cy - c:.0f} {x + r} {cy:.0f}'
            f'Q{x} {cy + r * 0.2:.0f} {x - r} {cy:.0f}Z')
    return formas


def setas():
    """Las setas sobre una franja de tierra con el arranque de cada filamento (#10).

    estilo.css la deja al pie de la pantalla mientras se lee la superficie. La franja
    se sale del viewBox por los dos lados (el SVG no recorta) para llegar a los bordes
    de la página; cada hilo baja recto desde su seta hasta donde nace su filamento
    en la red de abajo.
    """
    partes = [f'<svg viewBox="0 0 {ANCHO} {ALTO_SETAS + FRANJA}" role="presentation">']
    for d in formas_setas():
        partes.append(f'<path d="{d}"/>')
    # Un punto más por arriba y por abajo: sin costura con los pies de las setas ni con .bajo.
    partes.append(f'<rect x="{-4 * ANCHO}" y="{ALTO_SETAS - 1}" width="{9 * ANCHO}" height="{FRANJA + 2}"/>')
    for x in BROTES:
        partes.append(f'<path class="hilo" d="M{x} {ALTO_SETAS}V{ALTO_SETAS + FRANJA}"/>')
    partes.append("</svg>")
    return "\n".join(partes)


# ---------- Tarjeta al compartir ----------
#
# La imagen de Open Graph (1200 × 630, PNG: las redes no aceptan SVG). Sale de
# lo mismo que la cabecera: el color de la superficie, las setas y el arranque
# de la red, con los colores y trazos de estilo.css. A la izquierda, la marca
# (#48): «Asociación Mycelium» sobre el suelo, y la «y» que sigue bajo tierra
# como hifa. Sus contornos vienen ya aplanados de marca.json. El título y la
# frase van en og:title y og:description.

T_ANCHO, T_ALTO = 1200, 630
E = 1.2                     # los 1000 de ancho del viewBox ocupan los 1200 px
SUELO = 380                 # primera fila de tierra
SUBFILAS = 4                # muestras verticales por fila al rellenar
MAX_TARJETA = 300 * 1024    # lo que aceptan WhatsApp y compañía
M_X, M_ANCHO = 72, 560      # dónde empieza la marca y cuánto ocupa «Mycelium»; su base, en SUELO
FIRMA_PNG = b"\x89PNG\r\n\x1a\n"
ALT_TARJETA = ("«Asociación Mycelium» sobre la superficie, con la «y» que sigue bajo tierra como una raíz; "
               "a su lado, setas oscuras y los primeros filamentos de su red.")


def estilo_tarjeta():
    """Colores (--superficie, --tierra, --hifa, --tinta) y, por generación, (grosor, opacidad) de la red."""
    try:
        css = ESTILO.read_text(encoding="utf-8")
    except FileNotFoundError:
        para(f"no encuentro {ESTILO}; la tarjeta lo necesita")
    raiz = re.search(r":root\s*\{(.*?)\}", css, re.S)
    variables = dict((k, v.strip()) for k, v in re.findall(r"--([\w-]+):\s*([^;]+);", raiz.group(1))) if raiz else {}
    colores = {}
    for nombre in ("superficie", "tierra", "hifa", "tinta"):
        valor, vistos = variables.get(nombre, ""), set()
        while (m := re.fullmatch(r"var\(--([\w-]+)\)", valor)) and m.group(1) not in vistos:
            vistos.add(m.group(1))
            valor = variables.get(m.group(1), "")
        if not valor or valor.startswith("var("):
            para(f"estilo.css no define --{nombre} en :root; la tarjeta la necesita")
        if not re.fullmatch(r"#[0-9A-Fa-f]{6}", valor):
            para(f"estilo.css da a --{nombre} el valor «{valor}»; la tarjeta necesita un color #RRGGBB")
        colores[nombre] = tuple(int(valor[k:k + 2], 16) for k in (1, 3, 5))
    generaciones = {}
    for gen, cuerpo in re.findall(r"\.red\s+\.g(\d+)\s*\{([^}]*)\}", css):
        w = re.search(r"--w:\s*(\d+(?:\.\d+)?)px\s*;", cuerpo)
        o = re.search(r"--o:\s*(\d+(?:\.\d+)?)\s*;", cuerpo)
        if w and o:
            generaciones.setdefault(int(gen), (float(w.group(1)), float(o.group(1))))
    return colores, generaciones


def subrutas(d):
    """Puntos de cada subruta de una ruta d (M, L, Q, T y Z) y si está cerrada.

    Cada cuadrática se aplana en 16 tramos; T refleja el control de la anterior,
    como en SVG.
    """
    fichas = re.findall(r"[A-Za-z]|-?\d+(?:\.\d+)?", d)
    rutas, pts = [], None
    x = y = 0.0
    qx = qy = None          # control de la última cuadrática (para T)
    orden, i = None, 0
    while i < len(fichas):
        if fichas[i].isalpha():
            orden = fichas[i]
            i += 1
            if orden == "Z":
                if pts:
                    rutas.append((pts, True))
                    x, y = pts[0]
                pts, qx, qy = None, None, None
                continue
        n = {"M": 2, "L": 2, "Q": 4, "T": 2}.get(orden)
        v = fichas[i:i + n] if n else []
        if not n or len(v) != n or any(t.isalpha() for t in v):
            para(f"no sé dibujar la ruta «{d[:40]}…» en la tarjeta")
        v = [float(t) for t in v]
        i += n
        if orden == "M":
            if pts and len(pts) > 1:
                rutas.append((pts, False))
            x, y = v
            pts, qx, qy = [(x, y)], None, None
            orden = "L"
            continue
        if pts is None:
            pts = [(x, y)]
        if orden == "L":
            x, y = v
            pts.append((x, y))
            qx = qy = None
            continue
        if orden == "Q":
            cx, cy, nx, ny = v
        else:
            cx, cy = (x, y) if qx is None else (2 * x - qx, 2 * y - qy)
            nx, ny = v
        for k in range(1, 17):
            t = k / 16
            pts.append(((1 - t) ** 2 * x + 2 * (1 - t) * t * cx + t * t * nx,
                        (1 - t) ** 2 * y + 2 * (1 - t) * t * cy + t * t * ny))
        x, y, qx, qy = nx, ny, cx, cy
    if pts and len(pts) > 1:
        rutas.append((pts, False))
    return rutas


def cubre_relleno(pts, cob):
    """Cobertura (0..1) de un polígono cerrado: SUBFILAS muestras por fila y,
    en horizontal, la parte exacta de cada píxel que queda dentro."""
    aristas = [(pts[k], pts[(k + 1) % len(pts)]) for k in range(len(pts))]
    aristas = [(a, b) for a, b in aristas if a[1] != b[1]]
    if not aristas:
        return
    j0 = max(0, math.floor(min(p[1] for p in pts)))
    j1 = min(T_ALTO - 1, math.ceil(max(p[1] for p in pts)))
    propia = {}
    for j in range(j0, j1 + 1):
        for s in range(SUBFILAS):
            yy = j + (s + 0.5) / SUBFILAS
            xs = sorted(x0 + (yy - y0) * (x1 - x0) / (y1 - y0)
                        for (x0, y0), (x1, y1) in aristas if min(y0, y1) <= yy < max(y0, y1))
            for xa, xb in zip(xs[0::2], xs[1::2]):
                xa, xb = max(xa, 0.0), min(xb, float(T_ANCHO))
                for i in range(math.floor(xa), min(math.ceil(xb), T_ANCHO)):
                    tramo = min(xb, i + 1) - max(xa, i)
                    if tramo > 0:
                        propia[(i, j)] = propia.get((i, j), 0.0) + tramo / SUBFILAS
    for k, c in propia.items():
        c = min(c, 1.0)
        if c > cob.get(k, 0.0):
            cob[k] = c


def cubre_contornos(contornos, cob):
    """Cobertura de una letra: todos sus contornos a la vez y con la regla no nula,
    como las fuentes, para que los huecos (el ojo de la «e», el de la «o») queden
    vacíos y los trazos que se solapan (los de la «M») no."""
    aristas = [(c[k], c[(k + 1) % len(c)]) for c in contornos for k in range(len(c))]
    aristas = [(a, b) for a, b in aristas if a[1] != b[1]]
    if not aristas:
        return
    ys = [p[1] for c in contornos for p in c]
    j0, j1 = max(0, math.floor(min(ys))), min(T_ALTO - 1, math.ceil(max(ys)))
    propia = {}
    for j in range(j0, j1 + 1):
        for s in range(SUBFILAS):
            yy = j + (s + 0.5) / SUBFILAS
            cruces = sorted((x0 + (yy - y0) * (x1 - x0) / (y1 - y0), 1 if y1 > y0 else -1)
                            for (x0, y0), (x1, y1) in aristas if min(y0, y1) <= yy < max(y0, y1))
            vueltas, desde = 0, None
            for x, sentido in cruces:
                antes, vueltas = vueltas, vueltas + sentido
                if antes == 0 and vueltas != 0:
                    desde = x
                elif antes != 0 and vueltas == 0:
                    xa, xb = max(desde, 0.0), min(x, float(T_ANCHO))
                    for i in range(math.floor(xa), min(math.ceil(xb), T_ANCHO)):
                        tramo = min(xb, i + 1) - max(xa, i)
                        if tramo > 0:
                            propia[(i, j)] = propia.get((i, j), 0.0) + tramo / SUBFILAS
    for k, c in propia.items():
        c = min(c, 1.0)
        if c > cob.get(k, 0.0):
            cob[k] = c


def lee_marca():
    """Los contornos de la marca (marca.json): letras e hifa, en unidades de la fuente."""
    try:
        marca = json.loads(MARCA.read_text(encoding="utf-8"))
        letras, hifa, ancho = marca["letras"], marca["hifa"], float(marca["ancho"])
    except FileNotFoundError:
        para(f"no encuentro {MARCA}; la tarjeta la necesita (se escribe con web/marca.py)")
    except (ValueError, KeyError, TypeError):
        para(f"{MARCA} no tiene la forma que escribe web/marca.py")
    if not letras or not hifa or ancho <= 0:
        para(f"{MARCA} está vacío")
    return letras, hifa, ancho


def cubre_trazo(pts, grosor, cob):
    """Cobertura de un trazo: cada segmento, una cápsula con el borde suave de 1 px."""
    r = grosor / 2 + 0.5
    for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
        i0, i1 = max(0, math.floor(min(x0, x1) - r)), min(T_ANCHO - 1, math.ceil(max(x0, x1) + r))
        j0, j1 = max(0, math.floor(min(y0, y1) - r)), min(T_ALTO - 1, math.ceil(max(y0, y1) + r))
        if i0 > i1 or j0 > j1:
            continue
        dx, dy = x1 - x0, y1 - y0
        ll = dx * dx + dy * dy
        for j in range(j0, j1 + 1):
            py = j + 0.5
            for i in range(i0, i1 + 1):
                px = i + 0.5
                t = 0.0 if ll == 0 else max(0.0, min(1.0, ((px - x0) * dx + (py - y0) * dy) / ll))
                c = max(0.0, min(1.0, r - math.hypot(px - x0 - t * dx, py - y0 - t * dy)))
                if c > cob.get((i, j), 0.0):
                    cob[(i, j)] = c


def mezcla(lienzo, cob, color, opacidad):
    """Pone una forma sobre lo que hay: fondo · (1 − a) + color · a."""
    for (i, j), c in cob.items():
        a = c * opacidad
        if a <= 0:
            continue
        o = (j * T_ANCHO + i) * 3
        for k in range(3):
            lienzo[o + k] = max(0, min(255, round(lienzo[o + k] * (1 - a) + color[k] * a)))


def dibuja_tarjeta(semilla):
    """Los píxeles RGB de la tarjeta: superficie, setas, tierra y el arranque de la red."""
    colores, generaciones = estilo_tarjeta()
    superficie, tierra, hifa = colores["superficie"], colores["tierra"], colores["hifa"]
    lienzo = bytearray(bytes(superficie) * (T_ANCHO * SUELO) + bytes(tierra) * (T_ANCHO * (T_ALTO - SUELO)))

    for d in formas_setas():
        cob = {}
        for pts, _ in subrutas(d):
            cubre_relleno([(E * x, SUELO - E * (ALTO_SETAS - y)) for x, y in pts], cob)
        mezcla(lienzo, cob, tierra, 1.0)

    trazos = filamentos(semilla, BROTES, densa=False)
    for gen, p, d, _, _ in tramos_red(trazos, tiempos(trazos)):
        if gen not in generaciones:
            para(f"estilo.css no da grosor y opacidad a la generación g{gen} de la red; la tarjeta los necesita")
        w, o = generaciones[gen]
        p = 1.0 if p is None else float(f"{p:.2f}")     # el --p que lleva la página
        cob = {}
        for pts, cerrada in subrutas(d):
            pts = [(E * x, SUELO + E * y) for x, y in pts]
            cubre_trazo(pts + pts[:1] if cerrada else pts, E * w * p, cob)
        mezcla(lienzo, cob, hifa, o * p)

    # La marca: las letras sobre el suelo y, bajo él, la hifa que sale de la «y».
    letras, raices, ancho = lee_marca()
    e = M_ANCHO / ancho
    a_tarjeta = lambda c: [(M_X + e * x, SUELO + e * y) for x, y in c]
    for letra in letras:
        cob = {}
        cubre_contornos([a_tarjeta(c) for c in letra], cob)
        mezcla(lienzo, {k: v for k, v in cob.items() if k[1] < SUELO}, colores["tinta"], 1.0)
    cob = {}
    for c in raices:
        cubre_relleno(a_tarjeta(c), cob)
    mezcla(lienzo, {k: v for k, v in cob.items() if k[1] >= SUELO}, hifa, 1.0)
    return lienzo


def trozo_png(tipo, datos):
    return struct.pack(">I", len(datos)) + tipo + datos + struct.pack(">I", zlib.crc32(tipo + datos))


def tarjeta(semilla):
    """El PNG de la tarjeta y sus filas en crudo. RGB de 8 bits, filtro 0 y sin
    fecha ni texto: las mismas fuentes dan los mismos bytes."""
    lienzo = dibuja_tarjeta(semilla)
    fila = T_ANCHO * 3
    crudo = b"".join(b"\x00" + bytes(lienzo[j * fila:(j + 1) * fila]) for j in range(T_ALTO))
    datos = (FIRMA_PNG
             + trozo_png(b"IHDR", struct.pack(">IIBBBBB", T_ANCHO, T_ALTO, 8, 2, 0, 0, 0))
             + trozo_png(b"IDAT", zlib.compress(crudo, 9))
             + trozo_png(b"IEND", b""))
    if len(datos) >= MAX_TARJETA:
        kb = f"{len(datos) / 1024:.0f}"
        para(f"la tarjeta pesa {kb} KB; las redes piden menos de 300")
    return datos, crudo


def crudo_png(ruta):
    """Las filas en crudo de un PNG (sus IDAT descomprimidos); None si no hay o no se lee."""
    try:
        b = ruta.read_bytes()
    except FileNotFoundError:
        return None
    if b[:8] != FIRMA_PNG:
        return None
    i, idat = 8, b""
    while i + 8 <= len(b):
        n, = struct.unpack(">I", b[i:i + 4])
        if b[i + 4:i + 8] == b"IDAT":
            idat += b[i + 8:i + 8 + n]
        i += 12 + n
    try:
        return zlib.decompress(idat)
    except zlib.error:
        return None


def escribe_tarjeta(datos, crudo, salida):
    """Escribe la tarjeta en salida solo si cambian sus píxeles respecto a la que ya hay allí: otra versión de zlib no deja un cambio sin cambio real."""
    ruta = Path(salida) / TARJETA
    if crudo_png(ruta) != crudo:
        ruta.write_bytes(datos)


def version_tarjeta(crudo):
    """La huella de los píxeles de la tarjeta, para su dirección (tarjeta.png?v=…).

    Telegram y otras redes guardan la imagen por su dirección: si no cambia, siguen enseñando la
    tarjeta vieja aunque el enlace compartido sea nuevo. Sale de los píxeles y no de los bytes del
    PNG, porque otra versión de zlib comprime los mismos píxeles distinto: así la dirección es la
    misma en cualquier equipo y validar-qa puede comparar el HTML byte a byte (C5)."""
    return hashlib.sha256(crudo).hexdigest()[:12]


def bloque_tarjeta(titular, version):
    """Los metadatos Open Graph del <head>."""
    lineas = [
        ("og:type", "website"),
        ("og:site_name", NOMBRE),
        ("og:title", NOMBRE),
        ("og:description", texto_plano(titular)),
        ("og:url", URL),
        ("og:locale", "es_ES"),
        ("og:image", f"{URL}{TARJETA}?v={version}"),
        ("og:image:type", "image/png"),
        ("og:image:width", str(T_ANCHO)),
        ("og:image:height", str(T_ALTO)),
        ("og:image:alt", ALT_TARJETA),
    ]
    return "\n" + "\n".join(f'<meta property="{p}" content="{escape(v, quote=True)}">' for p, v in lineas) + "\n"


class _Huecos(HTMLParser):
    """Apunta la línea y la etiqueta de cada elemento con clase «hueco» que no lleva hidden."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.visibles = []

    def handle_starttag(self, tag, attrs):
        atributos = dict(attrs)
        if "hueco" in (atributos.get("class") or "").split() and "hidden" not in atributos:
            self.visibles.append((self.getpos()[0], self.get_starttag_text()))

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)


def comprobar_huecos(html):
    """Para si algún hueco (class="hueco") ha perdido hidden: se vería vacío en la página."""
    huecos = _Huecos()
    huecos.feed(html)
    huecos.close()
    if huecos.visibles:
        linea, etiqueta = huecos.visibles[0]
        para(f"hay un hueco a la vista (class=\"hueco\" sin hidden) en la línea {linea} de la página generada: {etiqueta}")


# D37: ni el voto de cada cargo ni quién se apartó por conflicto de interés se publican (#51).
PROMESA_VOTO = re.compile(r"vot\w*\s+(?:de\s+)?cada\s+cargo|se\s+apart[oó]", re.I)
BLOQUE_G = re.compile(r"<!--G:([\w-]+)-->.*?<!--/G:\1-->", re.S)


def comprobar_votos(html, ruta):
    """Para si el texto escrito a mano de la página promete el voto de cada cargo o quién se apartó (D37, #51).

    Solo mira lo que queda fuera de los bloques G: estos traen textos de documentos, que pueden nombrarlo para contarlo.
    """
    m = PROMESA_VOTO.search(BLOQUE_G.sub("", html))
    if m:
        para(f"{ruta.name} dice «{m.group(0)}», y la página no publica el voto de cada cargo ni quién se apartó (D37): cambia ese texto de la plantilla")


# ---------- Llega cuando (#53) ----------

def referencia(ref):
    """El enlace de una referencia de LLEGA_CUANDO: Dnn a docs/01, #n a una issue de aquí, votaciones#n a una de votaciones."""
    if re.fullmatch(r"D\d+", ref):
        url = f"{GITHUB_TRANSPARENCIA}/blob/main/docs/01-vision-y-decisiones.md"
    elif m := re.fullmatch(r"#(\d+)", ref):
        url = f"{GITHUB_TRANSPARENCIA}/issues/{m.group(1)}"
    elif m := re.fullmatch(r"votaciones#(\d+)", ref):
        url = f"{GITHUB_VOTACIONES}/issues/{m.group(1)}"
    else:
        para(f"no sé enlazar la referencia «{ref}» de LLEGA_CUANDO")
    return f'<a href="{url}">{escape(ref)}</a>'


def con_llega_cuando(html):
    """La página con la línea «Llega cuando» en cada sección sin datos (#53).

    La línea va bajo el <h2> de la sección o, en las secciones de LLEGA_AL_FINAL, al
    final, justo antes de la línea de su último hueco (#86).
    Sin datos quiere decir que la sección lleva su hueco oculto (class="hueco" hidden):
    cuando lo pierda, la línea deja de salir. Las líneas de una pasada anterior se
    quitan antes, así que con las mismas fuentes sale lo mismo.
    """
    html = re.sub(r"\n[ \t]*<!--G:llega-->.*?<!--/G:llega-->", "", html)
    secciones = list(re.finditer(r'<section id="([a-z-]+)">(.*?)</section>', html, re.S))
    ids = {m.group(1) for m in secciones}
    for id_ in LLEGA_CUANDO:
        if id_ not in ids:
            para(f"LLEGA_CUANDO habla de una sección que no está en la página: «{id_}»")
    partes, desde = [], 0
    for m in secciones:
        id_, cuerpo = m.group(1), m.group(2)
        if not re.search(r'class="hueco"\s+hidden', cuerpo):
            continue
        if id_ not in LLEGA_CUANDO:
            para(f"la sección «{id_}» no tiene datos y no dice cuándo llegan: falta en LLEGA_CUANDO")
        if id_ in LLEGA_AL_FINAL:
            huecos = list(re.finditer(r'\n[ \t]*<div class="hueco"\s+hidden', cuerpo))
            if not huecos:
                para(f"la sección «{id_}» no tiene la línea de su hueco: no sé dónde poner «Llega cuando»")
            corte = m.start(2) + huecos[-1].start()
        else:
            titulo = re.match(r"\s*<h2>.*?</h2>", cuerpo)
            if not titulo:
                para(f"la sección «{id_}» no empieza por su título <h2>: no sé dónde poner «Llega cuando»")
            corte = m.start(2) + titulo.end()
        texto, refs = LLEGA_CUANDO[id_]
        enlaces = ", ".join(referencia(r) for r in refs)
        partes.append(html[desde:corte])
        partes.append(f'\n      <!--G:llega--><p class="menor llega"><strong>Llega cuando:</strong> '
                      f"{escape(texto)} ({enlaces}).</p><!--/G:llega-->")
        desde = corte
    partes.append(html[desde:])
    return "".join(partes)


# ---------- Huellas en la dirección (#71) ----------

def huella(datos):
    """La huella de un fichero, para su dirección (estilo.css?v=…, fuentes/…woff2?v=…).

    Cloudflare y el navegador guardan cada fichero por su dirección: si no cambia, una versión
    nueva de la página sigue recibiendo el CSS y las fuentes de la anterior que tengan en caché.
    Con la huella, cada versión pide los suyos. Sale de los bytes del fichero, que son los mismos
    en cualquier equipo: así la dirección no cambia de un equipo a otro y validar-qa puede
    comparar el HTML byte a byte (C5)."""
    return hashlib.sha256(datos).hexdigest()[:12]


URL_FUENTE = re.compile(r'url\("fuentes/([^"?/]+)(?:\?v=[0-9a-f]*)?"\)')


def css_con_fuentes(css):
    """estilo.css con la huella de cada fuente en su dirección: url("fuentes/X.woff2?v=…").

    Se puede repetir: si una dirección ya lleva su ?v=, se escribe de nuevo con la huella de ahora.
    """
    def con_huella(m):
        nombre = m.group(1)
        ruta = DIR_FUENTES / nombre
        if not ruta.is_file():
            para(f"estilo.css pide fuentes/{nombre}, que no está en publico/fuentes/")
        return f'url("fuentes/{nombre}?v={huella(ruta.read_bytes())}")'

    css = URL_FUENTE.sub(con_huella, css)
    for u in re.findall(r"url\(\s*['\"]?([^'\")]*)", css):
        destino = u.strip().strip("'\"").strip()
        if destino.startswith("fuentes/") and "?v=" not in destino:
            para(f"estilo.css pide {destino} de una forma que se quedaría sin huella: tiene que ser url(\"fuentes/…\")")
    return css


def bloque_recursos(css):
    """Las fuentes que se precargan y el estilo, cada uno con su huella en la dirección.

    La precarga lleva exactamente la dirección de la fuente en css, y el estilo la huella de
    css, el mismo texto que se escribe en estilo.css."""
    lineas = []
    for nombre in PRECARGA:
        m = re.search(rf'url\("(fuentes/{re.escape(nombre)}\?v=[0-9a-f]+)"\)', css)
        if not m:
            para(f"se precarga fuentes/{nombre} y estilo.css no la pide: el navegador la bajaría para nada")
        lineas.append(f'<link rel="preload" href="{m.group(1)}" as="font" type="font/woff2" crossorigin>')
    lineas.append(f'<link rel="stylesheet" href="estilo.css?v={huella(css.encode("utf-8"))}">')
    return "\n" + "\n".join(lineas) + "\n"


# ---------- Cabeceras y CSP ----------

def comprobar_cabeceras():
    """Para si web/cabeceras no lleva exactamente las cabeceras de CABECERAS.

    Formato _headers: una línea sin sangría es una ruta; las sangradas debajo,
    «Nombre: valor», son sus cabeceras. Se saltan las vacías y los comentarios (#).
    """
    try:
        texto = CABECERAS_FICHERO.read_text(encoding="utf-8")
    except FileNotFoundError:
        para(f"no encuentro {CABECERAS_FICHERO}: sin él el servidor no sabe qué cabeceras poner")
    leidas, ruta = {}, None
    for n, linea in enumerate(texto.splitlines(), 1):
        limpia = linea.strip()
        if not limpia or limpia.startswith("#"):
            continue
        if not linea[0].isspace():
            if limpia in leidas:
                para(f"web/cabeceras repite la ruta {limpia} en la línea {n}")
            ruta = limpia
            leidas[ruta] = {}
            continue
        if ruta is None:
            para(f"web/cabeceras lleva una cabecera antes de la primera ruta, en la línea {n}")
        if ":" not in limpia:
            para(f"web/cabeceras lleva en la línea {n} una línea sangrada sin «Nombre: valor»: {limpia}")
        nombre, valor = (s.strip() for s in limpia.split(":", 1))
        if nombre in leidas[ruta]:
            para(f"web/cabeceras repite la cabecera {nombre} de {ruta} en la línea {n}")
        leidas[ruta][nombre] = valor
    if leidas == CABECERAS:
        return
    detalle = ""
    for r in CABECERAS:
        if r not in leidas:
            detalle = f"falta la ruta {r}"
            break
    else:
        for r in leidas:
            if r not in CABECERAS:
                detalle = f"sobra la ruta {r}"
                break
    if not detalle:
        for r, esperadas in CABECERAS.items():
            for nombre, valor in esperadas.items():
                if nombre not in leidas[r]:
                    detalle = f"en {r} falta la cabecera {nombre}"
                elif leidas[r][nombre] != valor:
                    detalle = f"en {r}, {nombre} vale «{leidas[r][nombre]}» y tendría que valer «{valor}»"
                if detalle:
                    break
            else:
                for nombre in leidas[r]:
                    if nombre not in esperadas:
                        detalle = f"en {r} sobra la cabecera {nombre}"
                        break
            if detalle:
                break
    para(f"web/cabeceras no lleva exactamente las cabeceras de CABECERAS en genera.py: {detalle}")


def css_con_red(css, reglas):
    """estilo.css con el bloque G:red al final, escrito de nuevo: el anterior se quita."""
    css = re.sub(r"\s*/\*G:red\*/.*?/\*/G:red\*/\s*", "\n", css, flags=re.S).rstrip("\n")
    return (css + "\n\n/*G:red*/\n/* Lo escribe web/genera.py (#12), no se edita a mano: el tramo del scroll"
            " en el que crece cada trazo de la red (--i, --f) y, en las puntas, cuánto se afina (--p)."
            " Va aquí y no en el atributo style porque la CSP de web/cabeceras no lo deja. */\n"
            + "\n".join(reglas) + "\n/*/G:red*/\n")


ETIQUETAS_BLOQUEADAS = {"script", "style", "iframe", "frame", "object", "embed", "applet", "base", "form"}
ATRIBUTOS_RECURSO = {"src", "srcset", "poster", "data", "action", "formaction"}
ETIQUETAS_HREF = {"link", "use", "image"}
DE_FUERA = re.compile(r"(^|,)\s*([a-zA-Z][a-zA-Z0-9+.-]*:|//)")


class _Csp(HTMLParser):
    """Apunta la línea y el motivo de cada cosa de la página que la CSP de web/cabeceras bloquearía."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.faltas = []

    def handle_starttag(self, tag, attrs):
        linea = self.getpos()[0]
        if tag in ETIQUETAS_BLOQUEADAS:
            self.faltas.append(f"la página lleva <{tag}> en la línea {linea}, que la CSP bloquearía")
        for nombre, valor in attrs:
            if nombre == "style":
                self.faltas.append(f"la página lleva un atributo style en la línea {linea}, "
                                   f"que la CSP bloquearía: {self.get_starttag_text()}")
            elif nombre.startswith("on"):
                self.faltas.append(f"la página lleva un manejador {nombre} en la línea {linea}, que la CSP bloquearía")
            elif valor is not None and (nombre in ATRIBUTOS_RECURSO
                                        or (nombre in ("href", "xlink:href") and tag in ETIQUETAS_HREF)):
                if DE_FUERA.search(valor):
                    self.faltas.append(f"la página pide un recurso de fuera en la línea {linea}, "
                                       f"que la CSP bloquearía: {nombre}=\"{valor}\"")

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)


def cumple_csp(html, css):
    """Para si la página o estilo.css llevan algo que la CSP de web/cabeceras bloquearía.

    La página no lleva JavaScript propio, ni siquiera con nonce: el nonce de la CSP
    es para el script que inyecta Cloudflare. Los <a href> y los content de <meta>
    no cargan nada y no se miran.
    """
    csp = _Csp()
    csp.feed(html)
    csp.close()
    if csp.faltas:
        para(csp.faltas[0])
    if "@import" in css:
        para("estilo.css lleva @import, que la CSP bloquearía")
    for u in re.findall(r"url\(\s*['\"]?([^'\")]*)", css):
        if re.match(r"\s*([a-zA-Z][a-zA-Z0-9+.-]*:|//)", u):
            para(f"estilo.css pide algo de fuera, que la CSP bloquearía: url({u})")


# ---------- Proyectos (D48): la ficha y la foto de GitHub ----------

def lee_json(ruta, que):
    """El JSON de ruta; para si no se puede leer o no es JSON."""
    try:
        return json.loads(ruta.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        para(f"no puedo leer {que}: {e}")


def aviso(texto):
    print(f"::warning::genera.py: {texto}", file=sys.stderr)


def ficha_y_foto(ruta_foto):
    """La ficha de proyectos de documentos y la foto de GitHub, comprobadas con el contrato (D48, #79, #81). Devuelve (ficha, foto), y cualquiera de las dos puede ser None. Sin ficha o sin foto no para: lo dice. Para si una de las dos no cumple el contrato o si la foto no cubre la ficha justo. Los hitos que no cuadran con su épica se avisan y no paran."""
    ruta_ficha = DOCUMENTOS / FICHA
    if not ruta_ficha.is_file():
        print(f"proyectos: documentos no tiene {FICHA.as_posix()}: la sección sale sin la ficha ni el avance de GitHub")
        return None, None
    ficha = lee_json(ruta_ficha, f"la ficha de proyectos ({FICHA.as_posix()})")
    try:
        proyectos.comprueba_ficha(ficha)
    except proyectos.Contrato as e:
        para(f"la ficha de proyectos ({FICHA.as_posix()}) no cumple el contrato de docs/proyectos: {e}")
    if ruta_foto is None or not Path(ruta_foto).is_file():
        aviso("sin foto de GitHub: la sección Proyectos sale sin el avance de GitHub")
        return ficha, None
    foto = lee_json(Path(ruta_foto), "la foto de GitHub")
    try:
        proyectos.comprueba_foto(foto, ficha)
    except proyectos.Contrato as e:
        para(f"la foto de GitHub no cumple el contrato de docs/proyectos: {e}")
    for a in proyectos.cruza(ficha, foto):
        aviso(a)
    return ficha, foto


CAMINO_CRECE = "M2 4 C 30 1, 60 7, 118 4"
TEXTO_ESTADO = {v: k for k, v in proyectos.ESTADOS.items()}   # en-marcha → «En marcha»


def _repo_proyecto(url, foto):
    """La línea de un repositorio: su enlace y, si es de GitHub y hay foto, su última versión."""
    visible = url.removeprefix("https://").rstrip("/")
    cola = ""
    repo = proyectos.repo_github(url)
    if repo and foto is not None:
        v = foto["versiones"].get(repo)
        if v:
            etiqueta = v["etiqueta"]
            enlace = f"https://github.com/{repo}/releases/tag/{urllib.parse.quote(etiqueta)}"
            cola = (f'. Última versión: <a href="{escape(enlace)}">{escape(etiqueta, quote=False)}</a>, '
                    f"del {fecha_larga(v['fecha'])}.")
        else:
            cola = ". Todavía sin versiones publicadas."
    return f'<p class="menor"><a href="{escape(url)}">{escape(visible, quote=False)}</a>{cola}</p>'


def _avance_hito(h, foto):
    """El avance de un hito: la fecha si se alcanzó, o lo hecho de su épica si sigue abierto."""
    if h["alcanzado"]:
        fecha, origen = proyectos.fecha_alcanzado(h, foto)
        dice = "Hecho el" if origen == "github" else "Marcado como hecho el"
        return f'<span class="avance">{dice} {fecha_larga(fecha)}</span>'
    if foto is None:
        return ""
    e = foto["epicas"][h["referencia"]]
    hechas, total = e["hechas"], e["total"]
    if total == 0:
        return '<span class="avance">Sin empezar</span>'
    hecho = (f'<path class="hecho" d="{CAMINO_CRECE}" pathLength="{total}" stroke-dasharray="{hechas} {total}"/>'
             if hechas > 0 else "")
    texto = f"{hechas} de 1 parte hecha" if total == 1 else f"{hechas} de {total} partes hechas"
    return (f'<span class="avance"><svg class="crece" viewBox="0 0 120 8" aria-hidden="true" focusable="false">'
            f'<path class="falta" d="{CAMINO_CRECE}"/>{hecho}</svg>{texto}</span>')


def bloque_proyectos(ficha, foto):
    """El bloque G:proyectos: una ficha por proyecto con sus repositorios y sus hitos, y junto a cada hito lo que dice la foto de GitHub de su épica (D48, #86)."""
    s6, s8, s10 = " " * 6, " " * 8, " " * 10
    if ficha is None:
        lineas = [f'{s6}<p class="menor">Todavía no hay fichas publicadas. Saldrán aquí cuando se firme la primera '
                  f'en el <a href="{GITHUB_DOCUMENTOS}">repositorio documentos</a>.</p>']
        return "\n" + "\n".join(lineas) + "\n      "
    lineas = []
    if foto is None:
        lineas.append(f'{s6}<p class="menor">Esta vez no ha llegado lo publicado en GitHub: los hitos salen sin su avance.</p>')
    if not ficha["proyectos"]:
        lineas.append(f'{s6}<p class="menor">Todavía no hay proyectos públicos.</p>')
    for p in ficha["proyectos"]:
        lineas.append(f'{s6}<article class="proyecto" id="proyecto-{escape(p["id"])}">')
        lineas.append(f'{s8}<h3>{escape(p["nombre"], quote=False)} <span class="fase {escape(p["estado"])}">'
                      f'{escape(TEXTO_ESTADO[p["estado"]], quote=False)}</span></h3>')
        for parrafo in re.split(r"\n\s*\n", p["descripcion"].strip()):
            renglones = [escape(r.strip(), quote=False) for r in parrafo.splitlines() if r.strip()]
            if renglones:
                lineas.append(f'{s8}<p>{"<br>".join(renglones)}</p>')
        for url in p["repositorios"]:
            lineas.append(s8 + _repo_proyecto(url, foto))
        propios = [g for g in map(proyectos.repo_github, p["repositorios"]) if g]
        propietario = propios[0].split("/")[0] if propios else None
        if not p["hitos"]:
            lineas.append(f'{s8}<p class="sin-hitos">Sin hitos todavía: el primero llegará con su primera épica.</p>')
            lineas.append(f"{s6}</article>")
            continue
        lineas.append(f'{s8}<ol class="hitos">')
        for h in p["hitos"]:
            ref = h["referencia"]
            repo_completo, numero = ref.split("#")
            dueno, repo = repo_completo.split("/")
            corta = f"{repo}#{numero}" if dueno == propietario else ref
            enlace = f"https://github.com/{dueno}/{repo}/issues/{numero}"
            clase = "alcanzado" if h["alcanzado"] else "abierto"
            lineas.append(f'{s10}<li class="{clase}"><span class="nombre">{escape(h["nombre"], quote=False)}</span> '
                          f'<a class="ref" href="{escape(enlace)}">{escape(corta, quote=False)}</a>'
                          f"{_avance_hito(h, foto)}</li>")
        lineas.append(f"{s8}</ol>")
        lineas.append(f"{s6}</article>")
    return "\n" + "\n".join(lineas) + "\n      "


# ---------- Montaje ----------

MARCA_G = re.compile(r"(<!--G:([\w-]+)-->)(.*?)(<!--/G:\2-->)", re.S)
LINEA_LLEGA = re.compile(r"\n[ \t]*<!--G:llega-->.*?<!--/G:llega-->", re.S)


def plantilla_vacia(html):
    """La plantilla con todas las marcas vacías (<!--G:x--><!--/G:x-->), sin las líneas «Llega cuando» (las pone con_llega_cuando)."""
    return MARCA_G.sub(lambda m: m.group(1) + m.group(4), LINEA_LLEGA.sub("", html))


def comprobar_plantilla(plantilla, html, ruta):
    """Para si una marca de la plantilla no ha quedado vacía o no está en la página generada (D38, #54)."""
    marcas = MARCA_G.findall(plantilla)
    if not marcas:
        para(f"la plantilla {ruta.name} no tiene ninguna marca <!--G:…-->")
    llenas = [nombre for _, nombre, contenido, _ in marcas if contenido]
    if llenas:
        para(f"la plantilla {ruta.name} lleva contenido en las marcas {', '.join(llenas)}: tienen que quedar vacías")
    faltan = [nombre for _, nombre, _, _ in marcas
              if not re.search(rf"<!--G:{re.escape(nombre)}-->.*?<!--/G:{re.escape(nombre)}-->", html, re.S)]
    if faltan:
        para(f"la marca {', '.join(faltan)} de la plantilla {ruta.name} no está en la página generada")


def main(argv=()):
    opciones = argparse.ArgumentParser(description="Genera el contenido de la página con lo que hay en documentos (D38).")
    opciones.add_argument("--salida", type=Path, default=SALIDA,
                          help="directorio donde escribir index.html, privacidad.html y tarjeta.png (por defecto, web/contenido)")
    opciones.add_argument("--github", type=Path, default=None,
                          help="la foto de los datos públicos de GitHub de la sección Proyectos (D48), la que escribe "
                               "contenido.py foto; sin ella, la sección sale sin el avance de GitHub")
    args = opciones.parse_args(list(argv))
    comprobar_cabeceras()
    ficha, foto = ficha_y_foto(args.github)
    # Sin lotes todavía: unos pocos filamentos, sembrados con el nombre.
    semilla = hashlib.sha256(NOMBRE.encode()).hexdigest()
    red_vacia, n0, reglas_red = red(semilla, BROTES, densa=False)
    titular, _ = manifiesto()
    # La imagen se genera antes de escribir nada: si un invariante para, no queda nada a medias.
    png, crudo = tarjeta(semilla)
    css = css_con_red(css_con_fuentes(ESTILO.read_text(encoding="utf-8")), reglas_red)
    bloques = {
        **bloques_manifiesto(),
        "cambios": cambios(),
        "asuntos": asuntos(),
        "proyectos": bloque_proyectos(ficha, foto),
        "setas": setas(),
        "red": red_vacia,
        "tarjeta": bloque_tarjeta(titular, version_tarjeta(crudo)),
        "pie": pie(),
        "recursos": bloque_recursos(css),
    }
    bloques_privacidad = {"privacidad": privacidad(), "pie": bloques["pie"], "recursos": bloques["recursos"]}
    html = rellenar(PAGINA, bloques)
    html = con_llega_cuando(html)
    html_privacidad = rellenar(PRIVACIDAD, bloques_privacidad)
    plantillas = {}
    for h, ruta in ((html, PAGINA), (html_privacidad, PRIVACIDAD)):
        comprobar_huecos(h)
        comprobar_votos(h, ruta)
        cumple_csp(h, css)
        # Se comprueba antes de escribir nada: si para, no queda nada a medias.
        plantillas[ruta] = plantilla_vacia(ruta.read_text(encoding="utf-8"))
        comprobar_plantilla(plantillas[ruta], h, ruta)
    salida = args.salida
    salida.mkdir(parents=True, exist_ok=True)
    escribe_tarjeta(png, crudo, salida)
    (salida / PAGINA.name).write_text(html, encoding="utf-8")
    (salida / PRIVACIDAD.name).write_text(html_privacidad, encoding="utf-8")
    if foto is not None:
        texto_foto = proyectos.escribe(foto)
        ruta_foto = salida / FOTO
        if not ruta_foto.is_file() or ruta_foto.read_text(encoding="utf-8") != texto_foto:
            ruta_foto.write_text(texto_foto, encoding="utf-8")
    else:
        (salida / FOTO).unlink(missing_ok=True)
    for ruta, plantilla in plantillas.items():
        if ruta.read_text(encoding="utf-8") != plantilla:
            ruta.write_text(plantilla, encoding="utf-8")
    if ESTILO.read_text(encoding="utf-8") != css:
        ESTILO.write_text(css, encoding="utf-8")
    print(f"fuentes: {DOCUMENTOS}\nsalida: {salida}\nfilamentos: {n0}\n{len(html) / 1024:.0f} KB\ntarjeta: {len(png) / 1024:.0f} KB"
          f"\nfoto de GitHub: {'sí' if foto is not None else 'no'}")


def rellenar(ruta, bloques):
    """La plantilla de ruta con cada <!--G:nombre-->…<!--/G:nombre--> escrito de nuevo."""
    html = ruta.read_text(encoding="utf-8")
    for nombre, contenido in bloques.items():
        patron = re.compile(rf"(<!--G:{nombre}-->).*?(<!--/G:{nombre}-->)", re.S)
        if not patron.search(html):
            para(f"falta el hueco {nombre} en {ruta}")
        html = patron.sub(lambda m: m.group(1) + contenido + m.group(2), html)
    return html


if __name__ == "__main__":
    main(sys.argv[1:])
