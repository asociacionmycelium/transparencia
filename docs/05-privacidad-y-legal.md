# 05 — Privacidad y marco legal

## RGPD frente al log inmutable (conflicto principal pendiente)
- El derecho de supresión (art. 17 RGPD) choca con un registro que no se puede borrar. No es absoluto (art. 17.3), pero se aplica, por ejemplo, si la persona retira su consentimiento (17.1.b) o se opone (17.1.c). Los seudónimos y los hashes que se pueden vincular a una persona siguen siendo datos personales (considerando 26).
- Solución de diseño, decidida el 10/12/2026 (D45) y descrita en [`08`](08-registro-de-cuentas.md#protección-de-datos):
  - En la cadena **nunca** entran datos personales: solo cabeceras con números, fechas y hashes. Cada contenido va aparte, comprometido con un nonce propio.
  - Para suprimir un dato publicado, un asiento nuevo sustituye al original sin el dato, y se destruyen el contenido y el nonce del original. La cadena sigue verificando y las sumas siguen cuadrando. Es la construcción de la plataforma `votaciones`. Lo que queda del original es una cabecera con un compromiso sin nonce: el análisis de las directrices del EDPB está en [`documentos/analisis/votacion-electronica-y-actas.md`](https://github.com/asociacionmycelium/documentos/blob/main/analisis/votacion-electronica-y-actas.md#6-sellos-de-tiempo-y-cadenas-de-bloques), §6.
  - La propuesta anterior era cifrar lo que haya que poder borrar con una clave por persona y destruir la clave (*crypto-shredding*). Se descarta, porque así el dato cifrado se queda. Que destruir la clave cuente como supresión: **NO VERIFICADO**.
- Pendiente: base jurídica de cada tratamiento, registro de actividades de tratamiento (art. 30 RGPD; la exención para menos de 250 personas no vale porque el tratamiento no es ocasional) y, casi con seguridad, **EIPD** (art. 35 RGPD). Reúne varios criterios de la lista de la AEPD: biometría si se compara la foto o se usa KYC, nuevas tecnologías y decisiones automáticas sobre quién puede votar.

## Niveles de visibilidad
Público / socios / Junta. Minimización por defecto. Anonimización automática de personas físicas en justificantes; protección reforzada de beneficiarios vulnerables. Donantes con nombre solo con consentimiento expreso y revocable.

## Retribuciones y reembolsos (D13, revalidar)
- **Reembolso**: devolución de un gasto adelantado por la asociación, con justificante. Publicable sin problema.
- **Retribución**: pago por un trabajo. En Mycelium el cargo es gratuito; solo cabe pagar servicios distintos del cargo (2/3 de la Asamblea; arts. 14.2 y 17 de los Estatutos).
- Propuesta acordada en principio: retribuciones de miembros de la Junta **con nombre** (consentimiento al aceptar cargo o contrato); empleados ajenos a la Junta, en agregado. Opción configurable por entidad.

## Menores (14–17)
- Si la base jurídica es el consentimiento, desde los 14 años pueden darlo ellos mismos (art. 7 LOPDGDD); por eso el mínimo de 14 evita gestionar el consentimiento parental. Un proyecto de ley que lo subía a 16 no llegó a aprobarse antes de la disolución de las Cortes de octubre de 2026: vigilarlo en la nueva legislatura.
- El criterio de menores de la lista de la AEPD habla de menores de 14 años, así que con este mínimo no encaja por su letra. Aun así, la LOPDGDD pide tener en cuenta el mayor riesgo con cualquier menor de edad (art. 28.2.e).
- Atención especial en moderación y en lo que se publica de ellos.

## Responsabilidad como plataforma
- Si alojamos propuestas y comentarios de terceros, podemos quedar dentro de la LSSI y del Reglamento de Servicios Digitales (DSA) como servicio de alojamiento. Que se apliquen a un servicio gratuito, sin actividad económica: **NO VERIFICADO** (las dos piden un servicio «normalmente» remunerado o que sea actividad económica). Si se aplican, la LSSI solo regula cuándo respondemos (art. 16: retirar con diligencia lo que sepamos ilícito); las obligaciones vienen de la DSA: condiciones de uso con las normas de moderación (art. 14), un canal para avisar de contenidos ilícitos (art. 16) y explicar el motivo de cada retirada (art. 17). El tamaño no exime de esas tres (art. 19). Se preparan igualmente.

## Servicio gestionado (futuro)
- Gestionar instancias de otras entidades convierte a Mycelium en encargado del tratamiento (art. 4.8 RGPD): con cada una, contrato u otro acto jurídico por escrito (art. 28.3 y 28.9), autorización para los subencargados, como el hosting (art. 28.2), y registro propio como encargado (art. 30.2). Si Mycelium decide fines o medios, pasa a ser responsable (art. 28.10).

## Fuentes
Cotejadas el 04/12/2026 en el texto vigente.
- [RGPD](https://eur-lex.europa.eu/legal-content/ES/TXT/?uri=CELEX:32016R0679) (Reglamento (UE) 2016/679): arts. 4.8, 17, 28, 30 y 35 y considerando 26. Sin actos modificativos; la consolidada solo recoge las rectificaciones de 2018 y 2021.
- [LOPDGDD](https://www.boe.es/buscar/act.php?id=BOE-A-2018-16673#a7) (LO 3/2018): arts. 7, 28 y 31. Versión consolidada del 08/10/2026; el art. 7 no ha cambiado desde el 07/12/2018. Disolución de las Cortes: [Real Decreto 806/2026](https://www.boe.es/eli/es/rd/2026/10/05/806).
- AEPD, [lista de tratamientos que requieren EIPD](https://www.aepd.es/documento/listas-dpia-es-35-4.pdf) (art. 35.4 RGPD): criterios 2, 4, 5 y 10. Sin fecha en el documento.
- [LSSI](https://www.boe.es/buscar/act.php?id=BOE-A-2002-13758) (Ley 34/2002): anexo, letras a) a c), y art. 16. Versión consolidada del 18/12/2025.
- [DSA](https://eur-lex.europa.eu/legal-content/ES/TXT/?uri=CELEX:32022R2065) (Reglamento (UE) 2022/2065): arts. 3, 14, 16, 17 y 19 y considerando 13. Texto original; sus correcciones no afectan a la versión española.
- Estatutos (repositorio [`documentos`](https://github.com/asociacionmycelium/documentos/blob/main/estatutos.md)): arts. 14.2 y 17.
