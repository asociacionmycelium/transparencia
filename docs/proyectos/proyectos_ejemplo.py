#!/usr/bin/env python3
"""Comprobador de referencia del contrato de la sección «Proyectos» (D48, docs/proyectos/README.md).

Mira la forma de la ficha (transparencia/v1/proyectos) y de la foto de GitHub
(transparencia/v1/proyectos-github), y las cruza. Trae también las reglas que el adaptador
aplica al pasar del sistema contable a la ficha: el id que sale del nombre, el estado que sale
de la etapa, los repositorios que salen de la descripción y la referencia que sale del nombre
de un hito. Solo usa la biblioteca estándar.

    python3 proyectos_ejemplo.py FICHA [--foto FOTO]

Sale «OK» (con sus avisos) o el primer error, con código 1.
"""
import argparse
import json
import re
import sys
import unicodedata

ESQUEMA_FICHA = "transparencia/v1/proyectos"
ESQUEMA_FOTO = "transparencia/v1/proyectos-github"

# La etapa del sistema contable (leída en es_ES) y el estado que se publica.
ESTADOS = {
    "Por empezar": "por-empezar",
    "En marcha": "en-marcha",
    "En pausa": "en-pausa",
    "Terminado": "terminado",
    "Cancelado": "cancelado",
}

CLAVES_FICHA = {"esquema", "proyectos"}
CLAVES_PROYECTO = {"id", "nombre", "descripcion", "estado", "repositorios", "hitos"}
CLAVES_HITO = {"nombre", "referencia", "prevista", "alcanzado", "marcado"}
CLAVES_FOTO = {"esquema", "epicas", "versiones"}
CLAVES_EPICA = {"estado", "cerrada", "hechas", "total"}
CLAVES_VERSION = {"etiqueta", "fecha"}

RE_ID = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
RE_FECHA = re.compile(r"^\d{4}-\d{2}-\d{2}$")
RE_REPO_URL = re.compile(r"^https://\S+$")
RE_GITHUB = re.compile(r"^https://github\.com/([A-Za-z0-9-]+/[A-Za-z0-9._-]+)/?$")
RE_REFERENCIA = re.compile(r"^[A-Za-z0-9-]+/[A-Za-z0-9._-]+#[1-9][0-9]*$")
RE_LINEA_REPO = re.compile(r"^Repositorio:\s*(\S+)\s*$")
RE_REF_EN_NOMBRE = re.compile(r"^(.*\S)\s*\(((?:[A-Za-z0-9-]+/)?[A-Za-z0-9._-]+)#([1-9][0-9]*)\)\s*$")


class Contrato(Exception):
    """Algo no cumple el contrato: quien lee el fichero se para."""


# ---------- Del sistema contable a la ficha (lo que hace el adaptador, #80) ----------

def id_de(nombre):
    """El id de un proyecto: el nombre sin tildes, en minúsculas y con guiones."""
    plano = unicodedata.normalize("NFKD", nombre).encode("ascii", "ignore").decode()
    ident = re.sub(r"[^a-z0-9]+", "-", plano.lower()).strip("-")
    if not RE_ID.match(ident):
        raise Contrato(f"el nombre {nombre!r} no da un id válido")
    return ident


def estado_de(etapa):
    if etapa not in ESTADOS:
        raise Contrato(f"la etapa {etapa!r} no está en la tabla de estados")
    return ESTADOS[etapa]


def separa_repositorios(texto):
    """Saca de la descripción (ya en texto plano) sus líneas «Repositorio: …», en orden.

    Devuelve (descripción sin esas líneas, lista de direcciones).
    """
    repos, resto = [], []
    for linea in texto.splitlines():
        m = RE_LINEA_REPO.match(linea.strip())
        if m:
            if not RE_REPO_URL.match(m.group(1)):
                raise Contrato(f"el repositorio {m.group(1)!r} no es una dirección https://")
            repos.append(m.group(1))
        else:
            resto.append(linea.rstrip())
    descripcion = re.sub(r"\n{3,}", "\n\n", "\n".join(resto)).strip()
    return descripcion, repos


def separa_referencia(nombre_hito, repositorios):
    """Separa el nombre de un hito de su referencia final y la completa.

    La forma corta (`votaciones#1`) se completa con el propietario del primer repositorio
    de GitHub del proyecto.
    """
    m = RE_REF_EN_NOMBRE.match(nombre_hito)
    if not m:
        raise Contrato(f"el hito {nombre_hito!r} no acaba con su referencia entre paréntesis")
    nombre, repo, numero = m.groups()
    if "/" not in repo:
        propietarios = [g.group(1).split("/")[0] for g in map(RE_GITHUB.match, repositorios) if g]
        if not propietarios:
            raise Contrato(f"el hito {nombre_hito!r} usa la forma corta y el proyecto no tiene repositorio de GitHub")
        repo = f"{propietarios[0]}/{repo}"
    return nombre, f"{repo}#{numero}"


def repo_github(url):
    """`propietario/repositorio` de una dirección de GitHub, o None si no es de GitHub."""
    m = RE_GITHUB.match(url)
    return m.group(1) if m else None


def escribe(obj):
    """El texto del fichero: claves ordenadas, dos espacios y un salto de línea al final."""
    return json.dumps(obj, ensure_ascii=False, indent=2, sort_keys=True) + "\n"


# ---------- Forma ----------

def _claves(obj, esperadas, donde):
    if not isinstance(obj, dict):
        raise Contrato(f"{donde}: tiene que ser un objeto")
    faltan, sobran = esperadas - obj.keys(), obj.keys() - esperadas
    if faltan:
        raise Contrato(f"{donde}: faltan las claves {sorted(faltan)}")
    if sobran:
        raise Contrato(f"{donde}: sobran las claves {sorted(sobran)}")


def _texto(valor, donde, vacio=False):
    if not isinstance(valor, str) or (not vacio and not valor.strip()):
        raise Contrato(f"{donde}: tiene que ser un texto{'' if vacio else ' no vacío'}")


def _fecha(valor, donde, nula=False):
    if valor is None and nula:
        return
    if not isinstance(valor, str) or not RE_FECHA.match(valor):
        raise Contrato(f"{donde}: tiene que ser una fecha AAAA-MM-DD{' o null' if nula else ''}")


def _entero(valor, donde):
    if not isinstance(valor, int) or isinstance(valor, bool) or valor < 0:
        raise Contrato(f"{donde}: tiene que ser un entero no negativo")


def comprueba_ficha(ficha):
    _claves(ficha, CLAVES_FICHA, "ficha")
    if ficha["esquema"] != ESQUEMA_FICHA:
        raise Contrato(f"ficha: el esquema es {ficha['esquema']!r}, no {ESQUEMA_FICHA!r}")
    if not isinstance(ficha["proyectos"], list):
        raise Contrato("ficha: «proyectos» tiene que ser una lista")
    ids = []
    for i, p in enumerate(ficha["proyectos"]):
        donde = f"proyecto {i}"
        _claves(p, CLAVES_PROYECTO, donde)
        if not isinstance(p["id"], str) or not RE_ID.match(p["id"]):
            raise Contrato(f"{donde}: el id {p['id']!r} no es minúsculas, cifras y guiones")
        donde = f"proyecto {p['id']}"
        ids.append(p["id"])
        _texto(p["nombre"], f"{donde}, nombre")
        _texto(p["descripcion"], f"{donde}, descripción", vacio=True)
        if "<" in p["descripcion"] and re.search(r"<[A-Za-z/]", p["descripcion"]):
            raise Contrato(f"{donde}: la descripción lleva HTML")
        if any(RE_LINEA_REPO.match(l.strip()) for l in p["descripcion"].splitlines()):
            raise Contrato(f"{donde}: la descripción conserva una línea «Repositorio:»")
        if p["estado"] not in ESTADOS.values():
            raise Contrato(f"{donde}: el estado {p['estado']!r} no está en la lista cerrada")
        if not isinstance(p["repositorios"], list):
            raise Contrato(f"{donde}: «repositorios» tiene que ser una lista")
        for r in p["repositorios"]:
            if not isinstance(r, str) or not RE_REPO_URL.match(r):
                raise Contrato(f"{donde}: el repositorio {r!r} no es una dirección https://")
        if not isinstance(p["hitos"], list):
            raise Contrato(f"{donde}: «hitos» tiene que ser una lista")
        for j, h in enumerate(p["hitos"]):
            dh = f"{donde}, hito {j}"
            _claves(h, CLAVES_HITO, dh)
            _texto(h["nombre"], f"{dh}, nombre")
            if not isinstance(h["referencia"], str) or not RE_REFERENCIA.match(h["referencia"]):
                raise Contrato(f"{dh}: la referencia {h['referencia']!r} no es propietario/repositorio#N")
            _fecha(h["prevista"], f"{dh}, prevista", nula=True)
            if not isinstance(h["alcanzado"], bool):
                raise Contrato(f"{dh}: «alcanzado» tiene que ser true o false")
            if h["alcanzado"]:
                _fecha(h["marcado"], f"{dh}, marcado")
            elif h["marcado"] is not None:
                raise Contrato(f"{dh}: no está alcanzado y lleva fecha en «marcado»")
    if ids != sorted(ids):
        raise Contrato("ficha: los proyectos no van ordenados por id")
    if len(set(ids)) != len(ids):
        raise Contrato("ficha: hay ids repetidos")


def referencias(ficha):
    return {h["referencia"] for p in ficha["proyectos"] for h in p["hitos"]}


def repos_github(ficha):
    return {g for p in ficha["proyectos"] for g in map(repo_github, p["repositorios"]) if g}


def comprueba_foto(foto, ficha):
    """La forma de la foto, y que cubre la ficha justo: ni le falta ni le sobra nada."""
    _claves(foto, CLAVES_FOTO, "foto")
    if foto["esquema"] != ESQUEMA_FOTO:
        raise Contrato(f"foto: el esquema es {foto['esquema']!r}, no {ESQUEMA_FOTO!r}")
    if not isinstance(foto["epicas"], dict) or not isinstance(foto["versiones"], dict):
        raise Contrato("foto: «epicas» y «versiones» tienen que ser objetos")
    for ref, e in foto["epicas"].items():
        donde = f"foto, épica {ref}"
        _claves(e, CLAVES_EPICA, donde)
        if e["estado"] not in ("abierta", "cerrada"):
            raise Contrato(f"{donde}: el estado {e['estado']!r} no es abierta ni cerrada")
        if e["estado"] == "cerrada":
            _fecha(e["cerrada"], f"{donde}, cerrada")
        elif e["cerrada"] is not None:
            raise Contrato(f"{donde}: está abierta y lleva fecha de cierre")
        _entero(e["hechas"], f"{donde}, hechas")
        _entero(e["total"], f"{donde}, total")
        if e["hechas"] > e["total"]:
            raise Contrato(f"{donde}: hay más hechas que en total")
    for repo, v in foto["versiones"].items():
        if v is None:
            continue
        donde = f"foto, versión de {repo}"
        _claves(v, CLAVES_VERSION, donde)
        _texto(v["etiqueta"], f"{donde}, etiqueta")
        _fecha(v["fecha"], f"{donde}, fecha")
    for nombre, esperadas, tiene in (("épicas", referencias(ficha), set(foto["epicas"])),
                                     ("versiones", repos_github(ficha), set(foto["versiones"]))):
        if esperadas - tiene:
            raise Contrato(f"foto: le faltan {nombre} de la ficha: {sorted(esperadas - tiene)}")
        if tiene - esperadas:
            raise Contrato(f"foto: tiene {nombre} que no vienen de la ficha: {sorted(tiene - esperadas)}")


def cruza(ficha, foto):
    """Los hitos que no cuadran con su épica. Son avisos: no paran."""
    avisos = []
    for p in ficha["proyectos"]:
        for h in p["hitos"]:
            e = foto["epicas"][h["referencia"]]
            if h["alcanzado"] and e["estado"] == "abierta":
                avisos.append(f"{p['id']}: el hito «{h['nombre']}» está alcanzado y {h['referencia']} sigue abierta")
            elif not h["alcanzado"] and e["estado"] == "cerrada":
                avisos.append(f"{p['id']}: el hito «{h['nombre']}» no está alcanzado y {h['referencia']} está cerrada")
    return avisos


def fecha_alcanzado(hito, foto):
    """La fecha que se publica de un hito alcanzado, y de dónde sale («github» o «marcado»)."""
    if not hito["alcanzado"]:
        return None, None
    e = foto["epicas"].get(hito["referencia"]) if foto else None
    if e and e["cerrada"]:
        return e["cerrada"], "github"
    return hito["marcado"], "marcado"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("ficha")
    ap.add_argument("--foto")
    args = ap.parse_args(argv)
    try:
        with open(args.ficha, encoding="utf-8") as f:
            ficha = json.load(f)
        comprueba_ficha(ficha)
        avisos = []
        if args.foto:
            with open(args.foto, encoding="utf-8") as f:
                foto = json.load(f)
            comprueba_foto(foto, ficha)
            avisos = cruza(ficha, foto)
    except (Contrato, json.JSONDecodeError, OSError) as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 1
    for a in avisos:
        print(f"aviso: {a}")
    print("OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
