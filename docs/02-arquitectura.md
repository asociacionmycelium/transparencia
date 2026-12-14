# 02 — Arquitectura

## Principio: separación privado / público
```
[ERP / Excel / banco] ──► [Agente publicador (privado)] ──push lotes firmados──► [Plataforma pública]
      red de la entidad          sin puertos de entrada                       sin credenciales del ERP
```

### Agente publicador (privado)
- Corre junto al sistema contable, en la red de la entidad. Solo conexiones salientes.
- **Adaptadores** de origen: Odoo, ERPNext, CSV/Excel, ficheros bancarios (CAMT.053, Norma 43), API de Wise.
- El primero es el de **proyectos** (D48, [#80](https://github.com/asociacionmycelium/transparencia/issues/80)). Lee de Odoo la ficha pública de cada proyecto, con un usuario de solo lectura y una lista de campos escrita en el código. Hasta que exista el agente, una persona firma lo que escribe y lo sube a `documentos`.
- Extrae solo asientos **contabilizados** (nunca borradores).
- Filtra y anonimiza (personas físicas, datos de beneficiarios), firma el lote y lo envía.
- Proceso nocturno diario; desfase configurable por entidad.

### Plataforma pública
- Recibe lotes, verifica firma, los añade a un **log append-only** y los muestra.
- Si se compromete, no contiene datos privados ni acceso de vuelta al ERP.
- Habla un **modelo de datos propio y documentado**: es el contrato abierto entre agente y plataforma.

## Verificabilidad
- Log append-only firmado; las correcciones son asientos nuevos que referencian al original.
- Hash de cada lote diario anclado públicamente (OpenTimestamps / Bitcoin). Reutiliza la línea técnica del proyecto de crédito mutuo (log firmado + anclaje).
- Numeración correlativa: cualquier hueco es detectable.

## Datos abiertos
- API pública, exportación CSV/JSON.
- Export en estándar **IATI** (organisation file + activity file) para cooperación internacional; cada vez más financiadores lo exigen. Refuerza una futura vía AECID. Referencia: https://iatistandard.org/en/guidance/standard-overview

## Sistema contable (decidido el 25/11/2026, D25)
**Odoo Community 19.0 + módulos OCA.** Con los adaptadores, la elección no condiciona la plataforma.

Comprobado el 25/11/2026 en el código de cada rama de [odoo/odoo](https://github.com/odoo/odoo) y de los repositorios de [OCA](https://github.com/OCA):
- **Plan contable** de entidades sin fines lucrativos en el núcleo de Odoo (`l10n_es`, plantilla `es_assec`), en 18.0, 19.0 y 20.0.
- **Cuentas anuales** de pymes sin fines lucrativos (balance y cuenta de resultados): `l10n_es_mis_report` con `mis_builder`, en 19.0.
- **Extractos bancarios**: Norma 43 (`l10n_es_account_statement_import_n43`) y CAMT.053 (`account_statement_import_camt`); conciliación con `account_reconcile_oca`. Los tres en 19.0.
- **Informes y ejercicios**: `account_financial_report` y `account_fiscal_year`. AEAT: `l10n_es_aeat`, modelos 303 y 347.
- **Socios y cuotas**: Odoo quitó `membership` del núcleo en 19.0 y lo mantiene OCA (`vertical-association`). Sin portar a 19.0 todavía: `membership_extension`, la cuota de alta y las bajas.
- **Veri\*Factu**: `l10n_es_edi_verifactu` está en el núcleo Community (19.0, LGPL-3). Aplica solo a lo que la asociación facture con un sistema informático por operaciones con rentas sujetas y no exentas del Impuesto sobre Sociedades (art. 3.1.a del RD 1007/2023). Lo que no se factura, como las cuotas exentas de IVA, queda fuera (DGT V5929-26). Hoy no hay nada que facturar. Plazo de adaptación: 24 meses desde el 06/10/2026, según la redacción que dio el Real Decreto-ley 43/2026, pendiente de convalidación a 04/12/2026. Si no se convalida, qué plazo queda: **NO VERIFICADO**.

Por qué 19.0:
- **20.0**: OCA l10n-spain tiene 2 módulos en esa rama. No se puede usar todavía.
- **18.0**: OCA está más completo (66 módulos de l10n-spain frente a 37 en 19.0, con 13 migraciones abiertas). Pero se empieza sin datos que migrar, y en Community cada versión mayor es una migración con OpenUpgrade. Además, 19.0 trae la API JSON-2, que sustituye a XML-RPC (obsoleta desde 19.0, retirada anunciada para Odoo 22).

Descartados:
- **ERPNext**: sin plan contable español oficial (solo un módulo de pago de terceros). Su punto fuerte era el servidor MCP que trae de serie.
- **IA nativa de Odoo**: es de Enterprise. En el código Community de 20.0 no hay módulo `ai` ni `mcp`.

### Acceso de IA (MCP)
- [`erpipe-org/mcp-odoo`](https://github.com/erpipe-org/mcp-odoo) (MIT), autoalojado. No instala nada en Odoo: entra con un usuario de Odoo y respeta sus permisos. Usa JSON-2 con 19.0. Bloquea las escrituras por defecto (variable de entorno, token de aprobación y confirmación humana) y admite campos permitidos y denegados por modelo.
- Descartado [`ivnvxd/mcp-server-odoo`](https://github.com/ivnvxd/mcp-server-odoo): en producción exige el módulo `mcp_server` de la tienda de Odoo, con licencia propietaria OPL-1 y sin código público. Sin él solo queda un modo que su autor marca como de desarrollo.
- Reglas:
  - Un usuario de Odoo solo para el MCP, con los permisos mínimos.
  - Empieza en solo lectura. Cuando escriba, solo **borradores**, y los contabiliza una persona: así nada que haga la IA llega a la plataforma sin validar (D5 solo publica asientos contabilizados).
  - Mientras el modelo sea externo, el MCP deniega los campos personales de los socios (DNI, domicilio, IBAN). Con datos privados reales, modelo local.
- Riesgo: el autor vende una versión alojada (ERPipe). Si el proyecto libre se queda atrás, el MCP se cambia sin tocar Odoo.

### Alojamiento y copias
- Autoalojado en red privada, sin exposición a internet. El agente publicador solo hace conexiones salientes (D4).
- Copias del volcado de Odoo (base de datos y ficheros adjuntos), cifradas con age, en local y fuera del sitio donde se aloja. Previsto: Google Workspace for Nonprofits si la asociación es elegible tras la inscripción (lo valida Goodstack). Restauración ensayada.
- Puesta en marcha: con la cuenta bancaria. Hasta entonces sigue la hoja de cálculo.

## Despliegue
- Una instancia por entidad, autoalojable.
- Servicio gestionado por Mycelium en el futuro = Mycelium opera N instancias aisladas. Implica ser encargado del tratamiento de cada entidad (arts. 4.8 y 28 RGPD; detalle en el [doc 05](05-privacidad-y-legal.md#servicio-gestionado-futuro)).

## Hosting de la página publicable (decidido el 27/11/2026, D32–D35)
Hoy lo único que se publica es la página de [`web/`](../web/README.md) (D28): HTML y CSS estáticos, sin JavaScript propio ni datos de nadie. El hosting de la plataforma con datos sigue pendiente (abajo).

**Qué se sirve y dónde ([D32](01-vision-y-decisiones.md#decisiones-de-26112026)).** Una imagen propia y pública, `ghcr.io/asociacionmycelium/transparencia-web`: nginx sin privilegios con las cabeceras y lo que es código de `web/publico/` (estilo, icono, fuentes), para amd64 y arm64, que corre como uid 101 con el sistema de ficheros de solo lectura. Las páginas que genera `web/genera.py` con `documentos` llegan aparte, en `ghcr.io/asociacionmycelium/transparencia-contenido` (D38), y el despliegue las monta de solo lectura en `/srv/contenido`. La despliega por GitOps un clúster k3s, en dos entornos: **QA**, en la red local y, desde el 10/12/2026, también en `qa.asociacionmycelium.org`, por un túnel en la misma zona de Cloudflare que prod y sin control de acceso, para que le llegue lo mismo que a prod ([D40](01-vision-y-decisiones.md#decisiones-de-10122026)); y **prod**, en `asociacionmycelium.org` por un túnel de Cloudflare. Desde el 01/12/2026 prod sirve un borrador provisional, fuera de los buscadores, para que la Junta lo vea y lo apruebe ([D33](01-vision-y-decisiones.md#decisiones-de-26112026), P-012). Descartado: GitHub Pages, que no deja poner cabeceras propias.

**Cadena de publicación ([D34](01-vision-y-decisiones.md#decisiones-de-26112026)).** Cada push a `main` construye y prueba la imagen y la publica como `sha-<7>`. `release-qa` le pone la etiqueta `vX.Y.Z` en el mismo digest y la lleva a QA. La skill `validar-qa` revisa QA desde la red local y deja su informe en `.claude/qa-reports/vX.Y.Z.md`. `release-prod` lleva a prod ese mismo digest solo si el informe dice APTO y QA corre ese digest. Así, lo validado en QA es byte a byte el código que llega a prod. El contenido va por su canal, sin release (D38): con cada push a `main` de `documentos` (#93), además de varias veces al día por un cron sin hora garantizada, el workflow `contenido` lo genera para cada entorno con la plantilla de la versión que corre allí y lo publica, y solo si todos los cambios de `documentos` que enseña la página están firmados por una clave de `firmantes`. `release-qa` y `release-prod` escriben código y contenido en el mismo commit, para que un entorno no sirva la plantilla nueva con contenido viejo. Esto aplica desde la `v0.4.0`: las versiones anteriores llevan las páginas dentro de la imagen de código. Cómo se hace cada paso, en [`web/README.md`](../web/README.md#imagen).

**Cabeceras ([D33](01-vision-y-decisiones.md#decisiones-de-26112026)).** Las pone nginx desde `web/cabeceras`: CSP estricta, HSTS sin `includeSubDomains`, `Referrer-Policy: no-referrer`, `X-Content-Type-Options: nosniff` y caché larga para las fuentes. El HTML va con `Cache-Control: no-transform` para que Cloudflare no inserte su script de detección de bots ([D41](01-vision-y-decisiones.md#decisiones-de-10122026)); Bot Fight Mode sigue activo, y la CSP solo deja ejecutar un script que Cloudflare inserte con el nonce, distinto en cada respuesta. Sin analítica, Rocket Loader ni ofuscación de correos. Detalle en [`web/README.md`](../web/README.md#cabeceras).

**Logs ([D35](01-vision-y-decisiones.md#decisiones-de-26112026)).** nginx guarda un access log mínimo: hora, método, ruta sin la query, estado, bytes y tiempo. Ni la IP, ni el `User-Agent`, ni el `Referer`. No los recoge ningún sistema de logs: rotan en el nodo y se borran con el pod.

**Lo provisional.** Los manifiestos del despliegue viven en un repositorio GitOps de fuera de la organización, el del clúster donde corre la página. `release-qa` y `release-prod` escriben en él la versión y el digest, y el workflow `contenido` el digest del contenido, con la misma llave de despliegue. El repositorio y la llave van en secretos de Actions, porque los logs de este repositorio son públicos. Cuando la asociación tenga infraestructura propia, los manifiestos pasan a un repositorio suyo y la llave se rota (D32). No tiene fecha: depende de esa infraestructura.

**Depende de una sola persona (P-002).** El clúster lo opera una sola persona, y la organización de GitHub tiene una sola owner hasta que la Junta designe la segunda (P-002). Si esa persona falta, la página sigue servida mientras el clúster funcione, pero no hay nadie más que pueda arreglar un fallo del clúster ni administrar la organización. Moverla cuesta poco: la imagen es estática, sin estado ni secretos, y está pública en GHCR. Basta con arrancarla en otro sitio con el mismo contrato (puerto 8080, uid 101, raíz de solo lectura con `/tmp` escribible, el contenido montado de solo lectura en `/srv/contenido`, `GET /` responde 200), apuntar el dominio allí y cambiar los secretos de `release-qa`, `release-prod` y `contenido` al repositorio GitOps nuevo.

## Pendiente
De la plataforma con datos (agente publicador y plataforma pública): stack, dónde se aloja y API. Se decide cuando estén cerrados el alcance de la v1 y el diseño RGPD del log (doc 05). El alcance, el formato de los lotes, el registro, el sellado y la verificación están decididos en el [doc 08](08-registro-de-cuentas.md) (D42–D46, #78), con un ejemplo y su verificador en [`registro/`](registro/README.md).

## Fuentes
Cotejadas el 04/12/2026 en el texto consolidado vigente.
- [Real Decreto 1007/2023](https://www.boe.es/buscar/act.php?id=BOE-A-2023-24840) (Veri\*Factu): arts. 1 y 3.1.a y disposición final cuarta. Versión consolidada del 25/11/2026.
- [Real Decreto-ley 43/2026](https://www.boe.es/buscar/doc.php?id=BOE-A-2026-24701), disposición final primera: el plazo pasa a ser el de la letra b) de la disposición final cuarta del [Real Decreto 238/2026](https://www.boe.es/buscar/act.php?id=BOE-A-2026-7295), que se cuenta desde la [Orden HAC/1028/2026](https://www.boe.es/buscar/act.php?id=BOE-A-2026-20587), en vigor el 06/10/2026.
- [Ley 27/2014](https://www.boe.es/buscar/act.php?id=BOE-A-2014-12328), del Impuesto sobre Sociedades: arts. 9.3.a y 110. Versión consolidada del 23/11/2026.
- Consulta vinculante de la DGT [V5929-26](https://petete.tributos.hacienda.gob.es/consultas/?num_consulta=V5929-26), de 26/10/2026.
- [RGPD](https://eur-lex.europa.eu/legal-content/ES/TXT/?uri=CELEX:32016R0679): arts. 4.8 y 28. Sin actos modificativos a 04/12/2026.
