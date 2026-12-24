# Agente publicador: adaptador de proyectos

Es el primer adaptador del agente publicador (D4, D44, D48; ver [`docs/01-vision-y-decisiones.md`](../docs/01-vision-y-decisiones.md) y [`docs/02-arquitectura.md`](../docs/02-arquitectura.md)).

Saca del sistema contable (Odoo 19) la ficha pública de cada proyecto, con el contrato de [`docs/proyectos/`](../docs/proyectos/README.md) (#79).

Hasta que exista el agente, una persona lo lanza junto al sistema contable y firma la salida en `documentos/datos/proyectos.json`. Cuando llegue el agente, solo cambia el transporte.

Solo usa la biblioteca estándar de Python.

## Qué lee

- Los proyectos activos con la etiqueta `publico`, y solo esos. Nunca se filtra por la etapa.
- Con `lang` `es_ES`.
- Por la API JSON-2 (`POST /json/2/<modelo>/<método>`).
- De `project.project`, solo `name`, `description`, `stage_id` y `milestone_ids`.
- De `project.milestone`, solo `name`, `deadline`, `is_reached`, `reached_date` y `sequence`.

La lista va escrita en el código (`CAMPOS_PROYECTO`, `CAMPOS_HITO`). Nunca pide el registro entero, ni tareas, personas asignadas, seguidores, partes de horas o autores. Lo que sobre en una respuesta no pasa a la ficha.

## La clave

La clave es de un usuario de solo lectura del sistema contable: puede leer proyectos e hitos y nada más.

La clave caduca. Cuando caduque, se genera otra para ese mismo usuario.

En el repositorio no hay ni claves ni la dirección del sistema contable. Llegan por el entorno, con las variables `ODOO_URL`, `ODOO_BD` y `ODOO_CLAVE`.

`ODOO_URL` tiene que ser `https://`, salvo `http://` a una dirección local (un reenvío de puerto). La clave no se pasa como argumento.

## Cómo se lanza

```bash
export ODOO_URL=https://… ODOO_BD=…
read -rs ODOO_CLAVE && export ODOO_CLAVE
python3 agente/adaptador_proyectos.py --salida ../documentos/datos/proyectos.json
python3 docs/proyectos/proyectos_ejemplo.py ../documentos/datos/proyectos.json
```

Sin `--salida`, la ficha sale por la salida estándar.

Si la carpeta de `--salida` no existe, la crea.

Con los mismos datos en el sistema contable sale el mismo fichero, así que no hay commit nuevo en `documentos` si nada cambió.

## Cuándo se para

Se para y no escribe nada en estos casos:

- un proyecto público sin etapa, o con una etapa que no está en la tabla del contrato;
- un hito sin la referencia al final de su nombre, en la forma del contrato;
- dos proyectos con el mismo id;
- una respuesta de error del sistema contable.

En todos sale `ERROR: …` y el código 1.

## Tests

Están en `tests/test_adaptador_proyectos.py`, con un sistema contable falso (`tests/odoo/`) y sin red.
