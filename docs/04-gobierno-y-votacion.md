# 04 — Gobierno, propuestas y votación

En esta plataforma no se vota ni se acuerda: solo se publica (D37, que sustituye a D2). Las votaciones y los acuerdos de los órganos se hacen en la plataforma [`votaciones`](https://github.com/asociacionmycelium/votaciones), con sus requisitos en [`docs/requisitos.md`](https://github.com/asociacionmycelium/votaciones/blob/main/docs/requisitos.md). Lo que transparencia recibe de ella, en qué formato y cómo se comprueba es un contrato de datos que se decide con el primer acuerdo real ([votaciones#7](https://github.com/asociacionmycelium/votaciones/issues/7)).

## Dos tipos de decisión, tratamiento distinto
### Votación ciudadana de propuestas
- **Dónde se vota está por decidir:** no aquí, que no identifica a nadie (D37), y `votaciones` la deja fuera de su alcance inicial. Aquí se publican las propuestas, su recuento y la respuesta razonada.
- Abierta a cualquiera verificado desde los 14 años; **voto igual para todos** (decisión previa de la asociación por legitimidad).
- Jurídicamente **consultiva**: según los estatutos, deciden la Junta y la Asamblea. Compromiso político posible: la propuesta más votada se ejecuta o la Junta justifica públicamente por qué no.
- Donantes: respuesta razonada garantizada; **sin** prioridad, destacado ni peso extra.

### Decisiones de los órganos (Junta y Asamblea)
- Se votan y se acuerdan en `votaciones`, que lleva el procedimiento (sus R1–R9), el registro y el sellado (R11–R14). Transparencia publica el acuerdo y lo que se pueda comprobar contra lo sellado (R14). Qué se publica de cada reunión y en qué plazo lo decide la Junta (P-006).
- El **acta firmada** es la fuente de verdad legal.
- **El voto de cada cargo no se publica** hasta que haya un análisis propio de su base jurídica. El análisis de la votación electrónica dice que esa base está por analizar ([apartado 7](https://github.com/asociacionmycelium/documentos/blob/main/analisis/votacion-electronica-y-actas.md#7-el-voto-nominal-y-la-protección-de-datos); P-006 y P-014). Por lo mismo, tampoco se publica quién se apartó por conflicto de interés ni un recuento que deje deducir el voto de cada uno, como una unanimidad en un órgano de tres. El voto nominal queda en el acta, dentro de la asociación.

## Configurabilidad por entidad
Cada asociación tiene sus estatutos. Quórum, mayorías y quién vota son configuración de la plataforma de votaciones (sus R1–R9). En transparencia se configura qué se publica y con qué desfase, no en código fijo. Mycelium es solo la primera configuración.

## Propuesta de privacidad del voto ciudadano (pendiente de confirmar)
Para la votación ciudadana, donde se haga (D37).
- **Seudónimo estable** para proponer, comentar y recibir respuestas.
- **Voto no vinculable** incluso para la entidad: credenciales anónimas (patrón Semaphore: prueba ZK de pertenencia al grupo de verificados + *nullifier* por votación que impide votar dos veces). La entidad sabe quién está inscrito, no qué votó. Protege al votante y a la Junta frente a sospechas de manipulación.
- Resultados desglosados por nivel de verificación (chip/certificado > KYC foto > solo email).

## Pendiente de decidir
- Quién puede proponer y filtro de viabilidad (criterios objetivos en reglamento interno).
- Plazos de cada votación.
- Tipo de voto: sí/no, aprobación o priorización.
- Cómo pasa una propuesta ganadora a proyecto.
- ~~Si las votaciones de Junta y Asamblea se hacen dentro de la plataforma o solo se publican desde el acta.~~ Decidido el 02/12/2026 (D37): se hacen en `votaciones` y transparencia publica lo que le entregue.
- Dónde se hace la votación ciudadana (D37).
- Si se publica el voto de cada cargo y quién se apartó por conflicto de interés: necesita su propio análisis (D37, P-006, P-014).
- Votaciones de socios en Asamblea: pueden requerir voto nominal según estatutos. Es configuración de `votaciones` (su R7).
