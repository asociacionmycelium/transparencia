# 08 — Registro de cuentas de la v1

> **Propuesta, pendiente de decidir** (#78). Las decisiones propuestas están al final (DP1–DP5). Cuando se aprueben, pasan a [`01`](01-vision-y-decisiones.md). El ejemplo y su verificador están en [`registro/`](registro/README.md).

Cubre los pasos 3 (diseño RGPD del log) y 9 (arquitectura técnica) de la [hoja de ruta](06-hoja-de-ruta.md). Así, cuando haya cuenta bancaria y el ERP esté en marcha (D25), solo queda implementarlo.

## Alcance de la v1

- **Solo cuentas públicas.** El agente publicador lee los asientos contabilizados del ERP, o de un CSV mientras no lo haya, y los publica en lotes firmados (D4, D5). La plataforma los guarda en un registro verificable con anclaje y los enseña en una web sencilla.
- **Sin identidad.** La v1 no identifica a nadie y no tiene cuentas de usuario.
- **Las decisiones de la Junta** no van en este registro. Llegan desde [`votaciones`](https://github.com/asociacionmycelium/votaciones) con su propio contrato ([votaciones#7](https://github.com/asociacionmycelium/votaciones/issues/7), D37).

## De dónde sale el formato

La plataforma `votaciones` ya resolvió el mismo problema: un registro encadenado que se comprueba sin la plataforma, sin datos personales en la cadena, y del que se puede borrar un contenido sin romperla ([su registro](https://github.com/asociacionmycelium/votaciones/blob/main/docs/registro/README.md)). Este registro sigue sus convenciones, con etiquetas propias y sin depender de su código. Los dos proyectos siguen siendo independientes, y el formato se puede leer con cualquier lenguaje.

## Formato común

- **JSON canónico** (JCS, RFC 8785) antes de calcular un hash o de firmar, con dos restricciones:
  - las claves, en ASCII;
  - ningún número decimal: los importes van en **céntimos enteros**.

  Con esas restricciones, JCS es ordenar las claves, quitar los espacios y escribir en UTF-8.
- **Fechas:** la de una cabecera, en RFC 3339 y UTC (`2026-01-20T02:00:00Z`); la contable y la de corte, `AAAA-MM-DD`.
- **Hash con separación de dominio:** `H(etiqueta, datos) = SHA-256(etiqueta ‖ 0x00 ‖ datos)`, en hexadecimal.

  | Etiqueta | Para qué |
  |---|---|
  | `transparencia/v1/entrada` | Hash de una cabecera: encadena las entradas |
  | `transparencia/v1/contenido` | Compromiso del contenido de una entrada |
  | `transparencia/v1/sello` | Compromiso que se sella |

- **Formato:** cada objeto de primer nivel dice el suyo, con su versión: `transparencia/v1/registro`, `transparencia/v1/lote`, `transparencia/v1/asiento`.

## El registro

- **Una cadena por instancia.** Cada entidad tiene su instancia (D6) y su registro.
- **Una entrada por asiento**, con número correlativo `n`. Un hueco o un cambio de orden se detecta (D7).
- **La primera entrada es la apertura:** la entidad, su nombre, la moneda, el plan contable y el ejercicio.

Cada entrada tiene una **cabecera**, que se encadena, y un **contenido** aparte:

```json
{
  "cabecera": {
    "entidad": "asociacion-de-ejemplo", "n": 2, "tipo": "asiento",
    "fecha": "2026-01-20T02:00:00Z",
    "anterior": "<H(entrada, JCS(cabecera n-1)), o null en la primera>",
    "contenido": "<H(contenido, nonce ‖ JCS(contenido))>"
  },
  "contenido": { "formato": "transparencia/v1/asiento", … },
  "nonce": "<256 bits aleatorios, en hexadecimal, distinto en cada entrada>"
}
```

- La cabecera no lleva personas ni textos: solo la entidad, el número, el tipo, la fecha de publicación y dos hashes.
- La **cabeza** del registro es el hash de la última cabecera.

### El asiento

| Campo | Qué es |
|---|---|
| `fecha` | Fecha contable |
| `referencia` | Referencia del asiento en el ERP |
| `descripcion` | Qué es, en lenguaje llano |
| `lineas` | Cuenta del plan contable, descripción, `debe` y `haber` en céntimos. En cada línea, uno de los dos y no los dos. El asiento cuadra |
| `contraparte` | Opcional. `persona_juridica` con su nombre. `persona_fisica` **sin identificar**, salvo que conste su consentimiento (`nombre` y `consentimiento: true`): los cargos con retribución (D13) y los donantes que lo pidan |
| `justificante` | Opcional. SHA-256 del justificante publicado, ya anonimizado por el agente |
| `corrige` | Opcional. Número del asiento que corrige. La corrección es un asiento nuevo (D5): el original sigue contando |
| `sustituye` | Opcional. Número del asiento al que sustituye en la publicación: el original deja de contar. Sirve para suprimir un dato (ver «Protección de datos») |

Solo entran asientos **contabilizados**, nunca borradores (D5, `docs/02`).

## Lotes

- Cada día, el agente publica los asientos nuevos en un **lote**: el rango `[desde, hasta]` y la fecha de corte, que aplica el desfase de D5.
- **Lo que firma:**

  ```json
  {"formato": "transparencia/v1/lote", "entidad": "…", "desde": 6, "hasta": 7,
   "cabeza": "<cabeza del registro en n=hasta>", "corte": "2026-01-20"}
  ```

  La cabeza encadena todas las cabeceras anteriores, y cada cabecera compromete su contenido. Por eso una firma sobre la cabeza cubre todo lo publicado hasta ahí.
- **Los lotes van seguidos:** cada uno empieza donde acabó el anterior, y toda entrada está en un lote firmado.
- **La plataforma comprueba la firma** y la cadena antes de añadir nada. No tiene credenciales del ERP (D4): si la comprometen, solo puede dejar de publicar, no fabricar un lote.

### Firma

- Con **SSH**: `ssh-keygen -Y sign -n transparencia-lote`, con una clave Ed25519 del agente.
- Se verifica con un **fichero de firmantes autorizados**. Es el mismo modelo que la puerta de firmas del canal de contenido (D38, `web/firmantes`), y la clave se rota con `valid-before`.
- Es una herramienta estándar, sin dependencias: cualquiera comprueba un lote con `ssh-keygen -Y verify`.

## Sellado

- Por cada lote: `c = H("transparencia/v1/sello", nonce_sello ‖ cabeza)` en **OpenTimestamps**, con un `nonce_sello` aleatorio de 256 bits, nuevo en cada sello.
- **Las pruebas no son entradas de la cadena.** Van en la sección `sellos` de la exportación, con la cabeza, el nonce, `c` y la prueba de cada servicio.
- Fuera solo sale `c`: ni un dato ni la cabeza en bruto. Si se destruye `nonce_sello`, lo anclado queda sin vínculo con el registro.

## Protección de datos

Responde al conflicto entre el registro que no se borra y el derecho de supresión ([`05`](05-privacidad-y-legal.md#rgpd-frente-al-log-inmutable-conflicto-principal-pendiente)):

- **En la cadena no hay datos personales.** Solo cabeceras: números, tipos, fechas y hashes.
- **Las personas físicas salen sin identificar por defecto.** El agente anonimiza antes de firmar (D4). Con nombre, solo si consta su consentimiento.
- **Suprimir un dato que se publicó** (alguien retira su consentimiento, por ejemplo):
  1. el agente publica un asiento nuevo que **sustituye** al original, sin el dato;
  2. se destruyen el contenido y el nonce del original.

  Las sumas siguen cuadrando, porque cuenta el sustituto. La cadena sigue verificando, porque su cabecera se queda. El verificador avisa de que hay un contenido borrado.
- **El registro real no va en git.** Vive en el almacenamiento de la plataforma, donde un contenido se puede borrar de verdad. En git, el contenido borrado seguiría en el historial. El ejemplo de [`registro/`](registro/README.md) sí está en git porque es inventado.
- **Las copias de fuera no se pueden borrar.** Quien descargó una exportación antes de la supresión conserva el dato. Por eso nada sale con nombre por defecto, y quien consiente debe saberlo antes de consentir.
- **Lo que queda del original** es su cabecera, con un compromiso cuyo nonce ya no existe. Es la misma construcción que analiza [`documentos/analisis/votacion-electronica-y-actas.md`](https://github.com/asociacionmycelium/documentos/blob/main/analisis/votacion-electronica-y-actas.md#6-sellos-de-tiempo-y-cadenas-de-bloques), §6, con sus citas cotejadas. Ahí está lo que dicen las directrices del EDPB y lo que no está verificado.
- **Siguen pendientes:** la base jurídica de cada tratamiento, la EIPD y el registro de actividades de tratamiento (P-013).

## Verificación

- **Nivel 1**, con el [script de referencia](registro/registro_ejemplo.py), solo con la biblioteca estándar de Python y `ssh-keygen`:
  - la cadena y la numeración, sin huecos ni cambios de orden;
  - cada contenido frente a su compromiso;
  - que cada asiento cuadra, en céntimos enteros;
  - que `corrige` y `sustituye` apuntan a un asiento anterior, y que nadie sustituye dos veces el mismo;
  - que ninguna persona física sale con nombre sin consentimiento;
  - los lotes: seguidos, con la cabeza del registro y firmados por un firmante autorizado;
  - los sellos: el compromiso de cada uno. Las pruebas de OpenTimestamps se comprueban con `ots verify`.
- **En el navegador, no en la v1.** Una página que verifique necesita JavaScript, y la página no lleva (D26). Queda pendiente.

## Exportación y datos abiertos

- **El registro entero en JSON**, con sus lotes y sus sellos: es lo que lee el verificador.
- **Una vista CSV de los asientos** para quien solo quiere las cuentas.
- **IATI**, más adelante (`docs/02`).

## Lo que queda abierto

- El stack del agente y el de la plataforma, y su API (`docs/02` §Pendiente).
- El adaptador de Odoo, cuando el ERP esté en marcha (D25).
- El detalle contable: categorías, proyectos y fondos finalistas (paso 6 de la hoja de ruta).
- La página de verificación en el navegador (ver «Verificación»).

## Decisiones propuestas

| Id | Propuesta |
|---|---|
| DP1 | Alcance de la v1: **solo cuentas públicas**, sin identidad. Las decisiones de los órganos llegan desde `votaciones` (D37) |
| DP2 | **Registro con el formato de `votaciones`** y etiquetas propias, sin depender de su código: cabecera encadenada con un compromiso del contenido, una entrada por asiento y una cadena por instancia |
| DP3 | **Lotes firmados con SSH** (`-n transparencia-lote`), con un fichero de firmantes autorizados como el de D38 |
| DP4 | **Supresión por sustitución y borrado** del contenido y del nonce del original. Sustituye a la propuesta de crypto-shredding de `05` |
| DP5 | **Verificación de la v1 por línea de órdenes.** La página que verifica en el navegador queda pendiente por D26 |
