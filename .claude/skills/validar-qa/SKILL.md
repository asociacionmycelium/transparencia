---
name: validar-qa
description: Valida a fondo el entorno de QA de la página de transparencia antes de que una versión pase a prod. Comprueba contra qué se valida (versión, digest del código y del contenido, ArgoCD, la épica del flujo automático), el servidor y sus cabeceras, que el contenido servido es el del commit, que los logs no guardan datos de quien visita, y la página en el navegador y en Firefox. Da un veredicto APTO / NO APTO / NO CONCLUYENTE con evidencia y escribe el informe que lee release-prod. Úsala antes de promocionar cualquier versión a prod, y siempre que se pregunte "valida QA", "¿está lista para prod?", "damos el visto bueno", "podemos publicar esto".
---

# Validar QA antes de publicar

La página es pública y dice cosas de la asociación: una cabecera que falta, un recurso de fuera
o un log que guarda IP no se ven en la página, pero se publican igual. Lo que hay antes de QA no
mira lo desplegado: el CI de `imagen` prueba la imagen en un runner, no la que corre en el clúster
con sus manifiestos, su Service y su ArgoCD.

Esto es la puerta. `release-prod` solo promociona una versión si existe
`.claude/qa-reports/vX.Y.Z.md` y su línea de veredicto es exactamente `**Veredicto: APTO**`.
**El silencio no promueve**: una versión sin informe no pasa.

## Dos canales (D38)

Desde la `v0.4.0`, QA sirve dos imágenes: el **código** (`transparencia-web`: nginx, cabeceras,
estilo, fuentes) y el **contenido** (`transparencia-contenido`: las páginas que `genera.py` escribe
con `documentos`), que un initContainer copia a `/srv/contenido`. El contenido llega solo, sin
release, cada vez que cambia `documentos`.

- **Qué se valida.** La versión de código y el contenido que corre con ella: F0g y F0h dicen cuál
  y con qué commit de `documentos` se generó, y C5 lo genera de nuevo con el `genera.py` de la
  etiqueta y lo compara con lo servido. Si el contenido se generó con otra versión de código, F0g
  o F0h cortan: NO CONCLUYENTE.
- **El veredicto es del código.** Un cambio posterior de contenido no invalida el APTO de una
  versión: lo publica el canal de contenido con su puerta de firmas, y `release-prod` sigue mirando
  solo el digest de código. El informe dice qué commit de `documentos` se validó.
- **Hace falta `documentos`** al lado de este repositorio (o en `MYCELIUM_DOCUMENTOS`), para C5 y C6.

## Antes de empezar

- **Desde dónde.** Se valida desde un equipo con acceso al clúster (`kubectl` sobre el namespace
  `transparencia-qa` y las Applications de `argocd`), `gh` autenticado y el navegador de
  Playwright. Si falta alguno, el frente que lo necesita queda sin ejercer: NO CONCLUYENTE.
- **Dos caminos (D40).** QA está en la red local, y esa dirección **no se escribe** en este
  repositorio. Está además en `https://qa.asociacionmycelium.org`, detrás de Cloudflare, en la misma
  zona que prod: por ahí van los casos del borde (B1–B4), que ven lo que el port-forward no ve
  (el script que inserta Cloudflare, su caché de borde, el reto de Bot Fight Mode).
- **El equipo externo (B4).** El reto de Bot Fight Mode no sale desde todas las redes, así que B4
  se lanza en un equipo externo: `qa.py` recibe con `--remoto "<orden>"` una orden (por ejemplo,
  `ssh <equipo>`) a la que añade como último argumento la orden de `curl`. La orden la pone quien
  valida al lanzar el script: **no se escribe** en el repositorio ni en el informe, y `qa.py` no la
  imprime. Sin `--remoto`, B4 sale «—» y la validación no puede dar APTO.
- **Por dónde.** Por un port-forward al Service de QA, que no necesita saber la dirección:
  ```bash
  kubectl -n transparencia-qa port-forward svc/transparencia-web 18090:80   # en segundo plano
  ```
  Todo lo de abajo usa `http://127.0.0.1:18090`. Al acabar se cierra.
- **La épica.** El flujo automático (D30) dice si una versión se puede validar en la épica cuyo título empieza por
  esa versión (`v0.1.0 — …`), con la etiqueta `flow:release-lista` o `flow:release-bloqueada` y
  un comentario «flow · release» (decisiones 134-137 del flujo). Sin esa épica, el caso F0f sale
  ✖ y la validación no puede dar APTO.

## Invocación

| Forma | Qué hace |
|---|---|
| `/validar-qa vX.Y.Z` | Completa: la Fase 0 y todos los frentes contra esa versión. Es la única que puede dar APTO |
| `/validar-qa` | Igual, con la versión que QA corre ahora (la de F0a) |
| `/validar-qa rapida` | Solo la Fase 0 y los casos «Auto». **Siempre NO CONCLUYENTE**: sirve para diagnosticar |

## 1. Fase 0 y casos automáticos

```bash
python3 -B .claude/skills/validar-qa/scripts/qa.py vX.Y.Z --url http://127.0.0.1:18090 --remoto "<orden>"
```

Los casos están en [`casos.md`](casos.md). El script ejerce los F0, S, C, L y B y escribe una línea
por caso. `--publica` cambia la dirección pública de QA (por defecto, `https://qa.asociacionmycelium.org`).

- **Si corta en la Fase 0** (F0a–F0e, F0g, F0h), no se sigue: no se sabe contra qué se valida. NO
  CONCLUYENTE, con lo que dijo.
- **Si F0f sale ✖**, la épica no deja validar. En la completa, **no se sigue**: NO CONCLUYENTE, con
  las hijas de `bloquean` o lo que falte. En `rapida` se anota y se sigue.
- **Si un caso sale ✖ fuera de la Fase 0, es un P0 y la validación se para ahí.** No se siguen los
  frentes que falten: se escribe el NO APTO con lo ejercido, y lo demás «no ejercido (cerrada por
  P0)». Seguir solo cuesta tiempo, porque la versión siguiente lo vuelve a ejercer entero. Lo único
  que se completa es lo que da contexto al propio P0.

## 2. Navegador

Los casos N1-N5 de [`casos.md`](casos.md), con Playwright, contra el mismo port-forward, a 390×844
y a 1440×900. Las capturas se guardan en `.playwright-mcp/` (ignorado por git) y **no se suben**:
pasa siempre el nombre con ese prefijo (`.playwright-mcp/qa-vX.Y.Z-390-arriba.png`), porque sin
él Playwright la deja en la raíz del repositorio.

La evidencia de N5 son **capturas de la vista** (`browser_take_screenshot` sin `fullPage`), arriba
del todo y a media página, en cada anchura. La de página completa no sirve para mirar dos cosas:

- **La banda del suelo.** Desde #10 va fija al pie de la vista mientras se lee la superficie. La
  captura de página completa la pinta donde caía el pie de la primera vista (a 900 px en 1440×900),
  encima del texto de «Por qué existimos». En la vista real el texto pasa por detrás.
- **La red de filamentos.** Va con `animation-timeline`, ligada al desplazamiento: solo se dibuja
  al desplazar la página.

Si se hace, la de página completa vale solo como mapa de secciones, y lo que salga mal en ella de
esas dos cosas no es un hallazgo. Para desplazar, con `browser_evaluate`:

```js
() => { const top = (document.documentElement.scrollHeight - innerHeight) / 2;
        window.scrollTo({ top, behavior: 'instant' }); return scrollY; }
```

Tiene que ser `behavior: 'instant'`: la página tiene `scroll-behavior: smooth` y un `scrollTo` sin
él devuelve `scrollY = 0` cuando se captura. Antes de capturar, comprueba que `scrollY` es el que
pediste (`top: 0` para la de arriba).

## 3. Persona

H1 lo hace una persona en Firefox de escritorio. La sesión se lo pide, con lo que tiene que mirar y
por dónde (el port-forward en su equipo), y anota la respuesta tal cual. Sin respuesta, NO
CONCLUYENTE: no se da por mirado.

## 4. Consolidar y decidir

1. **Cuenta los casos ejercidos**, no las etiquetas, y que no haya ids repetidos (la salida tiene que
   venir vacía):
   ```bash
   grep -cE '^\| [FSCLBNH][0-9]+[a-z]? ' .claude/skills/validar-qa/casos.md
   grep -oE '^\| [FSCLBNH][0-9]+[a-z]? ' .claude/skills/validar-qa/casos.md | sort | uniq -d
   ```
2. **Escribe el informe** en `.claude/qa-reports/vX.Y.Z.md` con [`informe-plantilla.md`](informe-plantilla.md).
   El repositorio es público: el informe **no lleva** la dirección de QA en la red local, la orden
   de `--remoto`, nombres de nodo, el repositorio de despliegue, la cuenta de nadie ni datos de socios. Lo que `qa.py` imprime
   en stdout ya viene sin eso, y se copia tal cual. Lo de stderr (el detalle de un error) **no** se
   copia: puede llevar la dirección del clúster o rutas locales.
3. **Publícalo** como cualquier otro cambio: `scripts/guardia.sh`, el subagente
   `revisor-publicacion` sobre el rango, commit firmado en una rama y pull request con squash (D50).
   En `main` es la autoridad: lo que lee `release-prod`.
4. **Si es APTO**, baja el flag de prerelease: `gh release edit vX.Y.Z -R asociacionmycelium/transparencia --prerelease=false`.
   Es la señal, no la autoridad: el flag lo cambia cualquiera y no deja rastro en git.
5. **Si es NO APTO**, cada P0 va a la épica de **esa** versión (la de F0f), nunca a la siguiente:
   en una sección `### Del NO APTO de vX.Y.Z` con su casilla `- [ ] #N · <título>`, y un comentario
   en la épica con el veredicto y el enlace al informe (decisión 141 del flujo). Si el P0 no tiene
   issue, se propone el texto y **la persona decide** si se abre: el repositorio es público y una
   issue se publica.
6. **Cierra el port-forward** y di el veredicto en el terminal, en tres líneas: veredicto, cuántos
   P0, P1 y P2, y la frase que lo justifica.

## El veredicto

- **APTO**: ningún P0, y la Fase 0 y todos los frentes (Auto, con el borde incluido, Navegador y Persona) ejercidos.
- **NO APTO**: al menos un P0.
- **NO CONCLUYENTE**: ningún P0, pero algo sin ejercer, la Fase 0 cortada o la épica que no deja
  validar. Incluye siempre `rapida`.

No hay cuarta opción. **Un frente que no se pudo ejercer no cuenta como aprobado.**

## Qué no hacer

- **No validar contra prod.** QA es `transparencia-qa`; el script no sabe de otro namespace. A prod
  la mira `release-prod` al acabar, desde fuera (`qa.py --prod`, ver «Prod» en `casos.md`).
- **No escribir en QA** más que la petición de prueba de L1. No se reinician pods ni se toca ArgoCD:
  si algo hay que arreglar en el clúster, es un hallazgo.
- **No escribir la dirección de QA en la red local, nodos, el repositorio de despliegue ni la orden de
  `--remoto`** en el informe, en una issue ni en un comentario.
- **No editar un informe viejo** para cambiar su veredicto. Se valida otra vez y se escribe el
  informe de la versión nueva.
- **No leer el veredicto con `grep APTO`**: casa también con `NO APTO`.
- **No subir capturas** al repositorio.
