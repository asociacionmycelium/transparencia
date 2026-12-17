# Casos de /validar-qa

Un id por fila, sin repetirse. «Auto» es `scripts/qa.py`. «Navegador» lo ejerce la sesión con
Playwright contra el mismo port-forward. «Persona» lo mira una persona y lo confirma en la sesión.
Un caso ✖ es **P0** salvo que la columna diga otra cosa.

## Fase 0 · contra qué se valida (cualquier ✖ corta)

| Id | Quién | Qué se comprueba |
|---|---|---|
| F0a | Auto | El Deployment de QA corre `…:vX.Y.Z@sha256:…`, con la versión pedida y fijada por digest |
| F0b | Auto | La etiqueta `vX.Y.Z` de GHCR apunta a ese mismo digest |
| F0c | Auto | Todos los pods están listos con ese digest, se dice cuántos reinicios y en qué arquitectura |
| F0d | Auto | La Application de QA está `Synced/Healthy` |
| F0e | Auto | La etiqueta git `vX.Y.Z` es un commit cuya imagen `sha-<7>` es ese mismo digest |
| F0g | Auto | **Contenido (D38).** El initContainer `contenido` corre `transparencia-contenido:vX.Y.Z-doc<7>@sha256:…` o, si se generó con la foto de GitHub (D48, #88), `…:vX.Y.Z-doc<7>-gh<7>@sha256:…`, con la versión pedida y fijada por digest; esa etiqueta de GHCR apunta al mismo digest, y el initContainer terminó bien en todos los pods. En una versión anterior al canal (sin `web/contenido.py`) sale «—» |
| F0h | Auto | Las etiquetas OCI de la imagen de contenido cuadran: `version` es `vX.Y.Z`, `revision` es el commit de la etiqueta git y `org.asociacionmycelium.documentos.revision` es el commit de `documentos` del `doc<7>`. Es el commit de `documentos` que se valida. Con `-gh<7>`, la última capa de la imagen lleva `contenido/proyectos-github.json` y los 7 primeros caracteres de su SHA-256 son los del `gh<7>`; sin él, no lo lleva |
| F0f | Auto | La épica de la versión deja validarla (el comentario «flow · release» del flujo automático, D30, y contraste con sus casillas). ✖ da NO CONCLUYENTE, no NO APTO |

## Servidor

| Id | Quién | Qué se comprueba |
|---|---|---|
| S1 | Auto | `web/imagen/comprueba.py` con el `web/cabeceras` **del commit de la etiqueta**: estado de `/`, de una fuente y de un 404, las cabeceras exactas, un nonce distinto en cada respuesta, sin cookies y sin la versión del servidor |
| S2 | Auto | El pod corre como uid 101, sin root, con la raíz de solo lectura, sin escalada de privilegios y sin capacidades |
| S3 | Auto | Una redirección de directorio es relativa (`/fuentes` → `/fuentes/`), no `http://…:8080` |

## Contenido

| Id | Quién | Qué se comprueba |
|---|---|---|
| C1 | Auto | Cada fichero de código de `web/publico` en el commit de la etiqueta (`estilo.css`, `favicon.svg`, `fuentes/`) se sirve byte a byte igual. Con el canal de contenido (D38), las plantillas `index.html` y `privacidad.html` no cuentan: no se sirven tal cual |
| C2 | Auto | Ningún recurso de terceros: `link`, `img`, `script`… sin URL absolutas, y en el CSS ni `url()` de fuera ni `@import`. Los enlaces `<a>` no cuentan: son navegación, no peticiones |
| C3 | Auto | Sin `<script>`, `<style>`, `style=` ni manejadores `on…=` (D26 y la CSP de #12) |
| C4 | Auto | Lleva `noindex` mientras no exista la página de privacidad (D33, #26) |
| C5 | Auto | **Contenido (D38).** Lo servido en `/`, `/index.html`, `/privacidad.html` y `/tarjeta.png` es lo que genera el `genera.py` **de la etiqueta** con `documentos` en el commit de F0h y, si el contenido lleva la foto de GitHub, con ella (`genera.py --github`): el HTML byte a byte y la tarjeta por sus píxeles (otra versión de zlib comprime distinto). Necesita el repositorio `documentos` al lado de este, o `MYCELIUM_DOCUMENTOS`; sin él, «—» y NO CONCLUYENTE |
| C6 | Auto | **Proyectos (D48, #86, #88).** La sección `#proyectos` servida cuadra con la ficha `datos/proyectos.json` de `documentos` en el commit de F0h y con la foto de GitHub del contenido. Sin ficha: sale sin proyectos, con su hueco oculto de #84 y su «Llega cuando». Con ficha: un `article.proyecto` por proyecto y sus hitos, en el orden de la ficha y con su clase (`alcanzado` o `abierto`); cada alcanzado dice «Hecho el …» o «Marcado como hecho el …»; con foto, cada abierto lleva lo hecho de su épica («N de M partes hechas» o «Sin empezar»); sin foto, lo dice y los abiertos van sin avance. En una versión sin `web/proyectos.py` sale «—» |

## Logs y privacidad (#25)

| Id | Quién | Qué se comprueba |
|---|---|---|
| L1 | Auto | Una petición con `X-Forwarded-For`, `CF-Connecting-IP`, `User-Agent`, `Referer` y query inventados no deja ninguno de esos valores en `kubectl logs` |
| L2 | Auto | nginx no pone cookies |

## Borde (D40, #73)

Por la dirección pública de QA, `https://qa.asociacionmycelium.org` (`--publica`), que está detrás de
Cloudflare en la misma zona que prod: lo que no se ve por el port-forward. B1–B3 piden con el
User-Agent de un navegador. Si la dirección no responde, salen «—» y la validación no puede dar APTO.

| Id | Quién | Qué se comprueba |
|---|---|---|
| B1 | Auto | El HTML que da el borde en `/`, `/index.html` y `/privacidad.html` es el que genera C5. Si el `web/cabeceras` de la etiqueta lleva `no-transform` (D41), byte a byte; si no, la única diferencia admitida son los `<script>` que inserta Cloudflare, con el nonce de la CSP y `__CF$cv$params` o `/cdn-cgi/`. Necesita C5 |
| B2 | Auto | Las cabeceras de `/*` del `web/cabeceras` de la etiqueta llegan por Cloudflare en `/`, con un nonce distinto en cada respuesta. No mira cookies ni `Server`: ahí manda Cloudflare |
| B3 | Auto | El estilo y las fuentes que pide la página (el `<link>` del estilo, las precargas y los `url()` de `estilo.css`, con su `?v=` si lo llevan, #71) llegan del borde idénticos a los de la etiqueta. Si no, dice `cf-cache-status` y `age`: la caché de borde sirve los de otra versión |
| B4 | Auto | Con el User-Agent de curl, Cloudflare reta (403 y `cf-mitigated: challenge`): Bot Fight Mode sigue activo (D41). Se lanza desde un equipo externo con `--remoto "<orden>"`, porque desde algunas redes el reto no sale. Sin `--remoto`, o si desde ese equipo no sale el reto, «—» |

## Navegador

En Playwright, contra el port-forward, primero a 390×844 y después a 1440×900. Lo que se evalúa en la página:

```js
async () => { await document.fonts.ready; return {
  desborda: document.documentElement.scrollWidth > innerWidth,
  fuentes: [...document.fonts].map(f => `${f.family}:${f.status}`),
  cookies: document.cookie, scripts: document.scripts.length,
  deFuera: performance.getEntriesByType('resource').map(r => r.name).filter(n => !n.startsWith(location.origin)) }; }
```

| Id | Quién | Qué se comprueba |
|---|---|---|
| N1 | Navegador | La consola no tiene errores ni avisos, en particular violaciones de CSP, en las dos anchuras |
| N2 | Navegador | `deFuera` está vacío, `cookies` vacío y `scripts` es 0 |
| N3 | Navegador | Las tres familias, «Atkinson Hyperlegible Next» (el texto), «Recursive Casual» (la marca y los títulos) y «Recursive Mono Casual» (las huellas), salen `loaded` (D39; la cursiva de Atkinson puede salir `unloaded` si la página no la usa) |
| N4 | Navegador | A 390 no hay desbordamiento horizontal (`desborda: false`) |
| N5 | Navegador | Capturas **de la vista** en las dos anchuras, miradas: **arriba del todo** (la cabecera y la banda del suelo al pie de la vista) y **a media página** (la red de filamentos dibujada), desplazando con `behavior: 'instant'` (ver `SKILL.md`, «Navegador»). Las secciones se ven como en `main`. La de página completa, si se hace, es solo un mapa de secciones: en ella la banda fija sale fuera de sitio y los filamentos no salen, y eso no es un hallazgo. Las capturas no se suben al repositorio. Una diferencia visual sin explicación es **P1**, no P0 |

## Persona

| Id | Quién | Qué se comprueba |
|---|---|---|
| H1 | Persona | En **Firefox** de escritorio (el soporte que se mira en este proyecto): la página se ve bien y la red de filamentos crece al desplazarse. La sesión le pide a la persona que lo mire, por el port-forward, y anota su respuesta. Sin respuesta, el frente queda sin ejercer: NO CONCLUYENTE |

## Prod (tras release-prod)

No es parte de `/validar-qa`: lo lanza el job `comprobar` de `release-prod` al acabar, con
`qa.py vX.Y.Z --prod --contenido <etiqueta>`, sin clúster ni credenciales. Espera hasta 20 minutos a
que la dirección pública de prod sirva en `/` lo que genera la versión con el contenido que acaba de
publicar (ArgoCD tarda unos minutos). Después pasa por esa dirección, con los mismos ids, los casos
que se ven desde fuera: **C1–C6 y B1–B3**. Sin Fase 0, servidor, logs, B4, navegador ni persona.

Escribe `prod-report.md`, que sube como asset de la release vX.Y.Z: la línea `**Veredicto: …**` y la
tabla de frentes, con un caso por fila. APTO si los nueve salen ✔, NO APTO con un ✖ y NO
CONCLUYENTE si alguno queda sin ejercer (prod no llegó a servir la versión, o Cloudflare retó al
equipo que comprueba). El flujo lo lee para marcar las casillas de «Post-despliegue» que citan
casos («C5 y C6 de validar-qa»). Si el contenido cambia mientras espera (D49, un push a
`documentos`), prod ya no sirve lo esperado y sale NO CONCLUYENTE: la casilla se pregunta a mano.
