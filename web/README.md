# Página publicable: lo que hay de verdad hoy

Es la página que se publica en el dominio. La Presidencia decidió el 27/11/2026 publicarla para enseñarla a la Junta, que puede pedir cambios o que se retire (P-012). Lleva `noindex` hasta que la Junta haya visto el texto de privacidad (P-012); la página de privacidad (#26) ya está publicada.

La maqueta de [`demo/`](../demo/README.md) es la guía de diseño y no se toca (D26, D28). Esta página sale de ella, pero solo enseña lo que existe. Lo que aún no tiene datos lo dice en la página, y en el código deja un hueco oculto (`<div class="hueco" hidden>`) con la issue que lo rellenará.

## Generarla y verla

```
python3 web/genera.py
python3 -m http.server 8765 --directory web/contenido
```

y abrir `http://127.0.0.1:8765/`. El generador lee el repositorio `documentos` del directorio de al lado (o el de `MYCELIUM_DOCUMENTOS`), usa solo la biblioteca estándar y se puede repetir: con las mismas fuentes, la página sale igual.

`genera.py` escribe la página (`index.html`, `privacidad.html` y `tarjeta.png`) en `web/contenido/`, que no se versiona, o en el directorio que le pases con `--salida`. En `web/publico/` deja la plantilla con las marcas `<!--G:…-->` vacías y, en `estilo.css`, el tramo de la red y la huella de cada fuente en su dirección (#71), que son código. Por eso `main` no cambia cuando cambia `documentos`.

Para ver qué cambiaría sin publicar nada: `python3 -B web/contenido.py genera`. Genera en `web/contenido/` con el código de esta copia y dice qué ficheros cambian respecto a lo que había.

## Comprobar que está al día

Lo versionado en `web/publico/` tiene que ser lo que deja `genera.py`: la plantilla con las marcas vacías y, en `estilo.css`, el tramo de la red y las huellas de las fuentes. Para comprobarlo:

```
python3 -B web/genera.py && git diff --exit-code -- web/publico
```

Si sale una diferencia, es que alguien ha tocado a mano la plantilla o que `genera.py` ha cambiado y falta subir el resultado. Un cambio en `documentos` no la mueve: eso es contenido y sigue su propio canal (ver «Regeneración»). Si el generador se para, lo dice el mensaje: una fuente que ha cambiado de forma, una seta sin filamento, un hueco a la vista, algo que la CSP bloquearía o unas cabeceras que no son las de `cabeceras`.

GitHub lo hace con el workflow `pagina` (`.github/workflows/pagina.yml`) en cada push y pull request, una vez al día a las 06:17 UTC y cuando se lanza a mano desde Actions. Saca `transparencia` y `documentos` uno al lado del otro, genera con `MYCELIUM_DOCUMENTOS` apuntando a `documentos` y falla si `web/publico` cambia. El autofix de la rama hace lo mismo.

Las firmas se comprueban contra `firmantes`, no contra la configuración de git de cada máquina. `genera.py` se la pasa a git solo para esa llamada (`-c gpg.ssh.allowedSignersFile=`), sin tocar la configuración global, y por eso la página sale igual aquí y en GitHub.

### Añadir una clave

`firmantes` tiene una línea por clave, `documentos namespaces="git" <tipo> <clave>`, y comentarios que empiezan por `#`. El principal es siempre `documentos`: ni correos ni nombres, tampoco en los comentarios. Cuando alguien más empiece a firmar los cambios de `documentos`:

1. Coge su clave pública de firma, la línea de su `.pub`, y quítale el comentario del final, que suele ser un correo o el nombre de una máquina. Quedan el tipo y la clave.
2. Añade al final de `firmantes` la línea `documentos namespaces="git" <tipo> <clave>`.
3. Comprueba que es la suya: la huella de `ssh-keygen -lf <su .pub>` tiene que ser la que da `git -C ../documentos log --format=%GK` en sus commits.
4. Sube el cambio de `firmantes`. `firmantes` va en el código: la clave nueva llega a la puerta de firmas con la siguiente release, y desde entonces sus cambios pasan de «No comprobada» a «Verificada».

Hasta entonces, sus cambios salen como «No comprobada».

Una clave no se borra nunca. Para dejar de reconocerla se añade a su línea `valid-before="AAAAMMDD"`, con la fecha de la retirada (`documentos namespaces="git" valid-before="AAAAMMDD" <tipo> <clave>`). git comprueba la firma con la fecha del commit, así que los cambios anteriores siguen saliendo «Verificada». Si se borrara la línea, la puerta de firmas pararía el contenido por todos los commits antiguos de esa clave.

**Límite.** Si una clave se compromete, `valid-before` no basta: la fecha del commit la pone quien firma, y quien tenga la clave puede firmar con una fecha anterior a la retirada.

### El squash de un pull request

En `documentos` los cambios entran por pull request con squash, y ese commit lo firma GitHub, no quien hizo el cambio. Esa firma solo dice que alguien con permiso lo unió, así que la clave de GitHub no está en `firmantes`. `firmas.py` da por bueno un squash si se cumplen las tres:

1. Su asunto acaba en `(#N)`, el número de su pull request, como lo pone GitHub.
2. Todos los commits de ese pull request están firmados por una clave de `firmantes`.
3. Su contenido es, byte a byte, el de unir esos commits al commit anterior de `main`.

Los commits del pull request se piden a GitHub (`refs/pull/N/head`), sin credenciales. Por eso generar la página necesita red: sin ella el generador se para, para no decir «No comprobada» de un cambio bien firmado.

Al unir un pull request en `documentos`:

- **Deja el `(#N)` al final del asunto**, y firma todos los commits de la rama.
- **No pulses «Update branch»**: añade a la rama un commit que firma GitHub. Si la rama se ha quedado atrás, ponla al día en local, con commits firmados.

Un squash que no cumple para el contenido, y no se arregla con otro commit, porque el historial de `main` no se reescribe. Mira las firmas de la rama antes de unirla.

**Límite.** El asunto del squash, que sale en la tabla de cambios, solo lo firma GitHub: se comprueba el contenido del cambio, no su mensaje.

## Qué hay aquí

| Fichero | Qué es |
|---|---|
| `genera.py` | Lee las fuentes y escribe la página (lo que hay entre `<!--G:…-->`) en `contenido/`, o en `--salida`. En `publico/` deja la plantilla con las marcas vacías |
| `contenido.py` | La lógica del canal de contenido (D38): genera con la versión de un entorno, pasa la puerta de firmas y lee y escribe el overlay. Sin argumentos de versión, es el modo local de «qué cambiaría». Lo lanzan los workflows `contenido`, `release-qa` y `release-prod` (ver «Regeneración»). También toma la foto de GitHub de la sección «Proyectos» (`contenido.py foto`, D48; ver «La foto de GitHub») |
| `firmas.py` | Qué cambios de `documentos` valen como firmados, también el squash de un pull request. Lo usan la tabla de `genera.py` y la puerta de `contenido.py` (ver «El squash de un pull request») |
| `proyectos.py` | El contrato de la sección «Proyectos» (D48): la forma de la ficha y de la foto de GitHub, y su cruce. Es copia literal de la parte de lectura de `docs/proyectos/proyectos_ejemplo.py`, porque la página se regenera solo con `web/`; un test comprueba que no se separan |
| `contenido/` | Lo que escribe `genera.py`: `index.html`, `privacidad.html` y `tarjeta.png`, y la foto de GitHub (`proyectos-github.json`) si se le pasa con `--github`. No se versiona |
| `cabeceras` | Las cabeceras HTTP de la página, en formato `_headers`. El servidor de la imagen (#15) las toma de aquí. No se despliega |
| `firmantes` | Las claves públicas con las que se firman los cambios de `documentos` (formato `allowed_signers` de ssh-keygen). Un cambio sale como «Verificada» solo si lo firma una de ellas, en cualquier máquina. No se despliega |
| `publico/` | El código que se sirve, tal cual: plantillas, estilo, icono y fuentes. El contenido no está aquí |
| `publico/index.html` | La plantilla de la página, con las marcas `<!--G:…-->` vacías. Sin JavaScript (D26) |
| `publico/privacidad.html` | La plantilla de la página de privacidad (#26). Su texto, entre `<!--G:privacidad-->`, sale de `documentos/privacidad.md`; el pie es el mismo de `index.html` |
| `publico/estilo.css` | Todo el aspecto. Solo lo que usa la página; el resto está en `demo/estilo.css`. El final, entre `/*G:red*/` y `/*/G:red*/`, lo escribe `genera.py`: el tramo del scroll en el que crece cada trazo de la red. Las direcciones de las fuentes (`url("fuentes/…?v=…")`) también las escribe `genera.py`, con la huella de cada fichero (#71) |
| `publico/favicon.svg` | El icono de la pestaña: una seta como las de la cabecera, tierra sobre albero. Escrito a mano |
| `contenido/tarjeta.png` | La imagen de la tarjeta al compartir (Open Graph), de 1200×630. La dibuja `genera.py` con el color de la superficie, las setas y el arranque de la red de `publico/estilo.css` y la propia página, y la marca de `marca.json` (#48). No se edita a mano ni se versiona |
| `publico/fuentes/` | Atkinson Hyperlegible Next para el texto (subconjunto latino de Fontsource) y Recursive Casual y Recursive Mono Casual para la marca y las huellas (D39), todas con licencia SIL OFL 1.1, servidas desde aquí: la página no pide nada a terceros |
| `marca.json` | La marca, en polígonos ya aplanados: «Asociación Mycelium» y la hifa que sale de la «y». La lee `genera.py` para la tarjeta. No se edita a mano |
| `marca.py` | Escribe `marca.json` desde la misma fuente que `fuentes.py`. Es una herramienta para cuando cambie la marca: necesita fontTools, y ni `genera.py` ni la imagen la usan |
| `fuentes.py` | Recorta las dos de Recursive desde la fuente de google/fonts fijada por commit. Es una herramienta para cuando cambien las fuentes: necesita fontTools, y ni `genera.py` ni la imagen la usan |
| `imagen/` | Las imágenes. La de código sirve `publico/` con nginx (#15): `Dockerfile`, `nginx.py`, que escribe la configuración de nginx desde `cabeceras`, y `comprueba.py`, que mira las cabeceras de lo que se sirve. Ver «Imagen» |
| `imagen/Dockerfile.contenido` | La imagen de contenido (D38): solo `FROM` y `COPY`, con los tres ficheros en `/contenido/` |
| `imagen/contenido.sh` | Prueba y publica la imagen de contenido. Dos modos: `--solo-prueba`, antes de entrar en GHCR, y `--publica`, con la sesión abierta |

## De dónde sale cada sección

| Sección | Fuente | Hoy |
|---|---|---|
| Superficie (titular y tres tramos) | `documentos/manifiesto.md` | Real |
| Estado del registro | `ESTADO` en `genera.py`, escrito a mano | Constituida; inscripción en trámite |
| A la vista de todos | `manifiesto.md` y `git log` de `documentos` | Real: últimos cambios con fecha, qué cambió y firma, comprobada contra `firmantes`; sin autor |
| Proyectos | La ficha de `documentos/datos/proyectos.json` (D48) y la foto de GitHub de `--github` (#81) | Una ficha por proyecto con su estado, sus repositorios y sus hitos, y junto a cada hito lo hecho de su épica (#86). Sin ficha, dice que saldrán cuando se firme la primera. El coste y las horas: hueco #84 |
| Cuentas | ERP (D25) | Vacía; hueco #2 |
| Decisiones: acuerdos | `votaciones` (D37); qué se publica, P-006 | Vacía; hueco #4 |
| Decisiones: asuntos abiertos | `documentos/junta/pendientes.md` | Real, agrupados por estado (#52). Si pasan al ERP, se decide en #4 |
| Propuestas | Lo que entregue la plataforma donde se vote (D37, doc 04) | Vacía; hueco #5 |
| Datos | Lotes del ERP | Vacía; hueco #3 |
| «Llega cuando» (Cuentas, Proyectos, Decisiones, Propuestas, Datos) | `LLEGA_CUANDO` en `genera.py`, escrito a mano: lo que falta y la decisión o la issue donde consta (#53) | Bajo el título de cada sección mientras tiene su hueco oculto; en Proyectos, al final, justo antes de su hueco (`LLEGA_AL_FINAL`, #86). Cuando se quita el hueco, desaparece sola |
| Una invitación | `manifiesto.md` | Real; el correo de contacto lo valida la Junta (P-012) |
| Red de filamentos | Sin lotes: un filamento por seta, sembrado con el nombre, que se afina y se apaga hacia abajo | Con lotes, la huella del último (#2) |
| El suelo | `SETAS` en `genera.py`: las setas sobre una franja de tierra con el arranque de cada filamento | Se queda al pie de la pantalla mientras se lee la superficie y se asienta al llegar (`sticky`, sin animación, #10). Desde 88rem bajan las setas con él; más estrecho, solo la línea del suelo, para no tapar el texto |
| Privacidad (`privacidad.html`) | `documentos/privacidad.md`, con la fecha de su último commit | Real. El texto lo conoce la Junta (P-012) |
| Pie (las dos páginas) | `PIE` en `genera.py` | Real; «Información general», por escribir (#19) |
| Tarjeta al compartir | Los `og:*` del `<head>`: el nombre, el titular de `manifiesto.md` y `tarjeta.png` | Con la marca (#48). Probada en Telegram (#23) |

## Reglas
- Nada inventado: si no hay dato, la sección lo dice.
- Ningún dato de socios: ni nombres, ni autores de commits, ni correos personales. El domicilio, solo dentro de los Estatutos enlazados (D15).
- Si una fuente cambia de forma (falta una sección del manifiesto, cambian las columnas de `pendientes.md`), el generador se para en vez de publicar algo a medias.
- La red de filamentos también para el generador: cada seta tiene su filamento, ninguna rama empieza a crecer antes de que su madre llegue a donde nace y ningún punto se sale de la franja de la red.
- `privacidad.md` tiene que llevar exactamente las secciones de `SECCIONES_PRIVACIDAD`, en ese orden y con texto, y estar en el historial de `documentos`; si no, el generador se para. Un texto sin subir no se publica.
- Ningún hueco a la vista: si un `class="hueco"` pierde `hidden`, el generador se para.
- Cada sección con un hueco oculto lleva bajo su título (al final, junto al hueco, en las de `LLEGA_AL_FINAL`) la línea «Llega cuando» de `LLEGA_CUANDO`: lo que falta y dónde consta (una decisión de `docs/01` o una issue), sin fechas ni compromisos. Si a una sección con hueco le falta su línea, o `LLEGA_CUANDO` nombra una sección que no está, el generador se para (#53).
- Ni el voto de cada cargo ni quién se apartó (D37): si el texto escrito a mano de una página, fuera de los bloques `<!--G:…-->`, lo promete, el generador se para. Lo que llega de `documentos` no se mira: es el registro de la Junta (#51).
- Lo que sale de `documentos` se dice desde fuera: «este repositorio» en `pendientes.md` sale en la página como «el repositorio documentos» (`desde_fuera` en `genera.py`, #6).
- Los asuntos de la Junta salen agrupados por estado, en el orden en que aparece cada estado en `pendientes.md`, con la cuenta en cada grupo y abierto solo «en orden del día» (`ESTADO_ABIERTO` en `genera.py`); un estado nuevo crea su grupo solo. Lo que va entre paréntesis en el estado sale bajo el asunto. Cada asunto tiene su dirección (`#p-001`). Un id que no sea `P-` y cifras, un id repetido o un asunto sin estado (o con solo un paréntesis, #64) paran el generador (#52).
- La tarjeta al compartir apunta a `URL` de `genera.py` (hoy `https://asociacionmycelium.org/`): si la página se publica en otro dominio (#15), se cambia ahí y se regenera. La imagen solo se reescribe si cambian sus píxeles, y el generador se para si `estilo.css` no da los colores o si pesa 300 KB o más.
- La página cumple la CSP de `cabeceras`: ni `style=`, ni `<style>`, ni `<script>` (tampoco con nonce), ni manejadores `on…=`, ni recursos de fuera, y en `estilo.css` ni `@import` ni `url()` de fuera. Si no, el generador se para. Por eso las variables de cada trazo de la red van en `estilo.css` y no en el atributo `style`.
- `cabeceras` lleva exactamente las de `CABECERAS` en `genera.py`; si no, el generador se para. Para cambiar una cabecera se cambian las dos, y #15 la recoge del fichero.
- `estilo.css` y cada fuente van con su huella en la dirección (`estilo.css?v=…`, `fuentes/….woff2?v=…`: los 12 primeros caracteres del SHA-256 del fichero), como la tarjeta. Tras una release, la página nueva pide el CSS y las fuentes de su versión, aunque la caché de Cloudflare o la del navegador guarden los de antes con la dirección vieja (#71). Las escribe `genera.py`: en `estilo.css`, en cada `url()` de `fuentes/`; en las dos páginas, en el bloque `<!--G:recursos-->` del `<head>`, con las fuentes de `PRECARGA` (con la misma dirección que en `estilo.css`) y el propio `estilo.css`. El generador se para si `estilo.css` pide una fuente que no está en `publico/fuentes/`, si la pide de otra forma que `url("fuentes/…")` o si se precarga una fuente que `estilo.css` no pide.
- La ficha de proyectos (`documentos/datos/proyectos.json`) y la foto de GitHub (`--github`) tienen que cumplir el contrato de [`docs/proyectos/`](../docs/proyectos/README.md), y la foto tiene que cubrir la ficha justo; si no, el generador se para. Sin ficha o sin foto no se para: lo dice. Un hito que no cuadra con su épica se avisa por la salida de errores y no para (D48, #81).

## Tests

```
uv run pytest
```

Sin `uv`, con un entorno virtual y las versiones fijadas con hash que usa el CI: `python3 -m venv /tmp/venv && /tmp/venv/bin/pip install --require-hashes -r tests/requirements.txt && /tmp/venv/bin/python -B -m pytest -q -p no:cacheprovider`. El workflow `tests` los pasa en cada push y en cada pull request.

Usan fuentes de ejemplo propias (`tests/fuentes/`), sin el repositorio `documentos`, y escriben sobre una copia de `publico/` en un directorio temporal: aquí no tocan nada. La página generada se lee de la copia del contenido, no de `publico/`. Si un test escribe en el `publico/` de aquí, la batería falla al terminar y dice qué ficheros han cambiado. Comprueban que cada seta tiene su brote y que la red para si falta uno, que ninguna rama empieza a crecer antes de que su madre llegue, que con la misma semilla la red sale igual y que con las mismas fuentes la página no cambia al regenerar.

`tests/test_firmas.py` prueba `firmas.py` sin red: qué squash pasa la puerta y cuáles no (un commit de la rama sin firmar o de otra clave, contenido de más, el número de otro pull request).

`tests/test_contenido.py` prueba `contenido.py` (la puerta de firmas con un `documentos` de prueba firmado con una clave temporal, `valid-before`, la etiqueta, «sin cambios», `lee` y `escribe`) y que `contenido.sh --solo-prueba` se niega con una sesión de GHCR abierta. `tests/test_imagen.py` prueba la configuración de nginx, que las dos imágenes comparten base y `comprueba.py --contenido`.

`tests/test_foto.py` prueba `contenido.py foto` sin red, con respuestas de GitHub inventadas (`tests/github/respuestas.json`); la foto que sale es la de prueba, `tests/github/foto.json`. `tests/test_pagina_github.py` prueba `genera.py --github`: con la misma ficha y la misma foto, la página sale igual, y sin foto o sin ficha no se para. `tests/test_pagina_proyectos.py` prueba la sección pintada: el orden de los proyectos, la referencia corta o completa, las fechas de los hitos, el trazo que crece y las variantes sin ficha, sin foto y sin proyectos (#86).

La batería lleva también `tests/test_registro.py`, que prueba el registro de cuentas y su verificador de referencia (`docs/registro/`, D43–D46). Y `tests/test_triaje.py`, que prueba el triaje de la skill `revisar-backlog` (D36) sin llamar a `gh` y sin usar `tests/fuentes/` ni `publico/`: si falla, el fallo está en `.claude/skills/revisar-backlog/scripts/triaje.py`, no en `web/`.

## Contraste
Medido con WCAG 2 (mínimo AA, 4,5:1) el 26/11/2026 (#6). Sobre `--tierra`: texto y enlaces 12,98:1, tenue 6,74:1, lila 6,27:1, albero 7,82:1; tinta sobre albero, 8,53:1.

En pantalla ancha el texto no llega a la franja de la red. En pantalla estrecha (≤52rem) la red pasa por detrás del texto: por eso allí es más tenue y `--tenue` sube al 75 % de hifa. Con dos troncos cruzados detrás, el peor caso, el tenue da 4,56:1 y el albero 4,52:1. Si cambian los colores o la opacidad de la red, hay que volver a medirlo.

## Cabeceras

Las pone el servidor de la imagen (#15), que las toma de `cabeceras` y las comprueba con `curl -I` contra ese mismo fichero. Las de `/*` valen para todas las rutas, también para `/fuentes/*`. `{NONCE}` es una marca: `_headers` no tiene nonces por petición, así que el servidor pone en su lugar un valor aleatorio distinto en cada respuesta (en nginx, `$request_id`).

| Cabecera | Valor | Por qué |
|---|---|---|
| `Content-Security-Policy` | `default-src 'self'; script-src 'nonce-{NONCE}' 'strict-dynamic'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'` | La página no pide nada fuera del dominio: si algo así se cuela, el navegador no lo carga. `script-src` no es `'none'` por Cloudflare: el HTML va con `no-transform` y Cloudflare no inserta su script de detección de bots (D41), pero Bot Fight Mode sigue activo y, si vuelve a insertar algo, le pone el nonce que lee de esta cabecera (en una `<meta>` no le vale). La página sigue sin JavaScript propio: un `<script>` que se colara en ella no lleva el nonce y no se ejecuta. Sin `'self'` ni `'unsafe-inline'`. `form-action` va aparte porque `default-src` no la cubre, y la página no tiene formularios |
| `Strict-Transport-Security` | `max-age=31536000` | Un año solo por HTTPS. Sin `includeSubDomains`, para no forzar HTTPS en los nombres internos que cuelgan del dominio. Sin `preload` |
| `Referrer-Policy` | `no-referrer` | Al seguir un enlace, el otro sitio no sabe de dónde viene la visita |
| `X-Content-Type-Options` | `nosniff` | El navegador no adivina el tipo de un fichero |
| `Cache-Control`, solo en `/fuentes/*` | `public, max-age=31536000, immutable` | Una fuente se descarga una vez: si cambia, cambia la huella de su dirección (#71) y se pide de nuevo |
| `Cache-Control`, solo en `/`, `/index.html` y `/privacidad.html` | `no-transform` | Cloudflare no toca el HTML (D41, #74): no inserta su script de detección de bots, por el que Firefox no llegaba a la fila de un asunto en algunas primeras cargas (#63), y la página que se ve es byte a byte la publicada. Tampoco la vuelve a comprimir: llega con el gzip de nginx. Solo en el HTML: el estilo, el icono y la tarjeta siguen sin `Cache-Control`, y las fuentes con el suyo |

Desde la `v0.6.0`, con `no-transform`, el HTML que sirve Cloudflare es byte a byte el `index.html` del contenido generado: el de la imagen `transparencia-contenido` del entorno, el mismo que deja `genera.py` en `web/contenido/` con esa versión y ese commit de `documentos`. Hasta la `v0.5.0` llevaba además ese script, con el nonce de la respuesta.

Con `<meta http-equiv>` en la página se perdería casi todo: HSTS no vale en una meta, `X-Content-Type-Options` y la caché de las fuentes tampoco, una CSP en `<meta>` no admite `frame-ancestors` y Cloudflare no lee el nonce de ahí. Por eso van en el servidor.

## Regeneración

Lo que sale de `documentos` (D38) no pasa por `main` ni por una release: lo publica el workflow `contenido` (`.github/workflows/contenido.yml`) en su propia imagen, `ghcr.io/asociacionmycelium/transparencia-contenido`. Se ejecuta con cada push a `main` de `documentos`, varias veces al día por un cron y a mano desde Actions, para QA y para prod, uno detrás de otro (ver «Cuándo se ejecuta»). Antes, el job `foto` toma la foto de GitHub de la ficha de proyectos y fija el commit de `documentos` (ver «La foto de GitHub»). Para cada entorno:

1. Lee del repositorio GitOps la versión de código que corre allí.
2. Genera la página con la plantilla y el `genera.py` de esa etiqueta, nunca con los de `main`, con `documentos` en el commit que fijó el job `foto` y, si la hay, con su foto.
3. Pasa la puerta de firmas: todos los commits de `documentos` que tocan lo que lee la página, también los de una rama que entró con un merge y el propio merge, y los que enseña la tabla de cambios, tienen que estar firmados por una clave de `firmantes` (los de esa etiqueta). El squash de un pull request vale si lo están sus commits (ver «El squash de un pull request»). Si alguno no lo está, se para, dice cuáles (los 7 primeros caracteres) y no publica nada.
4. Si el overlay ya declara ese contenido, acaba sin hacer nada.
5. Lo prueba como `imagen`: nginx de esa versión en solo lectura y uid 101, con el contenido montado como en el clúster, `comprueba.py` y los tests de la versión.
6. Entra en GHCR, publica `transparencia-contenido:<versión>-doc<7 del commit de documentos>` sin atestaciones (D34) y sale. Las etiquetas OCI dicen la versión de código y el commit de `documentos`. Una etiqueta ya publicada no se mueve. Si se generó con la foto de GitHub, la etiqueta lleva además `-gh<7 del SHA-256 de la foto>`: con la misma foto sale la misma etiqueta, y una foto nueva da una etiqueta nueva.
7. Escribe el digest en el overlay del entorno. Si no encuentra la entrada de la imagen de contenido, falla en rojo: no sale en verde sin desplegar.

El código de la versión (`genera.py` y sus tests) corre antes de entrar en GHCR y sin la llave del GitOps. Nada de lo que imprime el workflow dice el repositorio GitOps. No comparte grupo de concurrencia con `release-qa` ni `release-prod`; si el push choca con otro commit, se trae, se rebasa y se reintenta una vez antes de fallar.

Un cambio firmado en `documentos` llega así a QA y a prod en unos minutos, con la plantilla de la versión de cada entorno. El modo local (`python3 -B web/contenido.py genera`) está en «Generarla y verla», y los tests, en «Tests».

Esto aplica desde la `v0.4.0`. Las versiones anteriores llevan las páginas dentro de la imagen de código, y `contenido` no publica nada para ellas.

### Cuándo se ejecuta (#93)

- **Con cada push a `main` de `documentos`.** Lo lanza allí el workflow `avisa-contenido`, con un token de una GitHub App de la organización: un token que dura una hora, solo para este repositorio y solo con `actions: write`. Con él solo se puede lanzar `contenido` tal como está en `main`, porque `contenido` no admite entradas. El identificador de la App va en una variable de `documentos` (`CONTENIDO_APP_CLIENT_ID`) y su clave privada, en un secreto (`CONTENIDO_APP_KEY`). Sin la variable, `avisa-contenido` no hace nada.
- **Por el cron** (`7,37 * * * *`). GitHub no garantiza la hora de un cron y, con carga, se salta ejecuciones: entre el 10 y el 14/12/2026 lo lanzó una o dos veces al día. Se queda como red de respaldo y es lo único que pone al día la foto de GitHub cuando avanza una épica, porque eso no es un push a `documentos`.
- **A mano**, desde Actions.

Si no hay nada nuevo, termina en «sin cambios» y no publica nada, así que lanzarlo de más no cuesta más que el tiempo de la ejecución.

### La foto de GitHub (D48, #81)

La sección «Proyectos» enseña junto a cada hito lo hecho de su épica y, por repositorio, la última versión. El generador no se lo pide a GitHub: lee una foto, con el contrato de [`docs/proyectos/`](../docs/proyectos/README.md). Con la misma foto y la misma ficha, la página sale igual.

```
GITHUB_TOKEN=… python3 -B web/contenido.py foto --salida /tmp/proyectos-github.json
python3 -B web/contenido.py genera --github /tmp/proyectos-github.json
```

- `contenido.py foto` lee la ficha (`datos/proyectos.json` de `documentos`, o la de `--ficha`). De cada referencia de hito pide a la API de GitHub el estado de su épica, el día en que se cerró y lo hecho de sus sub-issues; de cada repositorio de GitHub, su última versión. Las fechas, en hora de Madrid. Comprueba la foto con el contrato antes de escribirla. No lleva la hora en que se tomó ni personas (ni autores, ni asignados, ni comentarios, ni títulos): si nada cambia, sale el mismo fichero.
- El token va en `GITHUB_TOKEN`, de solo lectura. Sin él, la orden usa la API sin autenticar. No se imprime nunca.
- Sin ficha, no escribe nada y sale con 0. Si GitHub responde algo que no es 200 ni 404, sin excluir un 403 o un 429, se para y no reintenta. La página sale entonces sin el avance de GitHub.
- `genera.py --github <foto>` comprueba la foto contra la ficha y la guarda en la salida como `proyectos-github.json`. Sin `--github`, con un `--github` que no existe o sin ficha, no se para y lo dice. Se para si la foto no cumple el contrato o no cubre la ficha justo.
- `contenido.py genera --github <foto>` se la pasa al `genera.py` de la versión si la versión la entiende (trae `web/proyectos.py`) y `documentos` tiene la ficha. Entonces la etiqueta del contenido es `<versión>-doc<7>-gh<7>`, y `proyectos-github.json` va en la imagen de contenido para poder regenerar la misma página. nginx no lo sirve. `contenido.sh --publica` comprueba que la etiqueta y la foto cuadran.

**En los workflows (#88).** `contenido`, `release-qa` y `release-prod` empiezan por un job `foto`, con el `GITHUB_TOKEN` de solo lectura (`contents: read` e `issues: read`) y sin ningún secreto del GitOps:

1. Saca `main` de este repositorio y el último commit de `documentos`, y fija ese commit.
2. Lanza `contenido.py foto`. Si hay foto, la deja como artefacto de la ejecución (un día). Sin ficha, no hay foto ni aviso.
3. Si la orden falla (un 403, un 429, una épica que no existe), el workflow lo avisa con un `::warning::` y sigue.

El job que genera espera al de la foto, pero sale aunque este falle. Saca `documentos` en el commit que fijó la foto: si la ficha cambiara entre los dos, la foto ya no la cubriría y el generador se pararía. Baja la foto si la hay y solo entonces pasa `--github`. Ese job no llama a la API de GitHub. Sin foto, el contenido sale sin el avance de GitHub y con la etiqueta `<versión>-doc<7>`; la siguiente ejecución con foto lo vuelve a publicar con `-gh<7>`.

## Pendiente de P-012

La página ya se publica en el dominio (#15). Quedan, a la espera de la Junta (P-012):

- La meta `robots` del `<head>`: se quita cuando esté cotejada la información legal que debe llevar la página (aviso legal y privacidad).
- El aviso de borrador: `<p class="borrador">` y el «(borrador)» del título.
- La «Información general» del pie (#19).

La página de privacidad (#26) ya está: la meta `robots` se queda hasta que la Junta haya visto el texto, que es suyo (P-012).

## Imagen
La página se sirve desde una imagen propia, `ghcr.io/asociacionmycelium/transparencia-web` (D32, #15): nginx sin privilegios con las cabeceras, `estilo.css`, `favicon.svg` y `fuentes/`. Sirve `/`, `/index.html`, `/privacidad.html` y `/tarjeta.png` desde `/srv/contenido`, que monta el despliegue de solo lectura. Ni las páginas, ni `genera.py`, ni `firmantes`, ni este README entran en ella.

La imagen de contenido, `ghcr.io/asociacionmycelium/transparencia-contenido`, lleva los tres ficheros de la página en `/contenido/` y, si se generó con ella, la foto de GitHub (`proyectos-github.json`), que nginx no sirve, con la misma base nginx (mismo digest) que la de código: trae `cp`, que usa el `initContainer` del despliegue para dejarlos en el directorio que sirve nginx. Su `Dockerfile.contenido` solo tiene `FROM` y `COPY`. La publica el workflow `contenido` y las releases (ver «Regeneración»).

Esto aplica desde la `v0.4.0`. Las versiones anteriores llevan las páginas dentro de la imagen de código, y `contenido` no publica nada para ellas.

**Cómo se construye.** `imagen/Dockerfile`, con `web/` como contexto. La primera etapa ejecuta `imagen/nginx.py`, que lee `cabeceras` y escribe `nginx.conf`. La segunda copia esa configuración y el código de `publico/` sobre `nginx-unprivileged`, fijada por digest. Dependabot mantiene al día los digests de las dos imágenes base. La etapa final no tiene `RUN`, así que la variante arm64 sale sin emulación.

**El contrato con el clúster.** Escucha en el 8080 y corre como uid 101. Con la raíz de solo lectura escribe solo en `/tmp` (pid y temporales de nginx). El contenido se monta de solo lectura en `/srv/contenido`. Sin él, `GET /` da 404 y las sondas no dejan el pod listo: no hay página de reserva. `GET /` devuelve 200 con el contenido montado, y es lo que miran las sondas. Lleva `linux/amd64` y `linux/arm64`. Si algo de esto cambia, cambian a la vez los manifiestos del despliegue.

**Las cabeceras salen de `cabeceras`.** `nginx.py` traduce el bloque `/*` al nivel del servidor, con `always`, para que un 404 también lleve la CSP. `/fuentes/*` pasa a `location /fuentes/`, donde se repiten las de `/*`: en nginx, un `add_header` dentro de una location anula los heredados. Una ruta sin `*` es exacta (`/`, `/index.html`, `/privacidad.html`) y va dentro de su `location =` del contenido, con las de `/*` repetidas: así el HTML lleva `Cache-Control: no-transform` (D41). Si la ruta exacta no tiene `location =` en la imagen, se para. La marca `{NONCE}` pasa a ser `$request_id`, 128 bits aleatorios por petición. Si `cabeceras` no trae la CSP con el nonce, HSTS, `Referrer-Policy` y `nosniff`, o trae una ruta que no sabe traducir, se para y no se construye nada.

**Los logs no guardan quién visita (#25).** El formato `sinip` registra la hora, el método, la ruta sin la query, el estado, los bytes y el tiempo. No registra la IP, ni `X-Forwarded-For`, ni `CF-Connecting-IP`, ni `User-Agent`, ni `Referer`. No hay `real_ip`: la dirección que ve nginx es la del túnel, no la de la persona. Se queda un access log, y no `access_log off`, porque es lo único que deja ver los 404 y la carga: el despliegue no tiene métricas propias. Los 404 no pasan al error log (`log_not_found off`), que sí apuntaría el cliente y el `Referer`. **Cuánto duran (#25, medido el 27/11/2026).** Lo que nginx escribe se queda en los logs del contenedor, en el nodo donde corre. No los recoge ningún sistema de logs. El nodo los rota por tamaño: como mucho 5 ficheros de 10 MiB por contenedor, y se borran cuando se borra el pod, es decir, con cada versión nueva o al moverlo de nodo. No hay un plazo fijo: con unos 100 bytes por petición, caben del orden de medio millón de peticiones. Comprobado en QA con `X-Forwarded-For`, `CF-Connecting-IP`, `User-Agent`, `Referer` y query inventados: ninguno aparece en `kubectl logs`.

**Construir y probar en local**, desde la raíz del repositorio:

```
docker buildx build --load -t transparencia-web:local -f web/imagen/Dockerfile web/
python3 web/genera.py
docker run --rm -d --name web --read-only --tmpfs /tmp --user 101:101 -v "$PWD/web/contenido:/srv/contenido:ro" -p 8080:8080 transparencia-web:local
python3 web/imagen/comprueba.py http://127.0.0.1:8080 --contenido web/contenido
```

`comprueba.py` pide la raíz, `privacidad.html`, una fuente y una ruta que no existe. Compara cada cabecera con `cabeceras`, comprueba que el nonce cambia en cada petición, que no hay cookies y que el servidor no dice su versión. Vale igual contra QA desde la red local. Contra prod, o contra la dirección pública de QA (D40), no vale tal cual, porque responde Cloudflare: puede poner sus cookies `__cf_bm` y `cf_clearance` y, en las versiones sin `no-transform` (hasta la `v0.5.0`), inserta su script de detección de bots (D33, D41). Lo que llega por Cloudflare lo miran los casos del borde de `validar-qa` (B1–B4).

**En GitHub** lo hace `.github/workflows/imagen.yml`. En cada pull request construye la imagen, genera el contenido y la arranca como en el clúster (solo lectura, uid 101, sin capacidades, con el contenido montado), pasa `comprueba.py` y comprueba que los logs no guardan ni la IP, ni el `User-Agent`, ni el `Referer`, ni la query. En cada push a `main`, y cuando se lanza a mano, hace lo mismo y además publica la imagen multiarquitectura como `sha-<7 primeros del commit>`. No despliega: a QA se llega con una release `vX.Y.Z` y a prod con `release-prod`, que promocionan el mismo digest sin reconstruir (D32).

### Llevar a QA

Se lanza a mano `release-qa` desde Actions, sobre `main`, con la versión (`vX.Y.Z`). No reconstruye nada:

1. Genera el contenido con esa versión, con `documentos` en el commit que fija el job `foto` y con su foto si la hay, y lo prueba con la imagen `sha-<7>` del commit. Las dos cosas se hacen antes de entrar en GHCR, sin ninguna sesión abierta.
2. Entra en GHCR, comprueba que la imagen `sha-<7>` del commit trae amd64 y arm64, y le pone la etiqueta `vX.Y.Z` en el **mismo digest**.
3. Publica el contenido y sale de GHCR.
4. Crea una prerelease `vX.Y.Z` en ese commit.
5. Escribe en el overlay de QA los dos digests, el de código y el de contenido (`newTag` y `digest`: la imagen queda como `…:vX.Y.Z@sha256:…`, y manda el digest), en el mismo commit del GitOps. El despliegue lo recoge solo.

Se puede relanzar con la misma versión si falla a mitad: solo se para si esa versión ya apunta a otra imagen u otro commit.

Los manifiestos están, de forma temporal, en un repositorio GitOps de fuera de la organización (D32). El workflow lo saca de dos **secretos**: `GITOPS_REPO`, el nombre, y `GITOPS_SSH_KEY`, una llave de despliegue con escritura solo en ese repositorio. Los logs de este repositorio son públicos y solo los secretos salen enmascarados, así que ni el nombre ni el remoto se imprimen. El paso 5 solo se hace si la variable `ENABLE_BUMP` vale `true`.

**Rotar la llave:** se genera otra (`ssh-keygen -t ed25519 -C transparencia-gitops`), se da de alta como llave de despliegue con escritura en el repositorio GitOps y se borra allí la vieja, se reescribe el secreto (`gh secret set GITOPS_SSH_KEY < <privada>`) y se borra la privada del disco. Cuando la asociación tenga su propio repositorio GitOps, se cambia `GITOPS_REPO`, se mueven los manifiestos y se rota la llave.

### Llevar a prod

Primero se valida la versión en QA con la skill `/validar-qa vX.Y.Z` (`.claude/skills/validar-qa/`). Se ejecuta desde la red local, por un port-forward al Service de QA, y además por la dirección pública de QA, `qa.asociacionmycelium.org`, que está detrás de Cloudflare en la misma zona que prod (D40): ahí mira el HTML con lo que inserta Cloudflare, las cabeceras, el estilo y las fuentes de la caché de borde y el reto de Bot Fight Mode, este último desde un equipo externo. Termina con un informe en `.claude/qa-reports/vX.Y.Z.md`, que se sube a `main` como cualquier otro cambio. La épica de la versión tiene que llevar `vX.Y.Z — ` al principio del título para que el flujo diga si se puede validar.

Después se lanza a mano `release-prod` desde Actions, sobre `main`, con la misma versión. No construye ni etiqueta nada: es una puerta. Solo escribe en el overlay de prod la versión y el digest que corre QA si se cumplen las cinco condiciones:

1. Existe la release.
2. El informe de QA existe en `main` y su línea de veredicto es exactamente `**Veredicto: APTO**`.
3. QA declara esa versión con el mismo digest que tiene en GHCR.
4. La imagen trae amd64 y arm64.
5. La versión no es anterior a la que corre prod.

Además, genera, prueba y publica el contenido de esa versión (con la foto y el commit de `documentos` del job `foto`, y con la puerta de firmas, antes de entrar en GHCR) y escribe los dos digests, código y contenido, en el mismo commit del GitOps. Un entorno nunca sirve la plantilla nueva con contenido viejo, ni al revés. La puerta del APTO sigue mirando solo el digest de código.

Usa los mismos secretos y la misma variable que `release-qa`. Prod se sirve en el dominio desde el 01/12/2026, con lo que D33 pedía antes: la página de privacidad (#26) y los logs sin IP (#25).
