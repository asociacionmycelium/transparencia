# Proyectos: contrato de la ficha y de la foto de GitHub

Es el contrato de datos de la sección «Proyectos» (D48, [#79](https://github.com/asociacionmycelium/transparencia/issues/79)). Lo comparten cuatro piezas:
- el adaptador del sistema contable, que escribe la ficha ([#80](https://github.com/asociacionmycelium/transparencia/issues/80));
- `documentos`, que la guarda firmada en `datos/proyectos.json`;
- la orden que toma la foto de GitHub ([#81](https://github.com/asociacionmycelium/transparencia/issues/81));
- el generador de la página, que lee las dos ([#86](https://github.com/asociacionmycelium/transparencia/issues/86)).

El coste y las horas llegarán en una versión nueva del contrato ([#83](https://github.com/asociacionmycelium/transparencia/issues/83)).

| Fichero | Qué es |
|---|---|
| [`ejemplo-ficha.json`](ejemplo-ficha.json) | Una ficha inventada: tres proyectos de una entidad de ejemplo, uno sin repositorio y uno sin hitos |
| [`ejemplo-foto.json`](ejemplo-foto.json) | La foto de GitHub que le corresponde, con un hito que no cuadra con su épica |
| [`proyectos_ejemplo.py`](proyectos_ejemplo.py) | El comprobador de referencia: mira la forma de los dos ficheros y los cruza. Solo usa la biblioteca estándar |

## Comprobarlo

```bash
python3 docs/proyectos/proyectos_ejemplo.py docs/proyectos/ejemplo-ficha.json --foto docs/proyectos/ejemplo-foto.json
```

Sale `OK` con un aviso: en el ejemplo, un hito alcanzado tiene su épica abierta. Si la forma está mal, sale el primer error y termina con código 1. Los tests están en `tests/test_proyectos.py`.

## Los dos ficheros

Los dos son JSON en UTF-8, con las claves ordenadas, dos espacios de sangría y un salto de línea al final (`json.dumps(…, ensure_ascii=False, indent=2, sort_keys=True)`). Así, un cambio en `documentos` se lee en el diff. Cuando la ficha viaje en el lote del agente, irá en JSON canónico (JCS), como el registro de D43.

**Ninguno de los dos lleva la hora en que se hizo.** Con los mismos datos sale el mismo fichero. Así no hay un commit nuevo en `documentos` sin cambios, ni contenido nuevo cada 30 minutos. Cuándo cambió la ficha lo dice el commit que la firma.

**No hay campos opcionales ni campos de más.** Cada objeto lleva exactamente las claves de su tabla. Si falta una o sobra otra, quien lee el fichero se para. Un valor que puede faltar va como `null`, nunca se omite la clave.

### La ficha: `datos/proyectos.json` de `documentos`

```json
{
  "esquema": "transparencia/v1/proyectos",
  "proyectos": [ … ]
}
```

Los proyectos van ordenados por `id`. Cada proyecto:

| Clave | Tipo | Qué es |
|---|---|---|
| `id` | texto | Identificador estable: minúsculas, cifras y guiones (`^[a-z0-9]+(-[a-z0-9]+)*$`). El adaptador lo saca del nombre, sin tildes. Es único en la ficha. Es el ancla de la página (`#proyecto-<id>`) |
| `nombre` | texto | El nombre del proyecto en el sistema contable. No vacío |
| `descripcion` | texto | En texto plano, sin HTML. Los párrafos van separados por una línea en blanco. Sin las líneas `Repositorio:` (ver abajo). Puede estar vacía |
| `estado` | texto | Uno de `por-empezar`, `en-marcha`, `en-pausa`, `terminado` y `cancelado` |
| `repositorios` | lista de texto | Las direcciones `https://` de sus repositorios, en el orden de la descripción. Puede estar vacía: no todo proyecto tiene repositorio |
| `hitos` | lista | En el orden del sistema contable (`sequence`, luego el nombre). Puede estar vacía |

Cada hito:

| Clave | Tipo | Qué es |
|---|---|---|
| `nombre` | texto | El nombre del hito sin la referencia del final. No vacío |
| `referencia` | texto | La épica de GitHub a la que corresponde, completa: `propietario/repositorio#N` |
| `prevista` | fecha o `null` | La fecha prevista (`deadline`), `AAAA-MM-DD` |
| `alcanzado` | booleano | Si se alcanzó (`is_reached`) |
| `marcado` | fecha o `null` | El día en que se marcó alcanzado en el sistema contable (`reached_date`). `null` si no está alcanzado |

### La foto: la que escribe la orden de #81

```json
{
  "esquema": "transparencia/v1/proyectos-github",
  "epicas": { "propietario/repositorio#N": { … } },
  "versiones": { "propietario/repositorio": { … } o null }
}
```

- `epicas` lleva una entrada por cada `referencia` de la ficha, y ninguna más.
- `versiones` lleva una entrada por cada repositorio de GitHub de la ficha, y ninguna más. Un repositorio que no está en GitHub no entra. Si el repositorio aún no tiene ninguna versión, la entrada es `null`.

Cada épica:

| Clave | Tipo | Qué es |
|---|---|---|
| `estado` | texto | `abierta` o `cerrada` |
| `cerrada` | fecha o `null` | El día en que se cerró (`closed_at`, en hora de Madrid). `null` si está abierta |
| `hechas` | entero | Sub-issues cerradas (`sub_issues_summary.completed`) |
| `total` | entero | Sub-issues en total (`sub_issues_summary.total`). Puede ser 0. `hechas` no pasa de `total` |

Cada versión:

| Clave | Tipo | Qué es |
|---|---|---|
| `etiqueta` | texto | La etiqueta de la última versión publicada (`releases/latest`) |
| `fecha` | fecha | El día en que se publicó, en hora de Madrid |

La foto no lleva personas: ni autores, ni personas asignadas, ni comentarios, ni títulos de issues.

## Del sistema contable a la ficha

Lo que hace el adaptador (#80) con Odoo 19:

- **Qué proyectos.** Los `project.project` activos con la etiqueta `publico`, y solo esos. Nunca se filtra por la etapa: las etapas son de todo el sistema contable, y los proyectos internos también las tienen.
- **En qué idioma.** Lee con `lang` `es_ES` explícito. Sin él, una etapa puede salir con su nombre en inglés.
- **Campos que pide.** Solo estos, y nunca el registro entero:
  - de `project.project`, `name`, `description`, `stage_id` y `milestone_ids`;
  - de `project.milestone`, `name`, `deadline`, `is_reached`, `reached_date` y `sequence`.
- **El estado** sale del nombre de la etapa. Una etapa que no está en la tabla para el adaptador:

  | Etapa | `estado` |
  |---|---|
  | Por empezar | `por-empezar` |
  | En marcha | `en-marcha` |
  | En pausa | `en-pausa` |
  | Terminado | `terminado` |
  | Cancelado | `cancelado` |

- **Los repositorios.** Van en la descripción del proyecto, porque un campo propio pediría tocar los ajustes. Cada uno ocupa una línea propia de la forma `Repositorio: https://…`. El adaptador saca esas líneas de la descripción, en su orden, y las quita del texto.
- **La referencia de un hito.** Va al final de su nombre, entre paréntesis.
  - Forma corta, `(votaciones#1)`: se completa con el propietario del primer repositorio de GitHub del proyecto. Si el proyecto no tiene repositorio de GitHub, se para.
  - Forma completa, `(propietario/repositorio#1)`: se usa tal cual.

  Un hito sin referencia, o con otra forma, para el adaptador.
- **La descripción.** Pasa de HTML a texto plano: cada párrafo o salto de línea, una línea; los párrafos, separados por una línea en blanco; sin espacios de más.

## Lo que se publica de cada hito

- **No alcanzado.** Si su épica tiene sub-issues, `hechas` de `total`.
- **Alcanzado.** La fecha que se publica es la de `cerrada` de su épica en la foto. Si no hay foto, o la épica sigue abierta, es la de `marcado`, y la página dice que es la fecha en que se marcó. `marcado` no basta por sí solo: el sistema contable guarda el día en que alguien marcó el hito, no el día en que se cumplió.

## Comprobación cruzada

Un hito alcanzado tiene su épica cerrada, y un hito no alcanzado, su épica abierta. Si no cuadra, el generador lo avisa por la salida de errores y **no para**: el desfase se corrige en el sistema contable, y la página no tiene que dejar de salir mientras tanto.

Lo que sí para al generador es lo que rompe el contrato:
- una ficha o una foto que no tiene la forma de arriba;
- una referencia de la ficha que no está en la foto;
- una entrada de la foto que no viene de la ficha.

Sin foto, la sección sale sin el avance de GitHub y lo dice.
