# CLAUDE.md — contexto para retomar este proyecto

## Qué es esto
Plataforma de transparencia **open source** impulsada por la Asociación Mycelium (asociación sin ánimo de lucro, Alcalá de Guadaíra, Sevilla). Publica cuentas, decisiones de los órganos de gobierno y propuestas/votaciones ciudadanas de forma verificable. Debe servir a **cualquier asociación** que quiera usarla e integrarla con su sistema, no solo a Mycelium.

Lee `README.md` y después `docs/` en orden. `docs/01-vision-y-decisiones.md` contiene el registro de decisiones: no las reabras sin que la Junta lo pida.

## Estado a 09/12/2026
- En `demo/` está la maqueta que es la **guía** de diseño (D26): una sola página, sin JavaScript, con datos de ejemplo. **No se toca** (D28).
- En `web/` está el borrador de la **página publicable** (D28). `web/genera.py` la escribe desde las fuentes reales del repo `documentos` (manifiesto, cambios firmados sin autor, asuntos de la Junta). `web/publico/` lleva el código y las plantillas; las páginas generadas van en la imagen `transparencia-contenido` (D38). Las secciones sin datos lo dicen y dejan un hueco oculto con su issue (#2 a #5). Lee `web/README.md` antes de tocarla.
- La asociación está constituida (9/11/2026) y con NIF provisional, pero la **inscripción en el Registro Nacional sigue en trámite** y **no hay cuenta bancaria**.
- Repositorios en GitHub, organización `asociacionmycelium`: este (`transparencia`, nombre provisional) y `documentos` (manifiesto, estatutos y registro de la Junta en `junta/`). Organización endurecida (D23); publicación con guardia y revisor (D22).
- Sistema contable decidido (D25, doc 02): Odoo Community 19.0 + OCA, con MCP autoalojado. Se pone en marcha cuando haya cuenta bancaria; la Junta debe conocerlo (P-011).
- Pendientes operativos en `docs/06-hoja-de-ruta.md`: segunda owner y fecha de la próxima Junta. Las citas legales de `docs/00`–`05` están cotejadas desde el 04/12/2026: cada doc lleva sus «Fuentes» y lo que no se pudo cerrar dice NO VERIFICADO. Dominio `asociacionmycelium.org` verificado en GitHub.
- Votaciones (D37, 02/12/2026, sustituye a D2): aquí no se vota ni se acuerda, solo se publica. Los órganos votan en el repositorio público `votaciones` (proyecto propio, con su backlog y sus decisiones), que entregará los acuerdos con un contrato de datos por decidir (votaciones#7). La votación ciudadana tampoco va aquí; dónde, por decidir. No se publica el voto de cada cargo, ni quién se apartó por conflicto, ni un recuento que lo deje deducir, hasta que haya un análisis propio (P-006, P-014). #4 y #5 ya lo dicen.
- Backlog de desarrollo en las issues del repositorio, con `prioridad-1..4` (D27), agrupadas en épicas con sub-issues (D29): hoy, #8, secciones con datos reales, y la épica de release del flujo #50 (`v0.4.0`, en prod; le queda la prueba de #48). Para elegir qué hacer, la skill `revisar-backlog`; `cerrar-sesion` las mantiene. El triaje deja fuera de las candidatas las épicas y lo que lleva el flujo (D36).
- Hay un flujo automático de desarrollo (D30) que trabaja las issues con `flow:ready`. Las issues con etiquetas `flow:*` no se tocan a mano. Haz `git pull` antes de tocar `web/`. Lo que el flujo pide como paso (Firefox, textos de la Junta) lo hace una persona. Sus commits de rama van firmados con una clave propia (D31).
- La `v0.4.0` (épica #50) está en prod, en el dominio, desde el 09/12/2026 (etiqueta `v0.4.0`, `9decd5b`; `validar-qa` dio APTO, `.claude/qa-reports/v0.4.0.md`): la tipografía de la marca (#49, D39, primera iteración hasta que haya logotipo), la tarjeta con la marca (#48), la página sin la promesa del voto de cada cargo (#51), «Llega cuando» en las secciones sin datos (#53), los asuntos de la Junta agrupados (#52) y los dos canales de D38 (#54, #55). **Canal de contenido (D38), en marcha y probado el 09/12/2026:** el workflow `contenido` (cada 30 minutos y a mano) genera las páginas con la plantilla de la versión de cada entorno, pasa la puerta de firmas de `firmantes`, publica `transparencia-contenido` y escribe su digest en el GitOps; un initContainer las copia a `/srv/contenido`. `regenera` ya no existe y `main` no recibe commits de regeneración. Las releases (`release-qa`, `validar-qa` con F0g, F0h y C5, `release-prod`) son del código y escriben los dos digests. En el dominio, el HTML solo difiere del contenido publicado en el script de detección de bots que Cloudflare inserta con nonce. La épica #50 se cerró el 09/12/2026, con la tarjeta probada en dos clientes (#48) y el test del `noindex` (#59). Siguiente versión: la `v0.5.0`; su épica lleva, como trabajo hecho en sesión, la dirección de la tarjeta con la huella de sus píxeles (`860b201`, #48: Telegram guardaba la imagen vieja), y #63 (Firefox no abre en la primera carga el enlace a un asunto de un grupo cerrado). Las líneas de estado de `CLAUDE.md` y `docs/06` no las toca el flujo, porque comparten línea con la salvaguarda del `noindex`: las pone al día el cierre. Logs sin IP en D35. #19 espera a la Junta (P-012). Después, enseñarlo a la Junta (P-012) y decidir si la **landing** definitiva sale de él o de Claude Design (`docs/07-landing.md`). El `noindex` se queda hasta que la Junta vea el texto de privacidad (P-012, `web/README.md`).

## Estilo de los textos públicos
Cercano, nada comercial, sin justificarse. Sin el marco moral "hacer el bien"; se habla de quien mira por su interés propio o por el interés común.

## Reglas que el producto debe respetar
- Licencia: **AGPL-3.0-or-later** para el software; CC BY-SA 4.0 para los textos institucionales (art. 6.1 de los Estatutos).
- Transparencia total: se publica todo, también lo trivial; el límite es cumplir los estatutos y el RGPD.
- Seguridad: la plataforma pública **nunca** tiene credenciales del sistema contable (ver `docs/02-arquitectura.md`).
- Nombres de producto: comprobar disponibilidad en OEPM y EUIPO antes de lanzar.
- Documentos institucionales: viven en el repositorio público `documentos`, separado de este. Nunca subir PDF firmados ni el acta fundacional; nunca DNI ni domicilios particulares. El domicilio social solo aparece en los Estatutos (y en el aviso legal si es obligatorio).

## Asuntos para la Junta
Lo que necesite conocimiento o acuerdo de la Junta Directiva se apunta en [`junta/pendientes.md`](https://github.com/asociacionmycelium/documentos/blob/main/junta/pendientes.md) del repositorio `documentos`, con su origen y el artículo de los Estatutos que lo ampara.

## Antes de cada push (obligatorio)
Hasta la inscripción no se publican datos de socios: ni nombres, ni nombres unidos a cargos, ni correos personales, ni domicilios.
1. Invoca el subagente `revisor-publicacion` con el rango que se va a subir (`git log origin/main..HEAD`; en el primer push, todo el árbol). Si devuelve BLOQUEAR, corrige antes de seguir.
2. El hook `pre-push` (`scripts/guardia.sh`) se ejecuta solo. No lo saltes con `--no-verify`.
