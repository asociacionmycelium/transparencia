#!/usr/bin/env python3
"""Registro de cuentas de la v1 (docs/08): genera un ejemplo inventado y lo comprueba.

Es el verificador de referencia de nivel 1. Usa solo la biblioteca estándar y `ssh-keygen`:

    registro_ejemplo.py --generar DIR
        Escribe DIR/ejemplo.json y DIR/ejemplo.firmantes con una clave Ed25519 temporal,
        que se borra al terminar: la privada no se guarda nunca.

    registro_ejemplo.py --comprobar FICHERO --firmantes FIRMANTES
        Comprueba la cadena, los compromisos, los asientos, las correcciones, los lotes con
        su firma y los sellos. Sale con 0 si todo está bien (con avisos, si los hay) y con 1
        si algo falla.

Todo el ejemplo es inventado: la entidad, las contrapartes, los importes y las cuentas.
"""
import argparse
import hashlib
import json
import re
import secrets
import subprocess
import sys
import tempfile
from pathlib import Path

FORMATO = "transparencia/v1/registro"
FORMATO_LOTE = "transparencia/v1/lote"
FORMATO_APERTURA = "transparencia/v1/apertura"
FORMATO_ASIENTO = "transparencia/v1/asiento"
ESPACIO_FIRMA = "transparencia-lote"          # el namespace de `ssh-keygen -Y`
TIPOS = ("apertura", "asiento")
FECHA_HORA = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z")
FECHA = re.compile(r"\d{4}-\d{2}-\d{2}")
HEX64 = re.compile(r"[0-9a-f]{64}")


# ---------- Formato común ----------

def jcs(obj):
    """JSON canónico (RFC 8785) con las restricciones de docs/08: claves ASCII y ningún decimal."""
    revisa_jcs(obj)
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def revisa_jcs(obj, ruta="$"):
    if isinstance(obj, float):
        raise ValueError(f"{ruta}: número decimal; los importes van en céntimos enteros")
    if isinstance(obj, dict):
        for clave, valor in obj.items():
            if not clave.isascii():
                raise ValueError(f"{ruta}: clave no ASCII: {clave!r}")
            revisa_jcs(valor, f"{ruta}.{clave}")
    elif isinstance(obj, list):
        for i, valor in enumerate(obj):
            revisa_jcs(valor, f"{ruta}[{i}]")


def h(etiqueta, datos):
    """H(etiqueta, datos) = SHA-256(etiqueta ‖ 0x00 ‖ datos), en hexadecimal."""
    return hashlib.sha256(etiqueta.encode("ascii") + b"\x00" + datos).hexdigest()


def compromiso(nonce, contenido):
    return h("transparencia/v1/contenido", bytes.fromhex(nonce) + jcs(contenido))


def hash_entrada(cabecera):
    return h("transparencia/v1/entrada", jcs(cabecera))


def sello(nonce_sello, cabeza):
    return h("transparencia/v1/sello", bytes.fromhex(nonce_sello) + bytes.fromhex(cabeza))


def objeto_lote(lote):
    """Lo que firma el agente: el rango, la cabeza del registro en `hasta` y la fecha de corte."""
    return {"formato": FORMATO_LOTE, "entidad": lote["entidad"], "desde": lote["desde"],
            "hasta": lote["hasta"], "cabeza": lote["cabeza"], "corte": lote["corte"]}


# ---------- Firma con ssh-keygen ----------

def firma_ssh(privada, datos):
    with tempfile.TemporaryDirectory() as d:
        f = Path(d) / "lote"
        f.write_bytes(datos)
        subprocess.run(["ssh-keygen", "-q", "-Y", "sign", "-f", str(privada), "-n", ESPACIO_FIRMA, str(f)],
                       check=True, capture_output=True)
        return Path(f"{f}.sig").read_text(encoding="ascii")


def verifica_ssh(firmantes, firmante, datos, firma):
    with tempfile.TemporaryDirectory() as d:
        sig = Path(d) / "lote.sig"
        sig.write_text(firma, encoding="ascii")
        r = subprocess.run(["ssh-keygen", "-Y", "verify", "-f", str(firmantes), "-I", firmante,
                            "-n", ESPACIO_FIRMA, "-s", str(sig)], input=datos, capture_output=True)
        return r.returncode == 0


# ---------- Generar el ejemplo ----------

ENTIDAD = "asociacion-de-ejemplo"
FIRMANTE = "agente"


def asiento(fecha, referencia, descripcion, lineas, contraparte=None, **extra):
    c = {"formato": FORMATO_ASIENTO, "fecha": fecha, "referencia": referencia,
         "descripcion": descripcion,
         "lineas": [{"cuenta": cta, "descripcion": d, "debe": debe, "haber": haber}
                    for cta, d, debe, haber in lineas]}
    if contraparte:
        c["contraparte"] = contraparte
    c.update(extra)
    return c


def contenidos_ejemplo():
    """Los contenidos del ejemplo, por orden. Cuentas e importes son ilustrativos."""
    justificante = hashlib.sha256(b"factura inventada de ejemplo").hexdigest()
    return [
        ("apertura", "2026-01-20T02:00:00Z",
         {"formato": FORMATO_APERTURA, "entidad": ENTIDAD, "nombre": "Asociación de ejemplo",
          "moneda": "EUR", "plan_contable": "PGC ESFL", "ejercicio": "2026"}),
        ("asiento", "2026-01-20T02:00:00Z",
         asiento("2026-01-12", "ERP/2026/0001", "Cuota anual de una persona socia",
                 [("572", "Banco", 3000, 0), ("720", "Cuotas de asociados", 0, 3000)],
                 {"tipo": "persona_fisica"})),
        ("asiento", "2026-01-20T02:00:00Z",
         asiento("2026-01-14", "ERP/2026/0002", "Alojamiento de la página, enero",
                 [("629", "Otros servicios", 1210, 0), ("572", "Banco", 0, 1210)],
                 {"tipo": "persona_juridica", "nombre": "Alojamientos de Ejemplo S.L."},
                 justificante=justificante)),
        ("asiento", "2026-01-20T02:00:00Z",
         asiento("2026-01-15", "ERP/2026/0003", "Reembolso de un gasto adelantado",
                 [("629", "Otros servicios", 2550, 0), ("572", "Banco", 0, 2550)],
                 {"tipo": "persona_fisica", "nombre": "Persona de Ejemplo", "consentimiento": True})),
        ("asiento", "2026-01-20T02:00:00Z",
         asiento("2026-01-16", "ERP/2026/0004", "Donación",
                 [("572", "Banco", 5000, 0), ("740", "Donaciones", 0, 5000)],
                 {"tipo": "persona_fisica"})),
        # Lote 2: una corrección y una sustitución.
        ("asiento", "2026-01-23T02:00:00Z",
         asiento("2026-01-19", "ERP/2026/0005", "Corrección: el alojamiento de enero eran 10,00 €, no 12,10 €",
                 [("572", "Banco", 210, 0), ("629", "Otros servicios", 0, 210)],
                 {"tipo": "persona_juridica", "nombre": "Alojamientos de Ejemplo S.L."},
                 corrige=3)),
        ("asiento", "2026-01-23T02:00:00Z",
         asiento("2026-01-15", "ERP/2026/0003", "Reembolso de un gasto adelantado",
                 [("629", "Otros servicios", 2550, 0), ("572", "Banco", 0, 2550)],
                 {"tipo": "persona_fisica"},
                 sustituye=4)),
    ]


LOTES_EJEMPLO = [(1, 5, "2026-01-17"), (6, 7, "2026-01-20")]
BORRADOS_EJEMPLO = [4]      # retiró el consentimiento: su contenido se sustituye por el n.º 7 y se borra


def genera(directorio):
    directorio = Path(directorio)
    directorio.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as d:
        privada = Path(d) / "agente"
        subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C", "agente de ejemplo",
                        "-f", str(privada)], check=True, capture_output=True)
        tipo, cuerpo = Path(f"{privada}.pub").read_text(encoding="ascii").split()[:2]
        firmantes = f'{FIRMANTE} namespaces="{ESPACIO_FIRMA}" {tipo} {cuerpo}\n'

        entradas, anterior, cabezas = [], None, {}
        for n, (tipo_entrada, fecha, contenido) in enumerate(contenidos_ejemplo(), start=1):
            nonce = secrets.token_hex(32)
            cabecera = {"entidad": ENTIDAD, "n": n, "tipo": tipo_entrada, "fecha": fecha,
                        "anterior": anterior, "contenido": compromiso(nonce, contenido)}
            anterior = cabezas[n] = hash_entrada(cabecera)
            entradas.append({"cabecera": cabecera, "contenido": contenido, "nonce": nonce})

        lotes, sellos = [], []
        for desde, hasta, corte in LOTES_EJEMPLO:
            lote = {"entidad": ENTIDAD, "desde": desde, "hasta": hasta, "cabeza": cabezas[hasta],
                    "corte": corte, "firmante": FIRMANTE}
            lote["firma"] = firma_ssh(privada, jcs(objeto_lote(lote)))
            lotes.append(lote)
            nonce_sello = secrets.token_hex(32)
            sellos.append({"hasta": hasta, "cabeza": cabezas[hasta], "nonce": nonce_sello,
                           "c": sello(nonce_sello, cabezas[hasta]),
                           "pruebas": [{"servicio": "opentimestamps", "prueba": None,
                                        "nota": "ejemplo: sin enviar"}]})

    for n in BORRADOS_EJEMPLO:
        entradas[n - 1]["contenido"] = entradas[n - 1]["nonce"] = None

    registro = {"formato": FORMATO, "entidad": ENTIDAD, "entradas": entradas, "lotes": lotes, "sellos": sellos}
    (directorio / "ejemplo.json").write_text(
        json.dumps(registro, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (directorio / "ejemplo.firmantes").write_text(firmantes, encoding="ascii")


# ---------- Comprobar ----------

def comprueba(registro, firmantes):
    """Devuelve (errores, avisos). Sin errores, el registro está bien."""
    errores, avisos = [], []
    if registro.get("formato") != FORMATO:
        return [f"el formato no es {FORMATO}"], avisos
    entidad = registro.get("entidad")
    entradas = registro.get("entradas") or []
    if not entradas:
        return ["el registro no tiene entradas"], avisos

    cabezas, asientos, sustituidos = {}, {}, {}
    anterior = None
    for i, e in enumerate(entradas, start=1):
        cab = e.get("cabecera") or {}
        n = cab.get("n")
        if n != i:
            errores.append(f"la entrada {i} dice n={n}: falta una entrada o están desordenadas")
            break
        if cab.get("entidad") != entidad:
            errores.append(f"n={n}: la entidad no es la del registro")
        if cab.get("tipo") not in TIPOS or (cab.get("tipo") == "apertura") != (n == 1):
            errores.append(f"n={n}: tipo {cab.get('tipo')!r} fuera de sitio (la apertura es la n=1 y solo ella)")
        if not FECHA_HORA.fullmatch(str(cab.get("fecha"))):
            errores.append(f"n={n}: la fecha de la cabecera no es RFC 3339 en UTC")
        if cab.get("anterior") != anterior:
            errores.append(f"n={n}: no encadena con la entrada anterior")
        try:
            anterior = cabezas[n] = hash_entrada(cab)
        except ValueError as ex:
            errores.append(f"n={n}: cabecera no canónica: {ex}")
            break

        contenido, nonce = e.get("contenido"), e.get("nonce")
        if contenido is None and nonce is None:
            avisos.append(f"n={n}: contenido borrado; no se comprueba lo que depende de él")
            asientos[n] = None
            continue
        if contenido is None or not HEX64.fullmatch(str(nonce)):
            errores.append(f"n={n}: contenido y nonce van juntos: los dos o ninguno")
            continue
        try:
            if compromiso(nonce, contenido) != cab.get("contenido"):
                errores.append(f"n={n}: el contenido no es el que compromete la cabecera")
                continue
        except ValueError as ex:
            errores.append(f"n={n}: contenido no canónico: {ex}")
            continue
        if cab["tipo"] == "apertura":
            if contenido.get("formato") != FORMATO_APERTURA or contenido.get("entidad") != entidad:
                errores.append("n=1: la apertura no describe esta entidad")
            continue
        errores += [f"n={n}: {m}" for m in comprueba_asiento(contenido)]
        asientos[n] = contenido
        for campo in ("corrige", "sustituye"):
            if campo in contenido:
                ref = contenido[campo]
                if not (isinstance(ref, int) and 2 <= ref < n and ref in asientos):
                    errores.append(f"n={n}: {campo} apunta a {ref!r}, que no es un asiento anterior")
        if "sustituye" in contenido:
            ref = contenido["sustituye"]
            if ref in sustituidos:
                errores.append(f"n={n}: el asiento {ref} ya lo sustituyó el {sustituidos[ref]}")
            sustituidos[ref] = n
    for n, c in asientos.items():
        if c is None and n not in sustituidos:
            avisos.append(f"n={n}: borrado sin sustitución; las sumas no lo incluyen")
    if errores:
        return errores, avisos

    errores += comprueba_lotes(registro, entidad, cabezas, firmantes)
    e2, a2 = comprueba_sellos(registro, cabezas)
    return errores + e2, avisos + a2


def comprueba_asiento(c):
    errores = []
    if c.get("formato") != FORMATO_ASIENTO:
        errores.append("el contenido no es un asiento")
    if not FECHA.fullmatch(str(c.get("fecha"))):
        errores.append("la fecha contable no es AAAA-MM-DD")
    lineas = c.get("lineas") or []
    if len(lineas) < 2:
        errores.append("un asiento tiene al menos dos líneas")
    debe = haber = 0
    for ln in lineas:
        d, hb = ln.get("debe"), ln.get("haber")
        if not (isinstance(d, int) and isinstance(hb, int) and d >= 0 and hb >= 0 and (d == 0) != (hb == 0)):
            errores.append(f"línea {ln.get('cuenta')}: debe o haber, en céntimos enteros, y solo uno de los dos")
            continue
        debe, haber = debe + d, haber + hb
    if debe != haber:
        errores.append(f"no cuadra: debe {debe} y haber {haber} céntimos")
    cp = c.get("contraparte")
    if cp and cp.get("tipo") == "persona_fisica" and "nombre" in cp and cp.get("consentimiento") is not True:
        errores.append("una persona física solo sale con nombre si consta su consentimiento")
    return errores


def comprueba_lotes(registro, entidad, cabezas, firmantes):
    errores, siguiente = [], 1
    for i, lote in enumerate(registro.get("lotes") or [], start=1):
        if lote.get("desde") != siguiente:
            errores.append(f"lote {i}: empieza en {lote.get('desde')} y tocaba {siguiente}")
        hasta = lote.get("hasta")
        if lote.get("entidad") != entidad or hasta not in cabezas or hasta < lote.get("desde", 0):
            errores.append(f"lote {i}: rango o entidad que no existen en el registro")
            return errores
        if lote.get("cabeza") != cabezas[hasta]:
            errores.append(f"lote {i}: la cabeza firmada no es la del registro en n={hasta}")
        if not FECHA.fullmatch(str(lote.get("corte"))):
            errores.append(f"lote {i}: la fecha de corte no es AAAA-MM-DD")
        elif not verifica_ssh(firmantes, str(lote.get("firmante")), jcs(objeto_lote(lote)), str(lote.get("firma"))):
            errores.append(f"lote {i}: la firma no es de un firmante autorizado o no es de este lote")
        siguiente = hasta + 1
    if siguiente != len(cabezas) + 1:
        errores.append(f"las entradas desde n={siguiente} no están en ningún lote firmado")
    return errores


def comprueba_sellos(registro, cabezas):
    errores, avisos = [], []
    for s in registro.get("sellos") or []:
        hasta = s.get("hasta")
        if s.get("cabeza") != cabezas.get(hasta):
            errores.append(f"sello hasta n={hasta}: la cabeza no es la del registro")
        elif not HEX64.fullmatch(str(s.get("nonce"))) or sello(s["nonce"], s["cabeza"]) != s.get("c"):
            errores.append(f"sello hasta n={hasta}: el compromiso sellado no cuadra")
        for p in s.get("pruebas") or []:
            if p.get("prueba") is None:
                avisos.append(f"sello hasta n={hasta}: sin prueba de {p.get('servicio')} ({p.get('nota', 'pendiente')})")
    lotes = {lote.get("hasta") for lote in registro.get("lotes") or []}
    if lotes - {s.get("hasta") for s in registro.get("sellos") or []}:
        avisos.append("hay lotes sin sello")
    return errores, avisos


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--generar", metavar="DIR")
    g.add_argument("--comprobar", metavar="FICHERO")
    p.add_argument("--firmantes", metavar="FIRMANTES", help="fichero de firmantes autorizados de ssh-keygen")
    a = p.parse_args(argv)
    if a.generar:
        genera(a.generar)
        print(f"ejemplo escrito en {a.generar}")
        return 0
    if not a.firmantes:
        p.error("--comprobar necesita --firmantes")
    registro = json.loads(Path(a.comprobar).read_text(encoding="utf-8"))
    errores, avisos = comprueba(registro, Path(a.firmantes))
    for m in avisos:
        print(f"aviso: {m}")
    for m in errores:
        print(f"error: {m}", file=sys.stderr)
    if errores:
        return 1
    print(f"OK: {len(registro['entradas'])} entradas en {len(registro.get('lotes') or [])} lotes firmados")
    return 0


if __name__ == "__main__":
    sys.exit(main())
