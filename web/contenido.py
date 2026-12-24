#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Genera el contenido de la página y lo lleva por su propio canal (D38, #54).

El contenido es lo que genera.py escribe con documentos: index.html, privacidad.html y
tarjeta.png. Se publica aparte del código, en la imagen
ghcr.io/asociacionmycelium/transparencia-contenido, y siempre se genera con la plantilla, el
genera.py y las claves de web/firmantes de la versión que corre en el entorno, nunca con los de
main. Lo llaman los workflows contenido, release-qa y release-prod. Ver web/README.md,
«Regeneración».

Uso:

  python3 web/contenido.py genera
      Modo local, «qué cambiaría»: genera con el código de este árbol y documentos en
      web/contenido/ (no se versiona) y dice qué ficheros cambian respecto a lo que había.
      No publica nada ni lee ningún overlay.

  python3 web/contenido.py genera --codigo DIR --version vX.Y.Z --salida DIR [--overlay F --entorno qa|prod] [--github FOTO]
      Genera con el genera.py, la plantilla y web/firmantes de DIR (la etiqueta de la versión)
      y con documentos en su último commit (MYCELIUM_DOCUMENTOS). Lo hace en un directorio
      temporal y solo lo pasa a --salida si pasa la puerta de firmas. La etiqueta del contenido
      es <versión>-doc<7 primeros caracteres del commit de documentos>. Con --overlay, si el
      overlay del entorno ya declara esa etiqueta, no hay nada que publicar; si no tiene la
      entrada de la imagen de contenido, falla. Si DIR no trae web/contenido.py (una versión
      anterior al canal), lo dice y no publica nada. En $GITHUB_OUTPUT deja publica (true o
      false), etiqueta, documentos (el commit entero) y revision (el commit de DIR).
      Con --github, pasa la foto a genera.py si la versión la entiende (trae web/proyectos.py)
      y documentos tiene la ficha. Entonces la etiqueta es <versión>-doc<7>-gh<7 del SHA-256
      de la foto> y la foto va en el contenido como proyectos-github.json. Si no, lo dice y
      genera sin ella.

  python3 web/contenido.py foto --salida FOTO [--ficha FICHA]
      Toma la foto de los datos públicos de GitHub de la sección Proyectos (D48, #81). De cada
      referencia de hito de la ficha (por defecto, datos/proyectos.json de documentos), saca el
      estado de su épica, el día en que se cerró y lo hecho de sus sub-issues; de cada
      repositorio de GitHub, su última versión. Las fechas, en hora de Madrid. No lleva la hora
      de la toma ni personas: con los mismos datos sale el mismo fichero. El token va en
      GITHUB_TOKEN; sin él, usa la API sin autenticar. Sin ficha, no escribe nada y sale con 0.
      Se para si GitHub responde algo que no es 200 ni 404 (un 403 o un 429 no se reintenta)
      o si la foto no cumple el contrato.

  python3 web/contenido.py lee --overlay F --entorno qa|prod --imagen NOMBRE [--campo newTag|digest]
      Imprime solo el valor de ese campo (por defecto newTag) de la entrada NOMBRE de images:.

  python3 web/contenido.py escribe --overlay F --entorno qa|prod --imagen NOMBRE --etiqueta T --digest D
      Cambia solo las líneas newTag: y digest: de esa entrada, como texto y sin reordenar nada.

lee y escribe fallan con un mensaje claro si el overlay no existe, si la entrada falta o está
repetida, o si le falta newTag o digest. Ningún mensaje dice la ruta del overlay ni el
repositorio que lo guarda: solo «el overlay de qa» o «el overlay de prod».

Puerta de firmas: tienen que estar firmados por una clave de web/firmantes de la versión todos
los commits de documentos que tocan lo que lee la página (manifiesto.md, junta/pendientes.md, privacidad.md y
datos/proyectos.json) y todos los que enseña la tabla de cambios de la página generada. Si alguno no da
«G», se para, dice cuáles y no deja nada en --salida. El squash de un pull request lo firma GitHub: vale
si los commits de ese pull request están firmados y el contenido es el mismo (web/firmas.py). Una clave que se retira no se borra de
web/firmantes: se le pone valid-before con la fecha, y git comprueba cada firma con la fecha del
commit, así que los commits anteriores siguen pasando.

Solo biblioteca estándar.
"""
import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import firmas   # web/firmas.py: qué cambios de documentos valen como firmados
import proyectos   # web/proyectos.py: el contrato de la sección Proyectos (D48, #79)

AQUI = Path(__file__).resolve().parent
RAIZ = AQUI.parent
SALIDA = AQUI / "contenido"        # la del modo local (en .gitignore)
IMAGEN_CONTENIDO = "ghcr.io/asociacionmycelium/transparencia-contenido"
FICHEROS = ("index.html", "privacidad.html", "tarjeta.png")
FOTO = "proyectos-github.json"   # la foto de GitHub, en el contenido junto a FICHEROS si se generó con ella (#81)
FICHA = "datos/proyectos.json"   # la ficha de proyectos, en documentos (D48)
API_GITHUB = "https://api.github.com"
MADRID = "Europe/Madrid"
# Lo que lee la página de documentos: cada commit que los toca tiene que estar firmado.
FUENTES = ("manifiesto.md", "junta/pendientes.md", "privacidad.md", "datos/proyectos.json")
ENLACE_CAMBIO = re.compile(r"https://github\.com/asociacionmycelium/documentos/commit/([0-9a-f]{40})")
ENTORNOS = ("qa", "prod")
VERSION = re.compile(r"v\d+\.\d+\.\d+")
ETIQUETA = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.-]{0,127}")   # una etiqueta OCI válida
DIGEST = re.compile(r"sha256:[0-9a-f]{64}")
CAMPOS = ("newTag", "digest")


def para(mensaje, codigo=1):
    print(f"::error::contenido.py: {mensaje}", file=sys.stderr)
    raise SystemExit(codigo)


def documentos():
    """El repositorio documentos: MYCELIUM_DOCUMENTOS o el de al lado, como en genera.py."""
    return Path(os.environ.get("MYCELIUM_DOCUMENTOS", RAIZ.parent / "documentos")).resolve()


def git(directorio, *args, config=(), que="git"):
    """Lanza git en directorio y devuelve su salida; para si falla."""
    opciones = [x for c in config for x in ("-c", c)]
    try:
        r = subprocess.run(["git", *opciones, "-C", str(directorio), *args], capture_output=True, text=True)
    except FileNotFoundError:
        para("no encuentro git")
    if r.returncode != 0:
        para(f"git {args[0]} ha fallado en {que}: {r.stderr.strip()}")
    return r.stdout


def salida_github(**pares):
    """Añade cada par a $GITHUB_OUTPUT, si existe."""
    fichero = os.environ.get("GITHUB_OUTPUT")
    if fichero:
        with open(fichero, "a", encoding="utf-8") as f:
            for clave, valor in pares.items():
                f.write(f"{clave}={valor}\n")


# ---------- Overlay (kustomization.yaml) ----------

ENTRADA = re.compile(r"^(?P<sangria> *)- +name: *(?P<nombre>[^\s#]+) *(#.*)?$")
CAMPO = re.compile(r"^(?P<sangria> *)(?P<clave>[A-Za-z]+):(?P<resto>.*)$")
VALOR = re.compile(r"""^(?P<antes> *)(?P<valor>"[^"]*"|'[^']*'|[^\s#"']\S*)?(?P<despues> *(?:#.*)?)$""")


def sin_comillas(valor):
    if len(valor) >= 2 and valor[0] == valor[-1] and valor[0] in "\"'":
        return valor[1:-1]
    return valor


def leer_overlay(ruta, entorno):
    try:
        return Path(ruta).read_text(encoding="utf-8")
    except FileNotFoundError:
        para(f"no encuentro el overlay de {entorno}")
    except OSError as e:
        para(f"no puedo leer el overlay de {entorno}: {e.strerror}")


def entradas(lineas, imagen):
    """(inicio, fin, columna de las claves) de cada entrada de images: que se llama imagen."""
    encontradas, dentro = [], False
    for i, linea in enumerate(lineas):
        limpia = linea.strip()
        if re.match(r"^images: *(#.*)?$", linea):
            dentro = True
            continue
        if not dentro or not limpia or limpia.startswith("#"):
            continue
        if not linea.startswith((" ", "-")):
            dentro = False      # otra clave de primer nivel: se acaba images:
            continue
        m = ENTRADA.match(linea)
        if not m:
            continue
        columna = len(m.group("sangria"))
        fin = i + 1
        while fin < len(lineas):
            siguiente = lineas[fin]
            if siguiente.strip() and not siguiente.strip().startswith("#"):
                if len(siguiente) - len(siguiente.lstrip(" ")) <= columna:
                    break
            fin += 1
        if sin_comillas(m.group("nombre")) == imagen:
            encontradas.append((i, fin, linea.index("name:")))
    return encontradas


def campos(lineas, entorno, imagen):
    """{campo: (índice de la línea, VALOR casado)} de newTag y digest en la única entrada de imagen."""
    encontradas = entradas(lineas, imagen)
    if not encontradas:
        para(f"el overlay de {entorno} no tiene la entrada de {imagen} en images:")
    if len(encontradas) > 1:
        para(f"el overlay de {entorno} tiene la entrada de {imagen} repetida ({len(encontradas)} veces)")
    inicio, fin, columna = encontradas[0]
    vistos = {}
    for k in range(inicio + 1, fin):
        m = CAMPO.match(lineas[k])
        if not m or len(m.group("sangria")) != columna or m.group("clave") not in CAMPOS:
            continue
        clave = m.group("clave")
        if clave in vistos:
            para(f"la entrada de {imagen} del overlay de {entorno} repite {clave}")
        v = VALOR.match(m.group("resto"))
        if not v or not v.group("valor"):
            para(f"la entrada de {imagen} del overlay de {entorno} tiene {clave} sin un valor que se pueda leer")
        vistos[clave] = (k, m, v)
    for clave in CAMPOS:
        if clave not in vistos:
            para(f"a la entrada de {imagen} del overlay de {entorno} le falta {clave}")
    return vistos


def valor_overlay(ruta, entorno, imagen, campo):
    lineas = leer_overlay(ruta, entorno).split("\n")
    _, _, v = campos(lineas, entorno, imagen)[campo]
    return sin_comillas(v.group("valor"))


def cmd_lee(a):
    print(valor_overlay(a.overlay, a.entorno, a.imagen, a.campo))
    return 0


def cmd_escribe(a):
    if not a.imagen:
        para("falta el nombre de la imagen")
    if not ETIQUETA.fullmatch(a.etiqueta or ""):
        para(f"la etiqueta «{a.etiqueta}» no es una etiqueta válida")
    if not DIGEST.fullmatch(a.digest or ""):
        para(f"el digest «{a.digest}» no es sha256: con 64 caracteres hexadecimales")
    texto = leer_overlay(a.overlay, a.entorno)
    lineas = texto.split("\n")
    for clave, nuevo in (("newTag", a.etiqueta), ("digest", a.digest)):
        k, m, v = campos(lineas, a.entorno, a.imagen)[clave]
        viejo = v.group("valor")
        comilla = viejo[0] if viejo[0] in "\"'" else ""
        lineas[k] = (f"{m.group('sangria')}{clave}:{v.group('antes')}"
                     f"{comilla}{nuevo}{comilla}{v.group('despues')}")
    nuevo_texto = "\n".join(lineas)
    if nuevo_texto != texto:
        try:
            Path(a.overlay).write_text(nuevo_texto, encoding="utf-8")
        except OSError as e:
            para(f"no puedo escribir el overlay de {a.entorno}: {e.strerror}")
    print(f"el overlay de {a.entorno}: {a.imagen} → {a.etiqueta} ({a.digest})")
    return 0


# ---------- Foto de GitHub (D48, #81) ----------

def dia_en_madrid(iso):
    """El día AAAA-MM-DD en hora de Madrid de una fecha ISO 8601 de GitHub."""
    try:
        zona = ZoneInfo(MADRID)
    except ZoneInfoNotFoundError:
        para("el sistema no tiene la zona horaria Europe/Madrid")
    try:
        momento = datetime.fromisoformat(iso.replace("Z", "+00:00"))
    except (AttributeError, ValueError):
        para(f"GitHub ha dado una fecha que no entiendo: {iso!r}")
    if momento.tzinfo is None:
        para(f"GitHub ha dado una fecha que no entiendo: {iso!r}")
    return momento.astimezone(zona).date().isoformat()


def pide_github(ruta):
    """GET a la API pública de GitHub; devuelve (estado, cuerpo). Un 404 da (404, None); otro error para, sin reintentar."""
    cabeceras = {
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "transparencia-contenido",
    }
    token = os.environ.get("GITHUB_TOKEN")
    if token:
        cabeceras["Authorization"] = f"Bearer {token}"
    peticion = urllib.request.Request(API_GITHUB + ruta, headers=cabeceras)
    try:
        with urllib.request.urlopen(peticion, timeout=30) as r:
            return r.status, json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return 404, None
        para(f"GitHub ha respondido {e.code} a {ruta}: no se toma la foto (no se reintenta)")
    except (urllib.error.URLError, TimeoutError, ValueError) as e:
        para(f"no he podido leer {ruta} de GitHub: {e}")


def toma_foto(ficha, pide):
    """La foto de GitHub de la ficha (contrato de docs/proyectos): de cada referencia, su épica; de cada repositorio de GitHub, su última versión. Solo copia los campos del contrato: ni personas, ni títulos, ni la hora. Se comprueba con comprueba_foto antes de devolverla."""
    epicas = {}
    for ref in sorted(proyectos.referencias(ficha)):
        repo, numero = ref.split("#")
        estado, issue = pide(f"/repos/{repo}/issues/{numero}")
        if estado != 200 or not isinstance(issue, dict):
            para(f"la épica {ref} no está en GitHub, o no es pública")
        resumen = issue.get("sub_issues_summary")
        if (issue.get("state") not in ("open", "closed") or not isinstance(resumen, dict)
                or "completed" not in resumen or "total" not in resumen):
            para(f"GitHub no da el estado o el resumen de sub-issues de {ref}")
        cerrada = issue.get("state") == "closed"
        if cerrada and not issue.get("closed_at"):
            para(f"GitHub no da la fecha de cierre de {ref}")
        epicas[ref] = {
            "estado": "cerrada" if cerrada else "abierta",
            "cerrada": dia_en_madrid(issue["closed_at"]) if cerrada else None,
            "hechas": resumen["completed"],
            "total": resumen["total"],
        }
    versiones = {}
    for repo in sorted(proyectos.repos_github(ficha)):
        estado, version = pide(f"/repos/{repo}/releases/latest")
        if estado == 404:
            estado_repo, _ = pide(f"/repos/{repo}")
            if estado_repo != 200:
                para(f"el repositorio {repo} no está en GitHub, o no es público")
            versiones[repo] = None
            continue
        if not isinstance(version, dict) or "tag_name" not in version or "published_at" not in version:
            para(f"GitHub no da la etiqueta o la fecha de la última versión de {repo}")
        versiones[repo] = {"etiqueta": version["tag_name"], "fecha": dia_en_madrid(version["published_at"])}
    foto = {"esquema": proyectos.ESQUEMA_FOTO, "epicas": epicas, "versiones": versiones}
    try:
        proyectos.comprueba_foto(foto, ficha)
    except proyectos.Contrato as e:
        para(f"la foto de GitHub no cumple el contrato de docs/proyectos: {e}")
    return foto


def huella_foto(ruta):
    """Los 7 primeros caracteres del SHA-256 de la foto tal como la guarda genera.py (normalizada)."""
    try:
        texto = proyectos.escribe(json.loads(Path(ruta).read_text(encoding="utf-8")))
    except (OSError, ValueError) as e:
        para(f"no puedo leer la foto de GitHub: {e}")
    return hashlib.sha256(texto.encode("utf-8")).hexdigest()[:7]


def foto_que_usa(github, codigo, docs, version):
    """La foto con la que se genera, o None; si no la usa, dice por qué."""
    if github is None:
        return None
    if not Path(github).is_file():
        print(f"::warning::contenido.py: no hay foto de GitHub en {github}: se genera sin el avance de GitHub")
        return None
    if not (codigo / "web" / "proyectos.py").is_file():
        print(f"la versión {version or 'de este árbol'} es anterior a la foto de GitHub: se genera sin ella")
        return None
    if not (docs / FICHA).is_file():
        print(f"documentos no tiene la ficha de proyectos ({FICHA}): se genera sin la foto de GitHub")
        return None
    return Path(github).resolve()


def cmd_foto(a):
    salida = Path(a.salida)
    ruta = Path(a.ficha) if a.ficha else documentos() / FICHA
    if not ruta.is_file():
        salida.unlink(missing_ok=True)
        print(f"no hay ficha de proyectos ({FICHA}): no hay foto que tomar")
        return 0
    try:
        ficha = json.loads(ruta.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        para(f"no puedo leer la ficha de proyectos: {e}")
    try:
        proyectos.comprueba_ficha(ficha)
    except proyectos.Contrato as e:
        para(f"la ficha de proyectos no cumple el contrato de docs/proyectos: {e}")
    foto = toma_foto(ficha, pide_github)
    salida.parent.mkdir(parents=True, exist_ok=True)
    salida.write_text(proyectos.escribe(foto), encoding="utf-8")
    print(f"foto de GitHub: {len(foto['epicas'])} épicas y {len(foto['versiones'])} repositorios, "
          f"{'con' if os.environ.get('GITHUB_TOKEN') else 'sin'} token")
    return 0


# ---------- Puerta de firmas ----------

def puerta(docs, firmantes, html):
    """Los (commit, estado) de documentos que la página enseña o usa y no están firmados con una clave de firmantes,
    ni ellos ni, si son el squash de un pull request, los commits de este (firmas.comprueba).
    Con --full-history: también los commits de una rama que entró con un merge, aunque su cambio no sobreviviera, y el propio merge si cambia alguna fuente respecto a un padre."""
    config = (f"gpg.ssh.allowedSignersFile={firmantes}", "log.showSignature=false")
    formato = "--format=%H%x1f%G?"
    estados = {}
    salida = git(docs, "log", "--full-history", formato, "--", *FUENTES, config=config, que="documentos")
    tabla = list(dict.fromkeys(ENLACE_CAMBIO.findall(html)))
    if not tabla:
        para("la página generada no enlaza ningún cambio de documentos: la puerta de firmas no tiene qué mirar")
    salida += git(docs, "log", "--no-walk=unsorted", formato, *tabla, "--", config=config, que="documentos")
    for linea in salida.splitlines():
        if linea.strip():
            h, estado = linea.split("\x1f", 1)
            estados[h] = estado
    try:
        estados = firmas.comprueba(docs, firmantes, estados)
    except firmas.ErrorFirmas as e:
        para(f"puerta de firmas: no se han podido comprobar las firmas de documentos: {e}. No se publica nada.")
    return [(h, e) for h, e in estados.items() if e != "G"]


def vacia(salida):
    for nombre in FICHEROS:
        (salida / nombre).unlink(missing_ok=True)
    (salida / FOTO).unlink(missing_ok=True)


def generar(codigo, docs, salida, foto=None):
    """Genera en un temporal con el genera.py de codigo, pasa la puerta y lo copia a salida.

    Devuelve lo que había antes en salida ({fichero: bytes o None}).
    """
    genera = codigo / "web" / "genera.py"
    firmantes = codigo / "web" / "firmantes"
    if not genera.is_file():
        para("el código no trae web/genera.py")
    if not firmantes.is_file():
        para("el código no trae web/firmantes: sin claves no hay puerta de firmas")
    with tempfile.TemporaryDirectory(prefix="contenido-") as tmp:
        tmp = Path(tmp)
        # genera.py solo reescribe la tarjeta si cambian sus píxeles: se le da la que ya hay.
        if (salida / "tarjeta.png").is_file():
            shutil.copyfile(salida / "tarjeta.png", tmp / "tarjeta.png")
        orden = [sys.executable, "-B", str(genera), "--salida", str(tmp)]
        if foto is not None:
            orden += ["--github", str(foto)]
        r = subprocess.run(orden, env=dict(os.environ, MYCELIUM_DOCUMENTOS=str(docs)))
        if r.returncode != 0:
            print(f"::error::contenido.py: genera.py ha fallado (código {r.returncode}); no se publica nada",
                  file=sys.stderr)
            raise SystemExit(r.returncode)
        faltan = [n for n in FICHEROS if not (tmp / n).is_file()]
        if faltan:
            para(f"genera.py no ha escrito {', '.join(faltan)}")
        if foto is not None:
            if not (tmp / FOTO).is_file():
                para("genera.py no ha guardado la foto de GitHub en el contenido")
            if hashlib.sha256((tmp / FOTO).read_bytes()).hexdigest()[:7] != huella_foto(foto):
                para("la foto de GitHub que guarda genera.py no es la que se le ha pasado")
        malas = puerta(docs, firmantes, (tmp / "index.html").read_text(encoding="utf-8"))
        if malas:
            vacia(salida)
            lista = ", ".join(f"{h[:7]} ({estado})" for h, estado in malas)
            para(f"puerta de firmas: estos cambios de documentos no están firmados con una clave de "
                 f"web/firmantes: {lista}. No se publica nada.")
        salida.mkdir(parents=True, exist_ok=True)
        antes = {n: (salida / n).read_bytes() if (salida / n).is_file() else None for n in (*FICHEROS, FOTO)}
        for nombre in FICHEROS:
            shutil.copyfile(tmp / nombre, salida / nombre)
        if (tmp / FOTO).is_file():
            shutil.copyfile(tmp / FOTO, salida / FOTO)
        else:
            (salida / FOTO).unlink(missing_ok=True)
    return antes


def cmd_genera(a):
    local = a.version is None
    if (a.overlay is None) != (a.entorno is None):
        para("--overlay y --entorno van juntos")
    if local and a.overlay is not None:
        para("--overlay va con --version: el modo local no publica nada")
    if not local and not VERSION.fullmatch(a.version):
        para(f"la versión «{a.version}» no es vX.Y.Z")
    if not local and a.salida is None:
        para("con --version hace falta --salida")
    codigo = Path(a.codigo).resolve() if a.codigo else RAIZ
    salida = Path(a.salida).resolve() if a.salida else SALIDA
    docs = documentos()

    if not local and not (codigo / "web" / "contenido.py").is_file():
        donde = f" de {a.entorno}" if a.entorno else ""
        print(f"la versión {a.version}{donde} es anterior al canal de contenido: nada que publicar")
        salida_github(publica="false")
        return 0
    foto = foto_que_usa(a.github, codigo, docs, a.version)

    if local:
        antes = generar(codigo, docs, salida, foto)
        despues = {n: (salida / n).read_bytes() if (salida / n).is_file() else None for n in (*FICHEROS, FOTO)}
        cambian = [n for n in (*FICHEROS, FOTO) if antes[n] != despues[n]]
        for nombre in cambian:
            if despues[nombre] is None:
                print(f"quitado: {nombre}")
            else:
                print(f"{'nuevo' if antes[nombre] is None else 'cambia'}: {nombre}")
        if not cambian:
            print(f"nada cambia en {salida}")
        print("modo local: no se publica nada")
        return 0

    cabeza = git(docs, "rev-parse", "HEAD", que="documentos").strip()
    revision = git(codigo, "rev-parse", "HEAD", que="el código de la versión").strip()
    etiqueta = f"{a.version}-doc{cabeza[:7]}" + (f"-gh{huella_foto(foto)}" if foto else "")
    datos = dict(etiqueta=etiqueta, documentos=cabeza, revision=revision)
    if a.overlay is not None:
        # Antes de generar: si falta la entrada, falla en rojo sin hacer nada más.
        actual = valor_overlay(a.overlay, a.entorno, IMAGEN_CONTENIDO, "newTag")
        if actual == etiqueta:
            # La generación es determinista y la etiqueta dice versión y commit de documentos.
            print(f"{a.entorno}: sin cambios ({etiqueta})")
            salida_github(publica="false", **datos)
            return 0
    generar(codigo, docs, salida, foto)
    print(f"contenido {etiqueta}: firmas comprobadas, listo para publicar")
    salida_github(publica="true", **datos)
    return 0


def main(argv=None):
    p = argparse.ArgumentParser(description="Genera el contenido de la página y lo lleva al overlay (D38).")
    sub = p.add_subparsers(dest="orden", required=True)

    g = sub.add_parser("genera", help="genera el contenido con el código de una versión")
    g.add_argument("--codigo", help="árbol del código (por defecto, este repositorio)")
    g.add_argument("--version", help="vX.Y.Z; sin ella, modo local")
    g.add_argument("--salida", help="directorio del contenido (en modo local, web/contenido)")
    g.add_argument("--overlay", help="kustomization.yaml del entorno")
    g.add_argument("--entorno", choices=ENTORNOS)
    g.add_argument("--github", help="la foto de GitHub (la de la orden foto) que se pasa a genera.py --github (D48, #81)")
    g.set_defaults(funcion=cmd_genera)

    f = sub.add_parser("foto", help="toma la foto de los datos públicos de GitHub de la ficha de proyectos (D48, #81)")
    f.add_argument("--salida", required=True, help="el fichero de la foto")
    f.add_argument("--ficha", help="por defecto, datos/proyectos.json de documentos")
    f.set_defaults(funcion=cmd_foto)

    for nombre, funcion in (("lee", cmd_lee), ("escribe", cmd_escribe)):
        s = sub.add_parser(nombre)
        s.add_argument("--overlay", required=True)
        s.add_argument("--entorno", required=True, choices=ENTORNOS)
        s.add_argument("--imagen", required=True)
        if nombre == "lee":
            s.add_argument("--campo", choices=CAMPOS, default="newTag")
        else:
            s.add_argument("--etiqueta", required=True)
            s.add_argument("--digest", required=True)
        s.set_defaults(funcion=funcion)

    a = p.parse_args(argv)
    return a.funcion(a)


if __name__ == "__main__":
    sys.exit(main())
