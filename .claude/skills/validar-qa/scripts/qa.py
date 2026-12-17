#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Fase 0 y casos automáticos de /validar-qa (transparencia).

    python3 -B .claude/skills/validar-qa/scripts/qa.py vX.Y.Z --url http://127.0.0.1:18090

`--url` es QA tal como se sirve, normalmente por `kubectl port-forward` al Service de QA. Su
dirección de la red local no se escribe en este repositorio público.

Borde (D40, #73): QA tiene también dirección pública, en la misma zona de Cloudflare que prod
(`--publica`, por defecto https://qa.asociacionmycelium.org). Los casos B piden por ella lo que solo
existe detrás de Cloudflare: el HTML con lo que Cloudflare inserta (B1), las cabeceras (B2), el CSS y
las fuentes de la caché de borde (B3) y el reto de Bot Fight Mode (B4). B4 se lanza en un equipo
externo con `--remoto "<orden>"` (p. ej. una orden ssh), que recibe una orden de curl como último
argumento; la orden no se imprime.

Solo lee: kubectl get/logs en transparencia-qa y argocd, gh api en GET, git y peticiones HTTP a
QA y a GHCR. Lo único que «escribe» es una petición de prueba con cabeceras inventadas (L1), que
deja una línea en el log de nginx, y un directorio temporal donde C5 genera el contenido.

Dos canales (D38, #55): QA sirve el código de la imagen `transparencia-web` y el contenido de la
imagen `transparencia-contenido`, que monta un initContainer. F0g y F0h dicen qué contenido corre y
con qué commit de documentos se generó; C5 lo genera de nuevo con el genera.py de la etiqueta y
lo compara con lo servido. Necesita el repositorio documentos al lado de este (o en
MYCELIUM_DOCUMENTOS). Una versión anterior al canal (sin web/contenido.py) se valida como antes.

Prod (`--prod`, lo lanza el job `comprobar` de release-prod): sin clúster ni credenciales, solo la
dirección pública. Lee de GHCR la imagen de contenido que release-prod acaba de publicar
(`--contenido`, su etiqueta), genera con ella lo que prod tiene que servir y espera a que `/` lo
sirva (ArgoCD tarda unos minutos). Después pasa por la dirección pública los casos que se ven desde
fuera (`CASOS_PROD`: C1–C6 y B1–B3) y escribe el informe de prod (`--informe`), con el mismo formato
que el de QA: la línea del veredicto y la tabla de frentes, un caso por fila. El flujo lo lee para
marcar las casillas de «Post-despliegue» que citan casos.

Escribe una línea por caso, `ID ✔|✖|— texto`, y al final un resumen. Sale con 0 si no hay ningún
✖ y con 1 si lo hay. Lo que sale aquí va al informe tal cual: no imprime direcciones de la red
local, nombres de nodo ni nada del repositorio de despliegue.
"""

import argparse
import hashlib
import http.client
import io
import json
import os
import pathlib
import re
import shlex
import subprocess
import sys
import tarfile
import tempfile
import urllib.parse
import urllib.request
import zlib
from html import unescape

sys.dont_write_bytecode = True
RAIZ = pathlib.Path(__file__).resolve().parents[4]
sys.path.insert(0, str(RAIZ / "web" / "imagen"))
import nginx  # noqa: E402  (el mismo lector de web/cabeceras que la imagen)
import comprueba  # noqa: E402  (las cabeceras que tocan a una ruta y el nonce, como en la imagen)

REPO = "asociacionmycelium/transparencia"
IMAGEN = "ghcr.io/asociacionmycelium/transparencia-web"
CONTENIDO = "ghcr.io/asociacionmycelium/transparencia-contenido"
DOCUMENTOS = pathlib.Path(os.environ.get("MYCELIUM_DOCUMENTOS", RAIZ.parent / "documentos")).resolve()
PAGINAS = ("index.html", "privacidad.html", "tarjeta.png")   # lo que trae la imagen de contenido
NS = "transparencia-qa"
APP = "transparencia-qa"
DEPLOY = "transparencia-web"
PUBLICA = "https://qa.asociacionmycelium.org"   # D40: QA detrás de Cloudflare, como prod
NAVEGADOR = "Mozilla/5.0 (X11; Linux x86_64; rv:140.0) Gecko/20100101 Firefox/140.0"
UA = "validar-qa"   # el User-Agent de `pedir`; en prod, el de NAVEGADOR (todo va por Cloudflare)

resultados = []  # (id, estado, texto)


def caso(cid, bien, texto):
    estado = "—" if bien is None else ("✔" if bien else "✖")
    resultados.append((cid, estado, texto))
    print(f"{cid} {estado} {texto}", flush=True)
    return bien


def sh(*cmd, entrada=None):
    """Ejecuta en la raíz del repositorio. Si falla, el detalle va a stderr y nunca a la salida que
    se copia al informe: el stderr de kubectl puede llevar la dirección del clúster."""
    r = subprocess.run(cmd, capture_output=True, text=True, input=entrada, cwd=RAIZ)
    if r.returncode != 0:
        print(r.stderr, file=sys.stderr)
        sub = next((c for c in cmd[1:] if c in ("get", "logs", "api", "fetch", "show", "rev-list", "ls-tree")), "")
        raise RuntimeError(f"`{cmd[0]} {sub}` falló (código {r.returncode}); el detalle está en stderr")
    return r.stdout


def kjson(*args):
    return json.loads(sh("kubectl", *args, "-o", "json"))


# ── GHCR, sin docker: el digest de una etiqueta por la API del registro ─────────────────────────
INDICES = ["application/vnd.oci.image.index.v1+json", "application/vnd.docker.distribution.manifest.list.v2+json"]
MANIFIESTOS = ["application/vnd.oci.image.manifest.v1+json", "application/vnd.docker.distribution.manifest.v2+json"]


def token_ghcr(imagen):
    repo = imagen.split("/", 1)[1]
    with urllib.request.urlopen(f"https://ghcr.io/token?scope=repository:{repo}:pull", timeout=15) as r:
        return repo, json.load(r)["token"]


def digest_ghcr(etiqueta, imagen=IMAGEN):
    repo, token = token_ghcr(imagen)
    req = urllib.request.Request(
        f"https://ghcr.io/v2/{repo}/manifests/{etiqueta}", method="HEAD",
        headers={"Authorization": f"Bearer {token}", "Accept": ", ".join(INDICES)})
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            return r.headers["Docker-Content-Digest"]
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return None
        raise


def registro(imagen):
    """Una función que pide al registro de GHCR una ruta de esa imagen: JSON, o bytes con crudo."""
    repo, token = token_ghcr(imagen)

    def pide(ruta, acepta, crudo=False):
        req = urllib.request.Request(f"https://ghcr.io/v2/{repo}/{ruta}",
                                     headers={"Authorization": f"Bearer {token}", "Accept": ", ".join(acepta)})
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.read() if crudo else json.load(r)
    return pide


def manifiesto_amd64(pide, digest):
    """El manifiesto de la variante linux/amd64 del digest (o el propio, si no es un índice)."""
    indice = pide(f"manifests/{digest}", INDICES + MANIFIESTOS)
    if "manifests" in indice:
        variante = next(m for m in indice["manifests"]
                        if m.get("platform", {}).get("os") == "linux" and m["platform"].get("architecture") == "amd64")
        indice = pide(f"manifests/{variante['digest']}", MANIFIESTOS)
    return indice


def etiquetas_oci(imagen, digest):
    """Las etiquetas OCI (Labels) de la imagen de ese digest, leídas de la variante linux/amd64."""
    pide = registro(imagen)
    config = pide(f"blobs/{manifiesto_amd64(pide, digest)['config']['digest']}", ["application/json", "*/*"])
    return config.get("config", {}).get("Labels") or {}


FOTO = "proyectos-github.json"   # la foto de GitHub en el contenido (D48, #81)


def foto_de_capa(capa):
    """La foto de GitHub de una capa de la imagen de contenido (tar, comprimido o no), o None."""
    with tarfile.open(fileobj=io.BytesIO(capa), mode="r:*") as tar:
        for m in tar.getmembers():
            if m.isfile() and m.name.lstrip("./") == f"contenido/{FOTO}":
                return tar.extractfile(m).read()
    return None


def foto_oci(imagen, digest):
    """La foto de GitHub de la imagen de contenido, o None. Va en su última capa (`COPY . /contenido/`)."""
    pide = registro(imagen)
    capa = manifiesto_amd64(pide, digest)["layers"][-1]["digest"]
    return foto_de_capa(pide(f"blobs/{capa}", ["*/*"], crudo=True))


ETIQUETA_CONTENIDO = re.compile(r"(v\d+\.\d+\.\d+)-doc([0-9a-f]{7})(?:-gh([0-9a-f]{7}))?")


def lee_etiqueta_contenido(etiqueta, version):
    """De `vX.Y.Z-doc<7>[-gh<7>]`, los 7 de documentos y los de la foto (o None); None si no es de esa versión."""
    m = ETIQUETA_CONTENIDO.fullmatch(etiqueta)
    if not m or m.group(1) != version:
        return None
    return {"doc": m.group(2), "gh": m.group(3)}


def foto_cuadra(gh, foto):
    """Con -gh<7>, la imagen lleva la foto y su SHA-256 empieza por esos 7; sin él, no la lleva."""
    if gh is None:
        return foto is None
    return foto is not None and hashlib.sha256(foto).hexdigest()[:7] == gh


def pixeles_png(datos):
    """Las filas en crudo de un PNG: sus IDAT descomprimidos. Otra versión de zlib comprime los
    mismos píxeles en bytes distintos, así que la tarjeta se compara por esto."""
    if datos[:8] != b"\x89PNG\r\n\x1a\n":
        return None
    i, idat = 8, b""
    while i + 8 <= len(datos):
        n = int.from_bytes(datos[i:i + 4], "big")
        if datos[i + 4:i + 8] == b"IDAT":
            idat += datos[i + 8:i + 8 + n]
        i += 12 + n
    try:
        return zlib.decompress(idat)
    except zlib.error:
        return None


def pedir(base, ruta, cabeceras=None):
    u = urllib.parse.urlsplit(base)
    c = (http.client.HTTPSConnection if u.scheme == "https" else http.client.HTTPConnection)(u.netloc, timeout=10)
    c.request("GET", ruta, headers={"User-Agent": UA, **(cabeceras or {})})
    r = c.getresponse()
    cuerpo = r.read()
    c.close()
    return r.status, r.headers, cuerpo


# ── Fase 0 ───────────────────────────────────────────────────────────────────────────────────────
def fase0(version):
    """Devuelve (digest, commit) o None si algo corta la validación."""
    corta = False
    dep = kjson("-n", NS, "get", "deploy", DEPLOY)
    imagen = dep["spec"]["template"]["spec"]["containers"][0]["image"]
    m = re.fullmatch(re.escape(IMAGEN) + r":(v\d+\.\d+\.\d+)@(sha256:[0-9a-f]{64})", imagen)
    if not caso("F0a", bool(m) and m.group(1) == version,
                f"QA corre `{imagen.split('/')[-1][:60]}…`" if m else f"QA no corre una versión fijada por digest: `{imagen}`"):
        return None
    digest = m.group(2)

    ghcr = digest_ghcr(version)
    corta |= not caso("F0b", ghcr == digest, f"`{version}` en GHCR es `{(ghcr or 'no existe')[:19]}…`, QA `{digest[:19]}…`")

    pods = kjson("-n", NS, "get", "pods", "-l", "app=" + DEPLOY)["items"]
    malos = [p for p in pods if not all(
        s.get("ready") and s.get("imageID", "").endswith(digest) for s in p["status"].get("containerStatuses", []))]
    reinicios = sum(s.get("restartCount", 0) for p in pods for s in p["status"].get("containerStatuses", []))
    arqs = set()
    for p in pods:
        nodo = kjson("get", "node", p["spec"]["nodeName"])
        arqs.add(nodo["status"]["nodeInfo"]["architecture"])
    corta |= not caso("F0c", pods and not malos,
                      f"{len(pods)} pod(s) listos con ese digest, {reinicios} reinicios, en {','.join(sorted(arqs))}")

    app = kjson("-n", "argocd", "get", "applications.argoproj.io", APP)
    estado = f"{app['status']['sync']['status']}/{app['status']['health']['status']}"
    corta |= not caso("F0d", estado == "Synced/Healthy", f"ArgoCD `{estado}`")

    sh("git", "fetch", "-q", "--tags", "origin")
    try:
        commit = sh("git", "rev-list", "-n1", version).strip()
    except RuntimeError:
        caso("F0e", False, f"no existe la etiqueta git `{version}`")
        return None
    origen = digest_ghcr("sha-" + commit[:7])
    corta |= not caso("F0e", origen == digest,
                      f"la etiqueta `{version}` es el commit `{commit[:7]}`, y su imagen `sha-{commit[:7]}` "
                      + ("es la misma" if origen == digest else f"es otra (`{(origen or 'no existe')[:19]}…`)"))
    canal = None
    if corta:
        return None
    try:
        sh("git", "cat-file", "-e", f"{commit}:web/contenido.py")
    except RuntimeError:
        caso("F0g", None, "versión anterior al canal de contenido (D38): las páginas van en la imagen de código")
        caso("F0h", None, "no aplica: versión anterior al canal de contenido")
        return digest, commit, None
    canal = fase0_contenido(version, commit, dep, pods)
    return None if canal is None else (digest, commit, canal)


def fase0_contenido(version, commit, dep, pods):
    """F0g y F0h: qué contenido corre QA y con qué se generó (D38). Devuelve sus datos o None."""
    inits = [c for c in dep["spec"]["template"]["spec"].get("initContainers", []) if c["name"] == "contenido"]
    imagen = inits[0]["image"] if inits else ""
    m = re.fullmatch(re.escape(CONTENIDO) + r":(" + ETIQUETA_CONTENIDO.pattern + r")@(sha256:[0-9a-f]{64})", imagen)
    partes = lee_etiqueta_contenido(m.group(1), version) if m else None
    if partes is None:
        caso("F0g", False, f"QA no corre el contenido de `{version}` fijado por digest: `{imagen.split('/')[-1] or 'sin initContainer contenido'}`")
        return None
    etiqueta, digest = m.group(1), m.groups()[-1]
    ghcr = digest_ghcr(etiqueta, CONTENIDO)
    estados = [s for p in pods for s in p["status"].get("initContainerStatuses", []) if s["name"] == "contenido"]
    completos = [s for s in estados if s.get("imageID", "").endswith(digest)
                 and (s.get("state", {}).get("terminated") or {}).get("exitCode") == 0]
    bien = ghcr == digest and pods and len(completos) == len(pods)
    caso("F0g", bien, f"QA corre el contenido `{etiqueta}` · digest `{digest[:19]}…`"
         + (", el mismo en GHCR" if ghcr == digest else f", pero en GHCR es `{(ghcr or 'no existe')[:19]}…`")
         + f" · initContainer completado en {len(completos)} de {len(pods)} pod(s)")
    if not bien:
        return None
    et = etiquetas_oci(CONTENIDO, digest)
    docs = et.get("org.asociacionmycelium.documentos.revision", "")
    fallos = [n for n, ok in (
        ("version", et.get("org.opencontainers.image.version") == version),
        ("revision", et.get("org.opencontainers.image.revision") == commit),
        ("documentos", re.fullmatch(r"[0-9a-f]{40}", docs or "") is not None and docs[:7] == partes["doc"]),
    ) if not ok]
    # La foto de GitHub (D48, #81, #88): con -gh<7>, la imagen la lleva y su huella es esa; sin él, no.
    foto = foto_oci(CONTENIDO, digest)
    if not foto_cuadra(partes["gh"], foto):
        fallos.append("foto de GitHub")
    caso("F0h", not fallos, f"etiquetas OCI del contenido: versión `{et.get('org.opencontainers.image.version')}`, "
         f"código `{(et.get('org.opencontainers.image.revision') or '?')[:7]}`, documentos `{docs[:7] or '?'}`"
         + (f" · foto de GitHub `{hashlib.sha256(foto).hexdigest()[:7]}`" if foto else " · sin foto de GitHub")
         + (f" · no cuadran: {', '.join(fallos)}" if fallos else " · cuadran con la etiqueta"))
    return None if fallos else {"etiqueta": etiqueta, "digest": digest, "documentos": docs, "foto": foto}


def epica(version):
    """El guardarraíl del flujo automático (D30): la épica de la versión deja validarla."""
    def gh(ruta):
        return json.loads(sh("gh", "api", ruta))

    def todas(ruta):
        sep = "&" if "?" in ruta else "?"
        out, pag = [], 1
        while True:
            lote = gh(f"{ruta}{sep}per_page=100&page={pag}")
            out += lote
            if len(lote) < 100:
                return out
            pag += 1

    patron = re.compile(r"^[\s*_\[]*" + re.escape(version) + r"\b")
    vistas = {}
    for etiqueta in ("flow:release-lista", "flow:release-bloqueada"):
        for i in todas(f"repos/{REPO}/issues?state=all&labels={urllib.parse.quote(etiqueta)}"):
            if "pull_request" not in i and patron.match(i["title"]):
                vistas[i["number"]] = i
    if len(vistas) != 1:
        return caso("F0f", False, f"{'ninguna épica' if not vistas else 'varias épicas'} con `{version}` al principio del "
                    "título y etiqueta `flow:release-*`: el flow no ha dicho si se puede validar")
    n, issue = next(iter(vistas.items()))
    reflejos = [c for c in todas(f"repos/{REPO}/issues/{n}/comments") if "<!-- aidev-release:" in (c.get("body") or "")]
    if not reflejos:
        return caso("F0f", False, f"#{n} no tiene comentario «flow · release»")
    ult = reflejos[-1]
    datos = json.loads(re.search(r"<!-- aidev-release: (\{.*?\}) -->", ult["body"]).group(1))
    fecha = ult["created_at"][:10]
    if datos.get("version") != version:
        return caso("F0f", False, f"#{n} · reflejo del {fecha} es de `{datos.get('version')}`, no de `{version}`")
    if datos.get("lista") is not True:
        return caso("F0f", False, f"#{n} · reflejo del {fecha} · bloquean {datos.get('bloquean')}")
    # Contraste: casillas sin marcar cuya issue sigue abierta, fuera de «Fuera del flow».
    conocidas = set(datos.get("abiertas", [])) | set(datos.get("bloquean", []))
    faltan, fuera, nivel_fuera = [], False, 0
    for linea in (issue.get("body") or "").splitlines():
        t = re.match(r"^(#{1,6})\s+(.*)", linea)
        if t:
            nivel = len(t.group(1))
            if fuera and nivel <= nivel_fuera:
                fuera = False
            if re.search(r"fuera del flow", t.group(2), re.I):
                fuera, nivel_fuera = True, nivel
            continue
        c = re.match(r"^\s*[-*]\s+\[ \]\s+#(\d+)", linea)
        if c and not fuera:
            num = int(c.group(1))
            if num not in conocidas and gh(f"repos/{REPO}/issues/{num}")["state"] == "open":
                faltan.append(num)
    return caso("F0f", not faltan, f"#{n} · reflejo del {fecha} · lista" + (f", pero faltan {faltan}" if faltan else ", contraste bien"))


# ── Frentes automáticos ──────────────────────────────────────────────────────────────────────────
def servidor(url, commit):
    with tempfile.TemporaryDirectory() as d:
        cab = pathlib.Path(d) / "cabeceras"
        cab.write_text(sh("git", "show", f"{commit}:web/cabeceras"), encoding="utf-8")
        r = subprocess.run([sys.executable, "-I", str(RAIZ / "web/imagen/comprueba.py"), url, "--cabeceras", str(cab)],
                           capture_output=True, text=True)
        fallos = [l for l in r.stderr.splitlines() if l.startswith("FALLA")]
        caso("S1", r.returncode == 0, (r.stdout.strip().splitlines() or ["sin salida"])[-1] if r.returncode == 0
             else "; ".join(fallos)[:400])
    pod = kjson("-n", NS, "get", "pods", "-l", "app=" + DEPLOY)["items"][0]
    sc_pod = pod["spec"].get("securityContext", {})
    sc = pod["spec"]["containers"][0].get("securityContext", {})
    bien = (sc_pod.get("runAsUser") == 101 and sc_pod.get("runAsNonRoot") is True and sc.get("readOnlyRootFilesystem") is True
            and sc.get("allowPrivilegeEscalation") is False and sc.get("capabilities", {}).get("drop") == ["ALL"])
    caso("S2", bien, "uid 101, sin root, raíz de solo lectura, sin escalada, sin capacidades" if bien else f"securityContext: {sc_pod} {sc}")
    st, h, _ = pedir(url, "/fuentes")
    caso("S3", st == 301 and h.get("Location") == "/fuentes/", f"/fuentes → {st} `{h.get('Location')}` (relativa)")


def contenido(url, commit, canal):
    rutas = sh("git", "ls-tree", "-r", "--name-only", commit, "web/publico").split()
    if canal:   # D38: las plantillas no se sirven tal cual; las páginas las mira C5
        rutas = [r for r in rutas if r[len("web/publico/"):] not in PAGINAS]
    distintos = []
    for r in rutas:
        esperado = subprocess.run(["git", "show", f"{commit}:{r}"], capture_output=True, cwd=RAIZ).stdout
        st, _, cuerpo = pedir(url, "/" + r[len("web/publico/"):])
        if st != 200 or hashlib.sha256(cuerpo).digest() != hashlib.sha256(esperado).digest():
            distintos.append(f"{r} ({st})")
    que = "al código de `web/publico`" if canal else "a `web/publico`"
    caso("C1", not distintos, f"{len(rutas)} ficheros servidos idénticos {que} de `{commit[:7]}`"
         if not distintos else f"distintos: {distintos}")
    generado = contenido_generado(url, commit, canal) if canal else None

    _, _, html = pedir(url, "/")
    _, _, css = pedir(url, "/estilo.css")
    html, css = html.decode("utf-8"), css.decode("utf-8")
    sin_comentarios = re.sub(r"<!--.*?-->", "", html, flags=re.S)
    externos = re.findall(r"<(?:link|img|script|iframe|source|video|audio|embed|object)\b[^>]*\b(?:src|href|srcset)=\"((?:https?:)?//[^\"]+)\"",
                          sin_comentarios, re.I)
    externos += re.findall(r"url\(\s*['\"]?((?:https?:)?//[^)'\"]+)", css) + re.findall(r"@import", css)
    caso("C2", not externos, "ningún recurso de terceros en el HTML ni en el CSS" if not externos else f"de fuera: {externos}")
    prohibido = re.findall(r"<script\b|<style\b|\sstyle\s*=|\son[a-z]+\s*=", sin_comentarios, re.I)
    caso("C3", not prohibido, "sin `<script>`, `<style>`, `style=` ni manejadores `on…=`" if not prohibido else f"encontrado: {set(prohibido)}")
    hay_privacidad = any(re.search(r"privacidad", r) for r in rutas)
    noindex = re.search(r"<meta\s+name=\"robots\"\s+content=\"[^\"]*noindex", html) is not None
    caso("C4", noindex or hay_privacidad, "lleva `noindex` (D33: hasta que esté la página de privacidad, #26)" if noindex
         else ("sin `noindex`, y hay página de privacidad" if hay_privacidad else "sin `noindex` y sin página de privacidad (D33)"))
    caso_proyectos(html, commit, canal)
    return generado


FICHA = "datos/proyectos.json"   # la ficha de proyectos, en documentos (D48)
AVANCE = re.compile(r'<span class="avance">(.*?)</span>', re.S)


def proyectos_servidos(html, ficha, foto):
    """C6: lo que enseña la sección «Proyectos» frente a la ficha y la foto de GitHub (D48, #86).
    Devuelve lo que no cuadra; vacío si cuadra todo."""
    m = re.search(r'<section id="proyectos">(.*?)</section>', html, re.S)
    if not m:
        return ["no hay sección `#proyectos`"]
    s, mal = m.group(1), []
    if not re.search(r'<div class="hueco" hidden><!--[^\n]*#84', s):
        mal.append("falta el hueco oculto del coste y las horas (#84)")
    if 'class="menor llega"' not in s:
        mal.append("falta «Llega cuando»")
    articulos = re.findall(r'<article class="proyecto" id="proyecto-([^"]+)">(.*?)</article>', s, re.S)
    if ficha is None:
        if articulos:
            mal.append(f"sin ficha, y enseña {len(articulos)} proyecto(s)")
        return mal
    if foto is None and "los hitos salen sin su avance" not in s:
        mal.append("sin foto, y no dice que los hitos salen sin su avance")
    ids, esperados = [unescape(i) for i, _ in articulos], [p["id"] for p in ficha["proyectos"]]
    if ids != esperados:
        return mal + [f"proyectos `{ids}`, y la ficha dice `{esperados}`"]
    for (pid, cuerpo), p in zip(articulos, ficha["proyectos"]):
        lis = re.findall(r'<li class="(alcanzado|abierto)">(.*?)</li>', cuerpo, re.S)
        vistos = []
        for clase, li in lis:
            ref = re.search(r'<a class="ref" href="https://github\.com/([^/"]+/[^/"]+)/issues/(\d+)"', li)
            vistos.append((f"{ref.group(1)}#{ref.group(2)}" if ref else "?", clase == "alcanzado"))
        hitos = [(h["referencia"], h["alcanzado"]) for h in p["hitos"]]
        if vistos != hitos:
            mal.append(f"{pid}: hitos `{vistos}`, y la ficha dice `{hitos}`")
            continue
        for (clase, li), (ref, alcanzado) in zip(lis, hitos):
            a = AVANCE.search(li)
            texto = re.sub(r"<[^>]+>", "", a.group(1)).strip() if a else None
            if alcanzado:
                bien = texto is not None and re.fullmatch(r"(Hecho|Marcado como hecho) el .+", texto) is not None
            elif foto is None:
                bien = texto is None
            else:
                e = foto["epicas"].get(ref, {})
                hechas, total = e.get("hechas"), e.get("total")
                quiere = ("Sin empezar" if total == 0 else
                          f"{hechas} de 1 parte hecha" if total == 1 else f"{hechas} de {total} partes hechas")
                bien = texto == quiere
            if not bien:
                mal.append(f"{pid}: el avance de {ref} dice «{texto or 'nada'}»")
    return mal


def caso_proyectos(html, commit, canal):
    """C6: la sección «Proyectos» enseña la ficha de documentos del commit de F0h y la foto del contenido."""
    if not canal:
        caso("C6", None, "no aplica: versión anterior al canal de contenido")
        return
    try:
        sh("git", "cat-file", "-e", f"{commit}:web/proyectos.py")
    except RuntimeError:
        caso("C6", None, "versión anterior a la sección «Proyectos» (D48)")
        return
    if not (DOCUMENTOS / ".git").exists():
        caso("C6", None, "no ejercido: falta el repositorio documentos al lado de este (o MYCELIUM_DOCUMENTOS)")
        return
    r = subprocess.run(["git", "-C", str(DOCUMENTOS), "show", f"{canal['documentos']}:{FICHA}"], capture_output=True)
    ficha = json.loads(r.stdout) if r.returncode == 0 else None
    foto = json.loads(canal["foto"]) if canal.get("foto") is not None else None
    mal = proyectos_servidos(html, ficha, foto)
    if ficha is None:
        que = "sin ficha en documentos: la sección sale con su hueco y su «Llega cuando», sin proyectos"
    else:
        que = (f"{len(ficha['proyectos'])} proyecto(s) y sus hitos en el orden de la ficha, "
               + ("con el avance de la foto de GitHub" if foto else "sin foto y sin avance") + ", con el hueco de #84")
    caso("C6", not mal, que if not mal else "no cuadra: " + "; ".join(mal))


def genera_contenido(commit, canal):
    """Lo que genera el genera.py de la etiqueta con documentos en el commit del canal y, si el
    contenido la lleva, con su foto de GitHub (genera.py --github): ruta servida → bytes. None si
    el generador falla (el detalle, a stderr)."""
    docs = canal["documentos"]
    sh("git", "-C", str(DOCUMENTOS), "fetch", "-q", "origin")
    with tempfile.TemporaryDirectory() as d:
        d = pathlib.Path(d)
        codigo, doc, salida = d / "codigo", d / "documentos", d / "contenido"
        codigo.mkdir()
        arch = subprocess.run(["git", "archive", commit, "web"], capture_output=True, cwd=RAIZ, check=True).stdout
        subprocess.run(["tar", "-x", "-C", str(codigo)], input=arch, check=True)
        sh("git", "clone", "-q", "--shared", "--no-checkout", str(DOCUMENTOS), str(doc))
        sh("git", "-C", str(doc), "checkout", "-q", "--detach", docs)
        orden = [sys.executable, "-B", str(codigo / "web" / "genera.py"), "--salida", str(salida)]
        if canal.get("foto") is not None:
            (d / FOTO).write_bytes(canal["foto"])
            orden += ["--github", str(d / FOTO)]
        r = subprocess.run(orden, capture_output=True, text=True, env={**os.environ, "MYCELIUM_DOCUMENTOS": str(doc)})
        if r.returncode != 0:
            print(r.stdout + r.stderr, file=sys.stderr)
            return None
        return {ruta: (salida / fichero).read_bytes() for ruta, fichero in (("/", "index.html"), *(("/" + f, f) for f in PAGINAS))}


def contenido_generado(url, commit, canal):
    """C5: lo servido es lo que genera el genera.py de la etiqueta con documentos en el commit de F0h
    y, si el contenido la lleva, con su foto de GitHub (genera.py --github)."""
    docs = canal["documentos"]
    if not (DOCUMENTOS / ".git").exists():
        caso("C5", None, "no ejercido: falta el repositorio documentos al lado de este (o MYCELIUM_DOCUMENTOS)")
        return None
    generado = genera_contenido(commit, canal)
    if generado is None:
        caso("C5", False, "el genera.py de la etiqueta no pudo generar el contenido; el detalle está en stderr")
        return None
    distintos = []
    for ruta, esperado in generado.items():
        st, _, cuerpo = pedir(url, ruta)
        igual = (pixeles_png(cuerpo) == pixeles_png(esperado) is not None) if ruta.endswith(".png") else cuerpo == esperado
        if st != 200 or not igual:
            distintos.append(f"{ruta} ({st})")
    caso("C5", not distintos, f"lo servido en `/` y {', '.join(PAGINAS)} es lo que genera `genera.py` de `{commit[:7]}` "
         f"con documentos `{docs[:7]}`" + (" y la foto de GitHub del contenido" if canal.get("foto") is not None else "")
         + " (la tarjeta, por sus píxeles)" if not distintos else f"distintos: {distintos}")
    return generado


def logs(url):
    marcas = {"X-Forwarded-For": "203.0.113.7", "CF-Connecting-IP": "198.51.100.9", "Referer": "https://referente.example/"}
    pedir(url, "/?q=consulta-de-prueba", {**marcas, "User-Agent": "agente-de-prueba"})
    texto = ""
    for p in kjson("-n", NS, "get", "pods", "-l", "app=" + DEPLOY)["items"]:
        texto += sh("kubectl", "-n", NS, "logs", p["metadata"]["name"], "--since=10m")
    hallado = [v for v in [*marcas.values(), "agente-de-prueba", "consulta-de-prueba", "referente.example"] if v in texto]
    caso("L1", not hallado and "consulta-de-prueba" not in texto,
         "los logs no guardan IP, User-Agent, Referer ni query (petición con valores inventados)" if not hallado
         else f"aparecen en los logs: {hallado}")
    st, h, _ = pedir(url, "/")
    caso("L2", not h.get_all("Set-Cookie"), "nginx no pone cookies")


# ── Borde: QA por su dirección pública, detrás de Cloudflare (D40, #73) ────────────────────────────
# El script de detección de bots que Cloudflare inserta lleva el nonce de la CSP y monta
# window.__CF$cv$params o pide /cdn-cgi/. Un <script> que no sea así es de la página, y C3 y B1 lo
# tratan como un fallo.
SCRIPT = re.compile(r"<script\b[^>]*>.*?</script>", re.S | re.I)


def quitar_scripts_cloudflare(html):
    """El HTML sin los <script> que inserta Cloudflare, y cuántos quitó."""
    quitados = 0

    def fuera(m):
        nonlocal quitados
        bloque = m.group(0)
        if re.match(r"<script\s+nonce=\"[0-9a-f]{32}\"[^>]*>", bloque) and ("__CF$cv$params" in bloque or "/cdn-cgi/" in bloque):
            quitados += 1
            return ""
        return bloque
    return SCRIPT.sub(fuera, html), quitados


def recursos_del_borde(html, css):
    """Las direcciones del estilo y de las fuentes tal como las pide la página: el <link> del estilo,
    las precargas y los url() de estilo.css, con su ?v= si lo llevan (#71). Sin repetir, en orden."""
    vistos = []
    for d in (re.findall(r'<link\b[^>]*\brel="(?:stylesheet|preload)"[^>]*\bhref="([^"]+)"', html)
              + re.findall(r'url\(\s*["\']?([^)"\']+)', css)):
        d = d.lstrip("/")
        if not re.match(r"[a-z][a-z0-9+.-]*:", d) and d not in vistos:
            vistos.append(d)
    return vistos


def reto(estado, cabeceras):
    """B4: True si Cloudflare retó (403 y cf-mitigated: challenge); None si dejó pasar, porque desde
    algunas redes el reto no sale y eso no dice nada del ajuste; False si respondió otra cosa."""
    mitigado = (cabeceras.get("cf-mitigated") or "").strip().lower()
    if estado == 403 and mitigado == "challenge":
        return True
    if estado == 200 and not mitigado:
        return None
    return False


def cabeceras_texto(texto):
    """Estado y cabeceras de la salida de `curl -D -` (la última respuesta, si hubo varias)."""
    bloques = [b for b in re.split(r"\r?\n\r?\n", texto.strip()) if re.match(r"HTTP/", b)]
    if not bloques:
        return None, {}
    lineas = bloques[-1].splitlines()
    estado = int(lineas[0].split()[1])
    cab = {}
    for l in lineas[1:]:
        n, _, v = l.partition(":")
        cab[n.strip().lower()] = v.strip()
    return estado, cab


def html_publicado(cuerpo, esperado, sin_transformar):
    """B1 para una página: (igual, scripts quitados). Con `no-transform` (D41) el borde tiene que
    dar los bytes publicados; sin él, solo se admite que Cloudflare añada su script."""
    if sin_transformar:
        return cuerpo == esperado, 0
    limpio, n = quitar_scripts_cloudflare(cuerpo.decode("utf-8", "replace"))
    return limpio.encode("utf-8") == esperado, n


def recursos_distintos(direcciones, pide_borde, de_la_etiqueta):
    """B3: las direcciones cuyo fichero en el borde no es el de la etiqueta, con lo que dijo la caché.
    `pide_borde(dir)` devuelve (estado, cabeceras, cuerpo); `de_la_etiqueta(ruta)`, los bytes."""
    viejos = []
    for d in direcciones:
        esperado = de_la_etiqueta("web/publico/" + d.split("?")[0])
        st, h, cuerpo = pide_borde(d)
        if st != 200 or hashlib.sha256(cuerpo).digest() != hashlib.sha256(esperado).digest():
            viejos.append(f"{d} ({st}, cf-cache-status {h.get('cf-cache-status')}, age {h.get('age')})")
    return viejos


def borde(publica, commit, generado, remoto, con_b4=True):
    navegador = {"User-Agent": NAVEGADOR}
    try:
        st, _, cuerpo = pedir(publica, "/", navegador)
    except OSError as e:
        print(f"{type(e).__name__}: {e}", file=sys.stderr)
        st = None
    if st != 200:
        for cid in ("B1", "B2", "B3"):
            caso(cid, None, f"no ejercido: la dirección pública no responde 200 ({st})")
    else:
        cab_texto = sh("git", "show", f"{commit}:web/cabeceras")
        sin_transformar = "no-transform" in cab_texto
        # B1: el HTML del borde es el publicado (C5)
        if generado is None:
            caso("B1", None, "no ejercido: sin el contenido generado de C5")
        else:
            distintos, quitados = [], 0
            for ruta in ("/", "/index.html", "/privacidad.html"):
                st, _, cuerpo = pedir(publica, ruta, navegador)
                igual, n = html_publicado(cuerpo, generado[ruta], sin_transformar)
                quitados += n
                if st != 200 or not igual:
                    distintos.append(f"{ruta} ({st})")
            caso("B1", not distintos,
                 ("el HTML del borde es byte a byte el publicado (`no-transform`, D41)" if sin_transformar else
                  f"el HTML del borde es el publicado salvo {quitados} script(s) de Cloudflare con el nonce de la CSP")
                 if not distintos else f"el HTML del borde no es el publicado: {distintos}")
        # B2: las cabeceras de /* llegan por Cloudflare, con un nonce distinto en cada respuesta
        bloques = nginx.leer(cab_texto)
        fallos, nonces = [], []
        for _ in range(2):
            st, h, _ = pedir(publica, "/", navegador)
            for nombre, valor in comprueba.esperadas(bloques, "/").items():
                bien, nonce = comprueba.casa(valor, h.get(nombre))
                if not bien:
                    fallos.append(f"{nombre}: {h.get(nombre)!r}")
                if nonce:
                    nonces.append(nonce)
        if len(nonces) != len(set(nonces)):
            fallos.append("el nonce se repite")
        caso("B2", not fallos, f"las cabeceras de `web/cabeceras` llegan por Cloudflare, {len(set(nonces))} nonces distintos"
             if not fallos else "; ".join(fallos)[:400])
        # B3: el estilo y las fuentes que da el borde son los de la versión (#71)
        _, _, html = pedir(publica, "/", navegador)
        html = html.decode("utf-8", "replace")
        enlace = re.search(r'<link\b[^>]*\brel="stylesheet"[^>]*\bhref="([^"]+)"', html)
        css = pedir(publica, "/" + enlace.group(1), navegador)[2].decode("utf-8", "replace") if enlace else ""
        direcciones = recursos_del_borde(html, css)
        viejos = recursos_distintos(
            direcciones, lambda d: pedir(publica, "/" + d, navegador),
            lambda f: subprocess.run(["git", "show", f"{commit}:{f}"], capture_output=True, cwd=RAIZ).stdout)
        caso("B3", bool(direcciones) and not viejos,
             f"el borde da {len(direcciones)} recursos (estilo y fuentes) idénticos a los de `{commit[:7]}`"
             if direcciones and not viejos else (f"el borde da otros: {viejos}"[:400] if viejos else "no encontré el estilo en el HTML"))
    # B4: el reto de Bot Fight Mode, desde un equipo externo
    if not con_b4:
        return
    if not remoto:
        caso("B4", None, "no ejercido: el reto se mide desde un equipo externo (`--remoto`)")
        return
    orden = shlex.join(["curl", "-s", "-o", "/dev/null", "-D", "-", "-A", "curl/8.0", "--max-time", "15", publica + "/"])
    r = subprocess.run(shlex.split(remoto) + [orden], capture_output=True, text=True)
    if r.returncode != 0:
        print(r.stderr, file=sys.stderr)
        caso("B4", None, f"no ejercido: la orden remota falló (código {r.returncode}); el detalle está en stderr")
        return
    estado, cab = cabeceras_texto(r.stdout)
    bien = reto(estado, cab)
    caso("B4", bien, "con el User-Agent de curl, desde el equipo externo: 403 y `cf-mitigated: challenge`" if bien
         else (f"desde el equipo externo, Cloudflare no retó ({estado}): el reto no se puede medir desde ahí" if bien is None
               else f"desde el equipo externo: {estado}, `cf-mitigated: {cab.get('cf-mitigated')}`"))


# ── Prod: lo que se ve desde fuera, tras release-prod ───────────────────────────────────────────
PROD = "https://asociacionmycelium.org"   # D33: la dirección pública de prod, detrás de Cloudflare
CASOS_PROD = ("C1", "C2", "C3", "C4", "C5", "C6", "B1", "B2", "B3")
FRENTES = {"C": "Contenido", "B": "Borde"}


def canal_publicado(version, etiqueta):
    """El canal de contenido que release-prod acaba de publicar, leído de GHCR por su etiqueta: el
    commit de documentos de sus etiquetas OCI y su foto de GitHub. Lo que prod tiene que servir."""
    if lee_etiqueta_contenido(etiqueta, version) is None:
        raise RuntimeError(f"la etiqueta de contenido `{etiqueta}` no es de `{version}`")
    digest = digest_ghcr(etiqueta, CONTENIDO)
    if digest is None:
        raise RuntimeError(f"no existe `{etiqueta}` en GHCR")
    docs = etiquetas_oci(CONTENIDO, digest).get("org.asociacionmycelium.documentos.revision", "")
    if not re.fullmatch(r"[0-9a-f]{40}", docs):
        raise RuntimeError(f"`{etiqueta}` no dice con qué commit de documentos se generó")
    return {"etiqueta": etiqueta, "digest": digest, "documentos": docs, "foto": foto_oci(CONTENIDO, digest)}


def espera_prod(pide, esperado, sin_transformar, espera, pausa=30, reloj=None, dormir=None):
    """Espera a que prod sirva en `/` la página esperada (ArgoCD tarda unos minutos en llevarla).
    `pide()` devuelve (estado, cabeceras, cuerpo) de `/`. Devuelve (True, texto) cuando la sirve, o
    (False, por qué no) si Cloudflare reta o se acaba la espera. Un reto no se pasa esperando."""
    import time
    reloj, dormir = reloj or time.monotonic, dormir or time.sleep
    fin, ultimo = reloj() + espera, None
    while True:
        try:
            st, h, cuerpo = pide()
        except OSError as e:
            print(f"{type(e).__name__}: {e}", file=sys.stderr)
            st, h, cuerpo = None, {}, b""
        if reto(st, h):
            return False, f"Cloudflare retó a este equipo ({st}, `cf-mitigated: challenge`): desde aquí no se ve prod"
        if st == 200 and html_publicado(cuerpo, esperado, sin_transformar)[0]:
            return True, "prod sirve en `/` la página de esta versión"
        ultimo = st
        if reloj() >= fin:
            que = "otra página" if ultimo == 200 else f"un {ultimo}"
            return False, f"tras {espera // 60} min, prod sigue dando {que} en `/`: no sirve esta versión"
        dormir(pausa)


def veredicto_prod(res):
    """NO APTO con un ✖ en un caso de prod; APTO si todos salen ✔; si no, NO CONCLUYENTE. Un ERR
    (no se pudo ejercer) no dice nada de prod: deja NO CONCLUYENTE, no NO APTO."""
    estados = {c: e for c, e, _ in res}
    if any(estados.get(c) == "✖" for c in CASOS_PROD):
        return "NO APTO"
    return "APTO" if all(estados.get(c) == "✔" for c in CASOS_PROD) else "NO CONCLUYENTE"


def informe_prod(version, res, datos, fecha):
    """El informe de prod: el formato del de QA (la línea del veredicto y la tabla de frentes), con un
    caso por fila para que se lea sin ambigüedad cuál pasó. Va público, como asset de la release."""
    filas = "".join(f"| {FRENTES.get(c[0], 'Error')} | {c} | "
                    f"{int(e == '✔')} | {int(e == '✖')} | {int(e == '—')} |\n" for c, e, _ in res)
    salida = "".join(f"{c} {e} {t}\n" for c, e, t in res)
    return (f"# Comprobación de prod — {version}\n\n**Veredicto: {veredicto_prod(res)}**\n\n"
            "<!-- La escribe el job `comprobar` de release-prod (qa.py --prod), solo con la dirección pública. -->\n\n"
            f"| | |\n|---|---|\n| Comprobado el | {fecha} |\n| Dirección | {datos['publica']} |\n"
            f"| Contenido | `{CONTENIDO}:{datos['etiqueta']}` · digest `{datos.get('digest') or '?'}` · "
            f"documentos `{(datos.get('documentos') or '?')[:7]}` |\n| Espera | {datos['espera']} |\n\n"
            "## Casos\n\n| Frente | Casos | ✔ | ✖ | No ejercidos |\n|--------|------:|--:|--:|-------------:|\n"
            f"{filas}\n```\n{salida}```\n")


def prod(version, publica, etiqueta, espera):
    """C1–C6 y B1–B3 por la dirección pública de prod, cuando sirve esta versión. Devuelve los datos
    de la cabecera del informe."""
    global UA
    UA = NAVEGADOR   # todo va por Cloudflare, con Bot Fight Mode (D33)
    datos = {"publica": publica, "etiqueta": etiqueta, "espera": "no llegó a esperar"}
    sh("git", "fetch", "-q", "--tags", "origin")
    commit = sh("git", "rev-list", "-n1", version).strip()
    canal = canal_publicado(version, etiqueta)
    datos.update(canal)
    if not (DOCUMENTOS / ".git").exists():
        raise RuntimeError("falta el repositorio documentos al lado de este (o MYCELIUM_DOCUMENTOS)")
    generado = genera_contenido(commit, canal)
    if generado is None:
        raise RuntimeError("el genera.py de la etiqueta no pudo generar el contenido; el detalle está en stderr")
    sin_transformar = "no-transform" in sh("git", "show", f"{commit}:web/cabeceras")
    sirve, texto = espera_prod(lambda: pedir(publica, "/"), generado["/"], sin_transformar, espera)
    datos["espera"] = texto
    print(texto, flush=True)
    if not sirve:
        for cid in CASOS_PROD:
            caso(cid, None, f"no ejercido: {texto}")
        return datos
    generado = contenido(publica, commit, canal)
    borde(publica, commit, generado, None, con_b4=False)
    return datos


def main():
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("version")
    p.add_argument("--url", help="QA tal como se sirve (port-forward); sin --prod, obligatoria")
    p.add_argument("--publica", default=PUBLICA, help="dirección pública de QA, detrás de Cloudflare (D40)")
    p.add_argument("--remoto", default=None,
                   help="orden que lanza en un equipo externo la orden de curl que recibe como último argumento (B4)")
    p.add_argument("--solo-fase0", action="store_true")
    p.add_argument("--prod", nargs="?", const=PROD, default=None,
                   help=f"comprueba prod por su dirección pública (por defecto {PROD}), tras release-prod")
    p.add_argument("--contenido", help="con --prod: la etiqueta de contenido que publicó release-prod")
    p.add_argument("--espera", type=int, default=1200, help="con --prod: segundos que espera a que prod sirva la versión")
    p.add_argument("--informe", help="con --prod: dónde escribe el informe de prod")
    a = p.parse_args()
    if not re.fullmatch(r"v\d+\.\d+\.\d+", a.version):
        sys.exit("versión no válida (vX.Y.Z)")
    if a.prod:
        if not a.contenido:
            sys.exit("--prod necesita --contenido (la etiqueta que publicó release-prod)")
        sys.exit(main_prod(a))
    if not a.url:
        sys.exit("falta --url (QA tal como se sirve)")
    listo = None  # None: la épica no llegó a mirarse
    try:
        f0 = fase0(a.version)
        listo = epica(a.version)
        if f0 is None:
            print("\nCORTA EN LA FASE 0: no se sabe contra qué se valida. NO CONCLUYENTE.")
            sys.exit(1)
        if not a.solo_fase0:
            digest, commit, canal = f0
            servidor(a.url, commit)
            generado = contenido(a.url, commit, canal)
            logs(a.url)
            borde(a.publica.rstrip("/"), commit, generado, a.remoto)
    except RuntimeError as e:
        caso("ERR", False, f"no se pudo ejercer: {e}")
    except Exception as e:  # noqa: BLE001  (nunca un traceback en la salida que va al informe)
        import traceback
        traceback.print_exc(file=sys.stderr)
        caso("ERR", False, f"no se pudo ejercer: {type(e).__name__}; el detalle está en stderr")
    malos = [c for c, e, _ in resultados if e == "✖"]
    print(f"\n{len(resultados)} casos · {len(malos)} ✖ {malos if malos else ''}".rstrip())
    if listo is False:
        print("La épica no deja validar (F0f): como mucho, NO CONCLUYENTE.")
    sys.exit(1 if malos else 0)


def main_prod(a):
    import datetime
    datos = {"publica": a.prod.rstrip("/"), "etiqueta": a.contenido, "espera": "no llegó a esperar"}
    try:
        datos = prod(a.version, a.prod.rstrip("/"), a.contenido, a.espera)
    except RuntimeError as e:
        caso("ERR", False, f"no se pudo ejercer: {e}")
    except Exception as e:  # noqa: BLE001  (nunca un traceback en la salida que va al informe)
        import traceback
        traceback.print_exc(file=sys.stderr)
        caso("ERR", False, f"no se pudo ejercer: {type(e).__name__}; el detalle está en stderr")
    veredicto = veredicto_prod(resultados)
    print(f"\n{len(resultados)} casos · prod {a.version}: {veredicto}")
    if a.informe:
        fecha = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
        pathlib.Path(a.informe).write_text(informe_prod(a.version, resultados, datos, fecha), encoding="utf-8")
    return 1 if veredicto == "NO APTO" else 0


if __name__ == "__main__":
    main()
