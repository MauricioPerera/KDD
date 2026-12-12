# Piloto de encargos atómicos con Inkling

El 12 de diciembre de 2026, KDD probó dos formas de delegar TASK-008 en el
banco de regresiones web. Los encargos atómicos entregaron una propuesta
válida en las dos corridas. El encargo único agotó sus dos intentos en
cada corrida. Board cerró la segunda propuesta atómica tras la confirmación
humana de su SHA y dos pasadas de aceptación en Windows.

## Qué se comparó

TASK-008 añade un comando para listar corridas guardadas de un caso. El
contrato exige consultar SQLite en modo de solo lectura, filtrar por el caso
exacto, ordenar antes de aplicar el límite y emitir JSON en UTF-8. El
baseline `60e90662ea3994f0067b3a69fa851eea88920782` fijó la política, el
contrato y los oráculos. Antes de implementar, las 12 pruebas nuevas
reprodujeron los mismos 20 fallos de aserción previstos, contando subcasos,
en Windows y Ubuntu. Pasaron 27 controles vecinos en cada sistema.

En cada corrida se usaron dos copias aisladas del commit de tarea lista
`17efc39ed893ec66d5fddfe0235bb7869a009635`. Ambos brazos usaron Inkling 2
Mini en LM Studio local, el mismo runtime de Board `f5c3a1e` y el
mismo contexto compartido de 4.771 bytes. Ese paquete incluye el contrato,
el punto de partida del archivo objetivo y el esquema SQLite extraído de
la fuente fijada. Su SHA-256 es
`5cafc75444790ddc0174a5bb15c0c52c1f5bc50c07e2bb9715e4e9bddbdd7fad`.

- **A, encargo único.** Una respuesta propone el archivo completo. El
  ejecutor devuelve el diagnóstico del rechazo para un segundo intento.
- **B, encargos atómicos.** Tres respuestas con interfaces fijas entregan
  lectura SQLite, serialización y CLI. Los controles de cada tramo orientan
  el reintento. El ensamblador combina el código y el oráculo completo decide
  si la propuesta puede pasar a confirmación.

El techo agregado de la primera ronda fue de 3.600 tokens de salida por brazo.
Se permitieron hasta dos intentos por unidad. Las dos corridas ejecutaron A
seguido de B en la misma máquina. Board comunicó el resultado por evento
local. El ejecutor leyó el estado terminal después del evento.
[Adaptador local](../../knowledge/contracts/board-lmstudio-agent.md) ·
[Encargo efímero e integración](../../knowledge/contracts/board-ephemeral-assignment.md)

## Resultado de TASK-008

Los tiempos se miden desde el envío a Board hasta su resultado terminal. Los
tokens de esta tabla corresponden a Inkling, entrada y salida.

| Corrida | Brazo | Resultado | Tiempo | Llamadas | Tokens |
|---|---|---|---:|---:|---:|
| Inicial | A, único | Agotó los intentos | 460,49 s | 2 | 7.915 |
| Inicial | B, atómico | Propuesta con 12 pruebas verdes | 241,63 s | 3 | 7.283 |
| Con el guard corregido | A, único | Agotó los intentos | 472,26 s | 2 | 7.895 |
| Con el guard corregido | B, atómico | Propuesta con 12 pruebas verdes | 329,52 s | 3 | 8.011 |

El primer ejecutor rechazó `str.format` antes de ejecutar el oráculo. Se
corrigió el guard para admitir formatos literales simples y se repitieron
los dos brazos desde la misma base. En la repetición se ejecutaron
aparte las dos respuestas intactas de A. Ambas fallaron el presupuesto
de complejidad y la comprobación de la URI de SQLite. La segunda acumuló
11 fallos de aserción, contando subcasos. La clasificación del guard y el
resultado del oráculo son evidencia distinta.
[Medición por brazo](inkling-task-008/PAIR-PROPOSAL-METRICS.json) ·
[Diagnóstico de las respuestas intactas](inkling-task-008/DIAGNOSTIC-UNCHANGED-A.json)

El brazo atómico produjo un archivo verificable las dos veces. En la
repetición usó 116 tokens locales más que A, que quedó fallido. El ensayo
mide los flujos completos, incluidos los controles internos de B, en una
sola tarea. Ambos pares mantuvieron el orden A → B. La comparación de
costo o tiempo entre dos entregas aceptadas quedó abierta.

## Confirmación humana y recibo

La propuesta `d0a029e4123271cce6309f9e5ebb0c937a53bab8` pasó 12 pruebas
preliminares con los mismos bytes en Windows nativo y Ubuntu en WSL. Tras la
confirmación humana, Board integró el SHA en la copia aislada y ejecutó la
aceptación en Windows sobre `925db686b8764ed6e1eeece6388aedd85a4f801e`.

| Identidad o resultado | Evidencia |
|---|---|
| Ejecución de Board | `0d8f0ec2-c276-4e06-a76b-8dff2c3eec95` |
| Inventario por pasada | 12 casos únicos, seis obligaciones y 72 ejecuciones de casos al contar cada obligación |
| SHA-256 de los IDs, igual en ambas pasadas y las seis obligaciones | `952cf4482edd28bec5895599ba644e0b1ea7d99207c91c693371128a7845736f` |
| Único cierre Git de la copia | `518db23309a1c2a446f2fc1dbe4606efdf0aeb2a` |
| SHA-256 del recibo versionado | `a89ee278dc67e746a4cf5840ca04a1527f75bd72be20877cb1d64aae11801d15` |

Board emitió el evento terminal `done` y devolvió el recibo como disponible.
Reenviar la confirmación devolvió la misma ejecución y el mismo cierre.
El historial de primer padre después del inicio contiene una integración
y un cierre. El banco original seguía limpio en `58535dd`.
[Recibo exacto](inkling-task-008/TASK-008-RECEIPT.json) ·
[Proyección de Board](inkling-task-008/BOARD-EVIDENCE.json) ·
[Evento terminal](inkling-task-008/BOARD-TERMINAL-EVENT.json) ·
[Reenvío](inkling-task-008/BOARD-REPLAY.json) ·
[Cotejo de Git](inkling-task-008/TASK-008-VERIFIED.json)

## Costo hasta la aceptación

**US$2,54 estimados** en tokens de Codex hasta cotejar el cierre. La cifra
incluye la preparación compartida, los dos pares, la recuperación del
ejecutor y el cierre de la entrega aceptada.

| Tramo medido | Equivalente API Standard de GPT-6.2 Sol |
|---|---:|
| Hasta el corte de las propuestas | US$2,2213 |
| Resto de la presentación y verificación de cierre | US$0,3178 |
| Total al corte de medición | US$2,5391 |

El total corresponde a 42.954 tokens de entrada sin caché, 21.250.176 de
entrada en caché y 32.816 de salida. La estimación usa US$2, US$0,10 y
US$10 por millón, respectivamente, y el registro separa la fase compartida.
Los US$2,54 son el costo del ensayo que produjo una entrega aceptada. El
precio habitual por tarea requiere más muestras con el ejecutor reutilizado.
Inkling se ejecutó localmente con un cargo de US$0 por token.

La propuesta atómica elegida tardó 329,52 s. Desde la integración hasta
verificar su cierre pasaron 47,63 s. Esos dos tramos suman 377,15 s y excluyen
el intervalo previo a la confirmación humana y la preparación compartida.
[Métricas finales](inkling-task-008/FINAL-METRICS.json) ·
[Tarifas de GPT-6.2 Sol](https://developers.openai.com/api/docs/models/gpt-6.2-sol)

## Qué aplicar a la delegación

1. **Enviar contexto compacto y comprobable.** Entregar las interfaces,
   restricciones y fuentes relevantes con sus huellas. Conservar separado
   el oráculo completo y ejecutar sus bytes sellados. Registrar el tamaño
   estimado y los tokens reales de cada llamada. Repetir el paquete en cada
   tramo también consume entrada.
2. **Dividir por interfaces que admitan un control propio.** Lectura,
   serialización y CLI permitieron comprobar un tramo sin depender de
   los demás. Conservar las validaciones intermedias por baseline y hash
   de salida permitiría reintentar el tramo afectado. La entrega compuesta
   conserva una confirmación humana y dos pasadas sobre el mismo commit.
3. **Separar el diagnóstico del guard del resultado del oráculo.** Calibrar
   las restricciones del ejecutor con ejemplos válidos y registrar el
   motivo exacto del rechazo. Medir las intervenciones de preparación o
   recuperación y el tiempo de cierre en el mismo expediente.
4. **Medir por entrega aceptada.** Registrar los desenlaces fallidos y sus
   costos. Repetir con tareas comparables, invertir el orden de los brazos
   y reutilizar el ejecutor antes de decidir en qué casos dividir reduce
   el costo total.

Los controles por tramo y la espera por evento de este ensayo pertenecen al
ejecutor local del piloto. La reanudación automática de encargos parciales en
Board queda como hipótesis para otro ensayo. Se conserva la
[aprobación humana del baseline](../../knowledge/quality-approval.md) y la
[aceptación por obligación](../../knowledge/acceptance.md).
