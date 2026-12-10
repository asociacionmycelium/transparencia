# Registro de cuentas: ejemplo y verificador de referencia

El formato está descrito en [`docs/08-registro-de-cuentas.md`](../08-registro-de-cuentas.md). Aquí está un ejemplo de ese formato y el script que lo genera y lo comprueba.

| Fichero | Qué es |
|---|---|
| [`ejemplo.json`](ejemplo.json) | Un registro inventado: la apertura y 6 asientos en 2 lotes firmados. Uno es una corrección y otro sustituye a un asiento cuya persona retiró el consentimiento, y el contenido de ese asiento está borrado |
| [`ejemplo.firmantes`](ejemplo.firmantes) | La clave pública del agente que firmó los lotes, en el formato de firmantes autorizados de `ssh-keygen` |
| [`registro_ejemplo.py`](registro_ejemplo.py) | Genera el ejemplo y lo comprueba. Es el verificador de referencia de nivel 1. Solo usa la biblioteca estándar de Python y `ssh-keygen` |

Todo el ejemplo es inventado: la entidad, las contrapartes y los importes. Las cuentas solo sirven de ilustración.

## Comprobarlo

```bash
python3 docs/registro/registro_ejemplo.py --comprobar docs/registro/ejemplo.json --firmantes docs/registro/ejemplo.firmantes
```

Sale `OK` con tres avisos: el contenido borrado del asiento 4 y los dos sellos sin prueba. El ejemplo no se ha enviado a OpenTimestamps.

La firma de un lote se puede comprobar también sin el script, con `ssh-keygen` y el objeto firmado en JSON canónico:

```bash
ssh-keygen -Y verify -f ejemplo.firmantes -I agente -n transparencia-lote -s lote.sig < lote.json
```

## Generar otro

```bash
python3 docs/registro/registro_ejemplo.py --generar DIR
```

Cada ejemplo sale con una clave nueva y nonces nuevos. La clave privada se borra al terminar y no se guarda nunca. Los tests están en `tests/test_registro.py`.
