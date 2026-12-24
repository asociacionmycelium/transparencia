#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Adaptador de proyectos: del sistema contable a la ficha pública (D4, D44, D48).

Es el primer adaptador del agente publicador. Lee del sistema contable (Odoo 19, por su API
JSON-2) los proyectos activos con la etiqueta «publico» y sus hitos, pide solo los campos del
contrato y escribe la ficha transparencia/v1/proyectos. El contrato y sus reglas están en
docs/proyectos/README.md y docs/proyectos/proyectos_ejemplo.py, que aquí se reutilizan.
La ficha se comprueba con el contrato antes de escribirla. Cuando llegue el agente, solo
cambia el transporte. Solo usa la biblioteca estándar.

La dirección, la base de datos y la clave llegan por las variables de entorno ODOO_URL,
ODOO_BD y ODOO_CLAVE (la clave es de un usuario de solo lectura).

    python3 agente/adaptador_proyectos.py [--salida FICHERO]

Sin --salida, escribe la ficha en la salida estándar. Si algo no cuadra, sale con
«ERROR: …» y código 1, y no deja ningún fichero.
"""
import argparse
import html.parser
import json
import os
import re
import sys
import tempfile
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
if str(RAIZ / "docs" / "proyectos") not in sys.path:
    sys.path.insert(0, str(RAIZ / "docs" / "proyectos"))

import proyectos_ejemplo as contrato  # noqa: E402

# Los campos que se piden al sistema contable: los del contrato (#79) y ninguno más.
# Nunca tareas, personas asignadas, seguidores, partes de horas ni autores.
CAMPOS_PROYECTO = ("name", "description", "stage_id", "milestone_ids")
CAMPOS_HITO = ("name", "deadline", "is_reached", "reached_date", "sequence")

ETIQUETA = "publico"
CONTEXTO = {"lang": "es_ES"}
DOMINIO = [["active", "=", True], ["tag_ids.name", "=", ETIQUETA]]

USER_AGENT = "transparencia-agente-proyectos"
HOSTS_LOCALES = {"localhost", "127.0.0.1", "::1"}


class ErrorOdoo(Exception):
    """Falla la configuración o el transporte con el sistema contable."""


# ---------- De HTML a texto plano ----------

BLOQUES = {
    "p", "div", "section", "article", "h1", "h2", "h3", "h4", "h5", "h6",
    "blockquote", "pre", "ul", "ol", "table", "tr", "hr",
}
SALTOS = {"br", "li"}
IGNORADAS = {"script", "style"}


class _Texto(html.parser.HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.trozos = []
        self.ignorando = 0

    def handle_starttag(self, tag, attrs):
        if tag in IGNORADAS:
            self.ignorando += 1
        elif tag in BLOQUES:
            self.trozos.append("\n\n")
        elif tag in SALTOS:
            self.trozos.append("\n")

    def handle_endtag(self, tag):
        if tag in IGNORADAS:
            self.ignorando = max(0, self.ignorando - 1)
        elif tag in BLOQUES:
            self.trozos.append("\n\n")

    def handle_data(self, data):
        if not self.ignorando:
            # Los saltos dentro del HTML son espacios: las líneas las marcan las etiquetas.
            self.trozos.append(re.sub(r"\s+", " ", data))


def texto_plano(html_texto):
    """La descripción del sistema contable (HTML) en texto plano, por párrafos."""
    if not html_texto:
        return ""
    p = _Texto()
    p.feed(html_texto)
    p.close()
    lineas = [re.sub(r"\s+", " ", l).strip() for l in "".join(p.trozos).split("\n")]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lineas)).strip()


# ---------- Del sistema contable a la ficha ----------

def exporta(llama):
    """La ficha de proyectos. `llama(modelo, metodo, cuerpo)` es el transporte."""
    proyectos = llama("project.project", "search_read",
                      {"domain": DOMINIO, "fields": list(CAMPOS_PROYECTO), "context": CONTEXTO})
    if not isinstance(proyectos, list):
        raise ErrorOdoo("el sistema contable no devolvió una lista de proyectos")

    ids = sorted({i for r in proyectos for i in (r["milestone_ids"] or [])})
    hitos = {}
    if ids:
        leidos = llama("project.milestone", "read",
                       {"ids": ids, "fields": list(CAMPOS_HITO), "context": CONTEXTO})
        if not isinstance(leidos, list):
            raise ErrorOdoo("el sistema contable no devolvió una lista de hitos")
        hitos = {h["id"]: h for h in leidos}
        for i in ids:
            if i not in hitos:
                raise ErrorOdoo(f"el sistema contable no devolvió el hito {i}")

    salida = []
    for r in proyectos:
        nombre = r["name"]
        descripcion, repositorios = contrato.separa_repositorios(texto_plano(r["description"]))
        if not r["stage_id"]:
            raise contrato.Contrato(f"el proyecto {nombre!r} no tiene etapa en el sistema contable")
        estado = contrato.estado_de(r["stage_id"][1])
        suyos = sorted((hitos[i] for i in set(r["milestone_ids"] or [])),
                       key=lambda h: (h["sequence"], h["name"], h["id"]))
        lista = []
        for h in suyos:
            try:
                nombre_hito, referencia = contrato.separa_referencia(h["name"], repositorios)
            except contrato.Contrato as e:
                raise contrato.Contrato(f"proyecto {nombre!r}: {e}") from None
            alcanzado = bool(h["is_reached"])
            lista.append({
                "nombre": nombre_hito,
                "referencia": referencia,
                "prevista": h["deadline"] or None,
                "alcanzado": alcanzado,
                "marcado": (h["reached_date"] or None) if alcanzado else None,
            })
        salida.append({
            "id": contrato.id_de(nombre),
            "nombre": nombre,
            "descripcion": descripcion,
            "estado": estado,
            "repositorios": repositorios,
            "hitos": lista,
        })

    ficha = {
        "esquema": contrato.ESQUEMA_FICHA,
        "proyectos": sorted(salida, key=lambda p: p["id"]),
    }
    contrato.comprueba_ficha(ficha)
    return ficha


# ---------- Transporte (JSON-2 de Odoo 19) ----------

def conexion(url, bd, clave, timeout=30):
    """Un `llama` que habla con el sistema contable por HTTP. La clave no sale en ningún mensaje."""
    base = url.rstrip("/")
    cabeceras = {
        "Authorization": f"bearer {clave}",
        "Content-Type": "application/json; charset=utf-8",
        "X-Odoo-Database": bd,
        "User-Agent": USER_AGENT,
    }

    def llama(modelo, metodo, cuerpo):
        peticion = urllib.request.Request(
            f"{base}/json/2/{modelo}/{metodo}",
            data=json.dumps(cuerpo).encode("utf-8"),
            headers=cabeceras,
            method="POST",
        )
        try:
            with urllib.request.urlopen(peticion, timeout=timeout) as respuesta:
                return json.loads(respuesta.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            codigo = e.code
            message = ""
            try:
                error = json.loads(e.read().decode("utf-8"))
                if isinstance(error, dict) and isinstance(error.get("message"), str):
                    message = error["message"]
            except (OSError, ValueError):
                pass
            finally:
                e.close()
            texto = f"el sistema contable respondió {codigo} en {modelo}/{metodo}: {message}"
            if codigo == 401:
                texto += ": la clave no vale o ha caducado"
            raise ErrorOdoo(texto) from None
        except urllib.error.URLError as e:
            raise ErrorOdoo(f"no llego al sistema contable: {e.reason}") from None
        except (TimeoutError, OSError) as e:
            raise ErrorOdoo(f"no llego al sistema contable: {e}") from None
        except ValueError:
            raise ErrorOdoo(f"el sistema contable no devolvió JSON en {modelo}/{metodo}") from None

    return llama


def configura(entorno=os.environ):
    """El transporte a partir de ODOO_URL, ODOO_BD y ODOO_CLAVE."""
    valores = {}
    for nombre in ("ODOO_URL", "ODOO_BD", "ODOO_CLAVE"):
        valor = entorno.get(nombre, "")
        if not valor:
            raise ErrorOdoo(f"falta la variable de entorno {nombre}")
        valores[nombre] = valor
    url = valores["ODOO_URL"]
    partes = urllib.parse.urlsplit(url)
    host = partes.hostname or ""
    valida = (partes.scheme == "https" and host) or (partes.scheme == "http" and host in HOSTS_LOCALES)
    if not valida:
        raise ErrorOdoo("ODOO_URL tiene que ser https:// (o http:// a una dirección local)")
    return conexion(url, valores["ODOO_BD"], valores["ODOO_CLAVE"])


# ---------- Orden ----------

def _escribe_fichero(destino, texto):
    """Crea la carpeta si no existe, escribe en un temporal del mismo directorio y lo cambia de golpe."""
    destino = Path(destino)
    temporal = None
    try:
        destino.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile("w", encoding="utf-8", newline="", dir=destino.parent,
                                         prefix=f".{destino.name}.", suffix=".tmp",
                                         delete=False) as f:
            temporal = f.name
            f.write(texto)
        os.replace(temporal, destino)
    except BaseException:
        if temporal and os.path.exists(temporal):
            os.unlink(temporal)
        raise


def main(argv=None, llama=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--salida", metavar="FICHERO",
                    help="dónde escribir la ficha (sin esto, a la salida estándar)")
    args = ap.parse_args(argv)
    try:
        if llama is None:
            llama = configura()
        ficha = exporta(llama)
        texto = contrato.escribe(ficha)
        if args.salida:
            _escribe_fichero(args.salida, texto)
        else:
            sys.stdout.write(texto)
    except (contrato.Contrato, ErrorOdoo) as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 1
    except OSError as e:
        print(f"ERROR: no se pudo escribir la ficha: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
