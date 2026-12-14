#!/usr/bin/env bash
# SPDX-License-Identifier: AGPL-3.0-or-later
#
# Prueba y publica la imagen de contenido de la página (D38, #54):
# ghcr.io/asociacionmycelium/transparencia-contenido, con el index.html, el privacidad.html y la
# tarjeta.png y, si se generó con ella, la foto de GitHub (proyectos-github.json, #81) que web/contenido.py genera con documentos y con el código de una versión.
#
# Lo llaman los workflows contenido, release-qa y release-prod, siempre desde el checkout del
# propio workflow y nunca desde el de la versión: el código de la versión solo entra como datos
# (el contenido generado) o en --solo-prueba, que corre sin ninguna sesión abierta.
#
# Dos modos, para que el código de la versión (su comprueba.py y sus tests) no corra nunca con la
# sesión de GHCR abierta ni con permiso para publicar paquetes:
#
#   contenido.sh --solo-prueba CONTENIDO CODIGO     (antes de entrar en GHCR; WEB_PRUEBA en el entorno)
#       Se niega si hay una sesión de ghcr.io en la configuración de docker. Construye la imagen
#       de contenido para amd64, solo en local, y comprueba que su /contenido es byte a byte
#       CONTENIDO. Arranca WEB_PRUEBA (la imagen de código de esa versión) como en el clúster, con
#       el contenido montado de solo lectura en /srv/contenido, y pasa comprueba.py --contenido,
#       la prueba de los logs de #25 y los tests de la versión (CODIGO).
#
#   contenido.sh --publica CONTENIDO                (con la sesión abierta; VERSION, ETIQUETA,
#                                                    CODIGO_SHA y DOCUMENTOS_SHA en el entorno)
#       No recibe ni lee nada del código de la versión: el contexto es CONTENIDO y el Dockerfile
#       es el de al lado de este script. Si la etiqueta ya existe, reutiliza su digest y no la
#       mueve; si no, la construye para amd64 y arm64 y la publica sin atestaciones (D34).
#       Escribe ETIQUETA_CONTENIDO y DIGEST_CONTENIDO en $GITHUB_ENV.
#
# El orden en los tres workflows es: genera → tests → login → publica → logout.
# Ver web/README.md, «Regeneración».
set -euo pipefail

# uv para los tests de la versión, fijado a una versión exacta (como BUILDKIT en imagen.yml).
UV="uv==0.12.19"
# BuildKit para el build multiarquitectura, fijado por digest: el mismo que imagen.yml.
BUILDKIT=moby/buildkit:v0.35.1@sha256:baf6138eb8c37644800c7c913fba051e840ebb9ba13eaf92d92ef9a1712d0b4c

AQUI=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
DOCKERFILE="$AQUI/Dockerfile.contenido"
IMAGEN_CONTENIDO=ghcr.io/asociacionmycelium/transparencia-contenido
FICHEROS=(index.html privacidad.html tarjeta.png)
FOTO=proyectos-github.json
PRUEBA_CONTENIDO=transparencia-contenido:prueba
CONTENEDOR_CONTENIDO=transparencia-contenido-prueba
CONTENEDOR_WEB=transparencia-web-prueba
BUILDER=transparencia-contenido-multi
trabajo=""

mal() {
  echo "::error::contenido.sh: $*" >&2
  exit 1
}

uso() {
  echo "uso: contenido.sh --solo-prueba CONTENIDO CODIGO | --publica CONTENIDO" >&2
  exit 2
}

# 0 si la configuración de docker tiene una sesión de ghcr.io (o no se puede leer: mejor parar).
sesion_ghcr() {
  python3 -I - "${DOCKER_CONFIG:-$HOME/.docker}/config.json" <<'PY'
import json
import sys

try:
    with open(sys.argv[1], encoding="utf-8") as f:
        config = json.load(f)
except FileNotFoundError:
    sys.exit(1)
except (OSError, ValueError):
    sys.exit(0)
if not isinstance(config, dict):
    sys.exit(0)
claves = []
for seccion in ("auths", "credHelpers"):
    valor = config.get(seccion) or {}
    if not isinstance(valor, dict):
        sys.exit(0)
    claves += list(valor)
hosts = {k.split("://")[-1].split("/")[0].lower() for k in claves}
sys.exit(0 if "ghcr.io" in hosts else 1)
PY
}

comprueba_contenido() {
  [ -d "$1" ] || mal "no existe el directorio del contenido"
  for f in "${FICHEROS[@]}"; do
    [ -f "$1/$f" ] || mal "al contenido le falta $f"
  done
}

# La foto de GitHub (#81): con -gh<7> en la etiqueta, el contenido la lleva y es esa; sin él, no la lleva.
comprueba_foto() {
  local gh=""
  if [[ "$ETIQUETA" == *-gh* ]]; then gh=${ETIQUETA##*-gh}; fi
  if [ -n "$gh" ]; then
    [ -f "$1/$FOTO" ] || mal "la etiqueta $ETIQUETA dice que va con la foto de GitHub y al contenido le falta $FOTO"
    [ "$(sha256sum "$1/$FOTO" | cut -c1-7)" = "$gh" ] || mal "la foto de GitHub del contenido no es la de la etiqueta $ETIQUETA"
  else
    [ ! -e "$1/$FOTO" ] || mal "el contenido lleva $FOTO y la etiqueta $ETIQUETA no lo dice"
  fi
}

limpia() {
  docker rm -f "$CONTENEDOR_WEB" "$CONTENEDOR_CONTENIDO" >/dev/null 2>&1 || true
  if [ -n "$trabajo" ]; then rm -rf "$trabajo"; fi
}

solo_prueba() {
  local contenido=$1 codigo=$2
  [ -n "${WEB_PRUEBA:-}" ] || mal "falta WEB_PRUEBA, la imagen de código con la que se prueba el contenido"
  # Antes de llamar a docker: aquí corre código de la versión.
  if sesion_ghcr; then
    mal "hay una sesión de ghcr.io en la configuración de docker: --solo-prueba ejecuta código de la versión y no corre con ella (sal con docker logout ghcr.io)"
  fi
  comprueba_contenido "$contenido"
  [ -f "$codigo/web/imagen/comprueba.py" ] || mal "el código de la versión no trae web/imagen/comprueba.py"
  contenido=$(cd "$contenido" && pwd)
  codigo=$(cd "$codigo" && pwd)
  trabajo=$(mktemp -d)
  trap limpia EXIT
  limpia_previos

  # La imagen de contenido, solo en local, y lo que lleva es justo lo generado.
  docker buildx build --platform linux/amd64 --load -t "$PRUEBA_CONTENIDO" -f "$DOCKERFILE" "$contenido"
  docker create --name "$CONTENEDOR_CONTENIDO" "$PRUEBA_CONTENIDO" >/dev/null
  docker cp "$CONTENEDOR_CONTENIDO:/contenido" "$trabajo/contenido"
  if ! diff -r "$contenido" "$trabajo/contenido"; then
    mal "lo que lleva la imagen de contenido no es byte a byte lo generado"
  fi
  chmod -R a+rX "$trabajo/contenido"

  # La imagen de código de la versión, como en el clúster, con el contenido montado.
  docker run -d --name "$CONTENEDOR_WEB" --read-only --tmpfs /tmp --user 101:101 \
    --cap-drop ALL --security-opt no-new-privileges -p 8080:8080 \
    -v "$trabajo/contenido:/srv/contenido:ro" "$WEB_PRUEBA" >/dev/null
  local listo=no
  for _ in $(seq 20); do
    if curl -fs -o /dev/null http://127.0.0.1:8080/; then listo=si; break; fi
    sleep 0.5
  done
  if [ "$listo" != si ]; then
    docker logs "$CONTENEDOR_WEB" || true
    mal "la imagen de código no sirve / con el contenido montado en /srv/contenido"
  fi

  python3 -I "$codigo/web/imagen/comprueba.py" http://127.0.0.1:8080 --contenido "$contenido"

  # Los logs no guardan quién visita (#25), también con el contenido montado.
  curl -fsS -o /dev/null -A agente-de-prueba \
    -H 'X-Forwarded-For: 203.0.113.7' -H 'CF-Connecting-IP: 198.51.100.9' \
    -H 'Referer: https://referente.example/' 'http://127.0.0.1:8080/?q=consulta-de-prueba'
  docker logs "$CONTENEDOR_WEB" > "$trabajo/logs.txt" 2>&1
  cat "$trabajo/logs.txt"
  if grep -E '203\.0\.113\.7|198\.51\.100\.9|agente-de-prueba|referente\.example|consulta-de-prueba' "$trabajo/logs.txt"; then
    mal "los logs de nginx guardan datos de quien visita"
  fi

  # Los tests de la versión, con su propio lockfile.
  (cd "$codigo" && pipx run --spec "$UV" uv run --frozen pytest -q)
  echo "bien: el contenido se sirve tal cual con $WEB_PRUEBA y los tests de la versión pasan"
}

limpia_previos() {
  docker rm -f "$CONTENEDOR_WEB" "$CONTENEDOR_CONTENIDO" >/dev/null 2>&1 || true
}

quita_builder() {
  docker buildx rm "$BUILDER" >/dev/null 2>&1 || true
}

publica() {
  local contenido=$1 v resto
  for v in VERSION ETIQUETA CODIGO_SHA DOCUMENTOS_SHA; do
    [ -n "${!v:-}" ] || mal "falta $v en el entorno"
  done
  [[ "$ETIQUETA" =~ ^${VERSION//./\\.}-doc[0-9a-f]{7}(-gh[0-9a-f]{7})?$ ]] || mal "la etiqueta $ETIQUETA no es $VERSION-doc<7> ni $VERSION-doc<7>-gh<7>"
  [[ "$CODIGO_SHA" =~ ^[0-9a-f]{40}$ ]] || mal "CODIGO_SHA no es un commit entero"
  [[ "$DOCUMENTOS_SHA" =~ ^[0-9a-f]{40}$ ]] || mal "DOCUMENTOS_SHA no es un commit entero"
  resto=${ETIQUETA#"$VERSION"-doc}
  [ "${resto:0:7}" = "${DOCUMENTOS_SHA:0:7}" ] || mal "la etiqueta $ETIQUETA no es del commit de documentos $DOCUMENTOS_SHA"
  comprueba_contenido "$contenido"
  comprueba_foto "$contenido"
  contenido=$(cd "$contenido" && pwd)
  local ref="$IMAGEN_CONTENIDO:$ETIQUETA" digest arqs

  if docker buildx imagetools inspect "$ref" >/dev/null 2>&1; then
    echo "$ref ya existe: se reutiliza su digest y la etiqueta no se mueve"
  else
    quita_builder
    trap quita_builder EXIT
    docker buildx create --name "$BUILDER" --driver docker-container --driver-opt "image=$BUILDKIT" --use >/dev/null
    # Los workers del clúster son arm64. Dockerfile.contenido no tiene RUN: no hace falta QEMU.
    # Sin atestaciones (D34): su procedencia copiaría el evento de GitHub dentro de la imagen.
    docker buildx build --builder "$BUILDER" --platform linux/amd64,linux/arm64 --push \
      --provenance=false --sbom=false \
      -t "$ref" \
      --label "org.opencontainers.image.source=https://github.com/asociacionmycelium/transparencia" \
      --label "org.opencontainers.image.revision=$CODIGO_SHA" \
      --label "org.opencontainers.image.version=$VERSION" \
      --label "org.opencontainers.image.licenses=AGPL-3.0-or-later AND CC-BY-SA-4.0" \
      --label "org.asociacionmycelium.documentos.revision=$DOCUMENTOS_SHA" \
      -f "$DOCKERFILE" "$contenido"
  fi

  digest=$(docker buildx imagetools inspect "$ref" --format '{{json .Manifest}}' | jq -r '.digest')
  [[ "$digest" =~ ^sha256:[0-9a-f]{64}$ ]] || mal "no se puede leer el digest de $ref"
  arqs=$(docker buildx imagetools inspect "$ref" --raw \
    | jq -r '[.manifests[]? | select(.platform.os == "linux") | .platform.architecture] | sort | unique | join(",")')
  case ",$arqs," in *,amd64,*) ;; *) mal "la imagen de contenido no trae amd64 ($arqs)" ;; esac
  case ",$arqs," in *,arm64,*) ;; *) mal "la imagen de contenido no trae arm64 ($arqs)" ;; esac

  if [ -n "${GITHUB_ENV:-}" ]; then
    {
      echo "ETIQUETA_CONTENIDO=$ETIQUETA"
      echo "DIGEST_CONTENIDO=$digest"
    } >> "$GITHUB_ENV"
  fi
  if [ -n "${GITHUB_STEP_SUMMARY:-}" ]; then
    echo "- contenido \`$IMAGEN_CONTENIDO:$ETIQUETA\` (\`$digest\`, $arqs)" >> "$GITHUB_STEP_SUMMARY"
  fi
  echo "publicada: $ref $digest ($arqs)"
}

case "${1:-}" in
  --solo-prueba)
    [ $# -eq 3 ] || uso
    solo_prueba "$2" "$3"
    ;;
  --publica)
    [ $# -eq 2 ] || uso
    publica "$2"
    ;;
  *)
    uso
    ;;
esac
