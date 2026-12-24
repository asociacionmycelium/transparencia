"""Las firmas de los cambios de documentos: las usan la tabla de genera.py y la puerta de contenido.py.

Un cambio vale si lo firma una clave de web/firmantes. En documentos los cambios entran por pull
request con squash, y ese commit no lo firma quien hizo el cambio: lo firma GitHub. Esa firma solo
dice que alguien con permiso pulsó el botón, así que no se da por buena. Un squash vale si:

  1. su asunto acaba en «(#N)», el número de su pull request, como lo pone GitHub;
  2. todos los commits de ese pull request que no estaban ya en main los firma una clave de
     web/firmantes; y
  3. su contenido es, byte a byte, el de unir esos commits al commit anterior de main.

Los commits de un pull request siguen en GitHub como refs/pull/N/head aunque se borre su rama. Se
piden a la dirección pública de documentos y no a origin, que puede ser un clon local sin ellos, y
sin credenciales. No se crea ninguna referencia en el repositorio de quien lo lanza.

Límite: el mensaje del squash no va firmado por nadie más que GitHub. Se comprueba el contenido del
cambio, no su asunto.

Solo biblioteca estándar. Necesita git 2.38 o posterior (git merge-tree --write-tree).
"""
import os
import re
import subprocess

DOCUMENTOS_GITHUB = "https://github.com/asociacionmycelium/documentos.git"
NUMERO_PR = re.compile(r"\(#([1-9]\d*)\)$")


class ErrorFirmas(Exception):
    """No se ha podido comprobar (sin red, git ha fallado). No es lo mismo que una firma mala."""


def _git(docs, *args, config=(), vale=(0,)):
    """Lanza git en docs y devuelve (código, salida); ErrorFirmas si el código no está en vale."""
    opciones = [x for c in config for x in ("-c", c)]
    try:
        r = subprocess.run(["git", *opciones, "-C", str(docs), *args], capture_output=True, text=True,
                           timeout=120, env=dict(os.environ, GIT_TERMINAL_PROMPT="0"))
    except FileNotFoundError:
        raise ErrorFirmas("no encuentro git") from None
    except subprocess.TimeoutExpired:
        raise ErrorFirmas(f"git {args[0]} no ha contestado a tiempo") from None
    if r.returncode not in vale:
        raise ErrorFirmas(f"git {args[0]} ha fallado: {r.stderr.strip()}")
    return r.returncode, r.stdout


def _cabezas(docs, numeros):
    """{número: commit} de los pull requests de documentos que existen, con sus commits ya en docs."""
    refs = {f"refs/pull/{n}/head": n for n in sorted(numeros)}
    cabezas = {}
    for linea in _git(docs, "ls-remote", DOCUMENTOS_GITHUB, *refs)[1].splitlines():
        commit, ref = linea.split("\t", 1)
        if ref in refs:
            cabezas[refs[ref]] = commit
    if cabezas:
        _git(docs, "fetch", "-q", "--no-tags", "--no-write-fetch-head", "--no-recurse-submodules",
             DOCUMENTOS_GITHUB, *(f"refs/pull/{n}/head" for n in cabezas))
    return cabezas


def _es_squash_firmado(docs, config, padres, arbol, cabeza):
    """Si el commit con esos padres y ese árbol es el squash de cabeza y todo lo que trae va firmado."""
    if len(padres) != 1:
        return False
    padre = padres[0]
    firmas = _git(docs, "log", "--format=%G?", f"{padre}..{cabeza}", "--", config=config)[1].split()
    if not firmas or set(firmas) != {"G"}:
        return False
    # Código 1: hay conflicto, así que GitHub no pudo hacer este squash con ese pull request.
    codigo, salida = _git(docs, "merge-tree", "--write-tree", "--no-messages", padre, cabeza, vale=(0, 1))
    return codigo == 0 and salida.strip() == arbol


def comprueba(docs, firmantes, estados):
    """estados ({commit: %G?}) con «G» también en los squash cuyo pull request está bien firmado.

    Los demás se devuelven como están. Solo sale a la red si hay algún squash que mirar.
    """
    config = (f"gpg.ssh.allowedSignersFile={firmantes}", "log.showSignature=false")
    pendientes = {}
    for commit in (c for c, estado in estados.items() if estado != "G"):
        padres, arbol, asunto = _git(docs, "log", "--no-walk", "--format=%P%x1f%T%x1f%s", commit, "--",
                                     config=config)[1].rstrip("\n").split("\x1f", 2)
        numero = NUMERO_PR.search(asunto)
        if numero:
            pendientes[commit] = (int(numero[1]), padres.split(), arbol)
    if not pendientes:
        return dict(estados)
    cabezas = _cabezas(docs, {n for n, _, _ in pendientes.values()})
    buenos = {commit for commit, (n, padres, arbol) in pendientes.items()
              if n in cabezas and _es_squash_firmado(docs, config, padres, arbol, cabezas[n])}
    return {commit: "G" if commit in buenos else estado for commit, estado in estados.items()}
