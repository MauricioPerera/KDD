# Qué aprendimos de KDD con el banco de regresiones web

28 de noviembre de 2026

En el banco, la entrega quedó comprobada cuando el ZIP instalado reprodujo el comportamiento acordado y su marcador pudo rastrearse hasta el recibo de aceptación en Git. El proyecto combina Python, SQLite, TypeScript y Chromium. Sus seis tareas permitieron verificar cómo los contratos, las pruebas aprobadas, el cierre y la activación se conectan en un producto local.

## Del comportamiento esperado al paquete instalado

| Tarea | Qué se observó |
| --- | --- |
| TASK-001 · Persistencia | Dos procesos pudieron leer los resultados de SQLite. Los reintentos conservaron una sola reserva y una copia de la base permitió recuperar corridas terminadas. |
| TASK-002 · Chromium | El mismo clic produjo «Guardado» en la versión base y «Pendiente» en la candidata. Al restaurar el comportamiento se observó la recuperación. Cada lado conservó su resultado y su captura. |
| TASK-003 · API e interfaz | Desde la interfaz se guardó y consultó una corrida por ID después de reiniciar el servicio Python. Las capturas recuperadas conservaron sus bytes. |
| TASK-004 · Demo | Un clon independiente reabrió las corridas de regresión y recuperación. Los cuatro PNG exportados coincidieron con los guardados en SQLite. |
| TASK-005 · Consulta histórica | Chromium reprodujo que faltaba el texto esperado en una corrida guardada. Tras la corrección, la vista mostró la expectativa original después de reiniciar el servicio. |
| TASK-006 · Entrega | Board cerró el candidato con aceptación en ambos sistemas. El publicador instaló y probó dos veces el ZIP exacto antes de actualizar su marcador activo. |

El informe de las primeras cinco tareas se conserva en el banco, en `docs/reports/PILOTO-LOCAL-BANCO-REGRESIONES.md`. Incluye los SHA probados, las dos pasadas locales de Windows y los recibos por tarea.

## Decisiones que quedaron respaldadas por el piloto

### Fijar primero el comportamiento y cómo comprobarlo

La consulta histórica convirtió una omisión visible en un criterio ejecutable. El oráculo de TASK-005 exigió recuperar el texto de la expectativa guardada y comprobarlo desde Chromium tras reiniciar el servicio. Esa prueba reunió la interfaz TypeScript, la API Python y el dato persistido. La referencia aprobada fija los contratos, la política y los oráculos que delimitan la implementación. [Aprobación de calidad](../../knowledge/quality-approval.md)

### Hacer que la aceptación gobierne el cierre

En una copia del banco, el oráculo de TASK-005 cerró la tarea con cinco casos. La matriz completa se había comprobado por separado sobre `743d2e9` con 48 obligaciones y 58 IDs únicos por pasada. Al intentar verificarla después del cierre, el recibo recién creado quedó fuera del perímetro aprobado y el verificador se detuvo antes de ejecutar pruebas.

El cambio de KDD permitió que una tarea declare su política de aceptación en el contrato aprobado. En TASK-006, Board ejecutó ambas pasadas de cada obligación sobre el SHA candidato y registró el recibo al cerrar. El nodo y su recibo quedan en un commit hijo directo del código probado. Así se puede auditar la entrega desde Git al consultar su resultado. [Aceptación por obligación](../../knowledge/acceptance.md) · [Contrato de cierre con aceptación](../../knowledge/contracts/task-finish-acceptance.md)

### Dar a la verificación larga un estado consultable

La transición ordinaria de Board devolvió HTTP 503 para la tarea que exigía aceptación. La aceptación por CLI había tardado 1.460,45 s y la transición ordinaria tenía un límite de 180 s. El flujo incorporado inicia el trabajo con HTTP 202 y devuelve un identificador. Repetir el inicio y reabrir la vista devolvieron el mismo identificador mientras Board seguía activo. En ambas plataformas, la tarea continuó en curso después de 180 s y se registró un único cierre. [Contrato de Board](../../knowledge/contracts/board-finish-acceptance.md)

### Reducir la preparación repetida y conservar las comprobaciones

La matriz anterior reprodujo un timeout de 240 s en Windows. Tres escenarios preparaban la misma publicación de referencia, cada vez con dos instalaciones de Chromium. El ajuste preparó una referencia real por proceso y entregó copias físicas a los almacenes de cada escenario. Se conservaron los siete casos originales, el publicador real para los candidatos y el límite de 240 s por ejecución. Los revisores Goldfish revisaron el SHA exacto del nuevo oráculo antes de que la persona responsable aprobara `ef416b5`. La reducción comprobada fue de tres preparaciones a una. Las duraciones de cierre son observaciones de cada corrida. [Revisión previa al baseline](../../knowledge/baseline-risk-review.md)

### Validar lo que se va a instalar

El publicador leyó los archivos desde el árbol Git aceptado, compiló la interfaz y abrió dos instalaciones limpias del ZIP con bases SQLite independientes. Ambas comprobaron regresión, recuperación, expectativa guardada y capturas. En almacenes de ensayo, vaciar la caché aislada de Chromium provocó el rechazo previo a la activación y conservó el marcador y el ZIP que ya estaban activos. El control está registrado en `board-to-installation/BOARD-TO-INSTALLATION.json`.

En el almacén de uso habitual, el ZIP activado conservó el mismo SHA-256 que el anterior. El marcador pasó a identificar el nuevo candidato aceptado y su recibo. La huella del ZIP identifica sus bytes y el marcador acredita qué entrega los habilitó.

## Evidencia del cierre y de la activación

| Identidad | Valor verificado |
| --- | --- |
| Baseline aprobado | `ef416b5d264d6ad480df55fa6b5f9c56611a3516` |
| Commit probado en ambos sistemas | `4d9e582711556bd2d4f493412c8bcbddd79c98e1` |
| Cierre de Windows adoptado por `main` | `3607cad43bc9c8a479e2b9e295295f2e66511d41` |
| Cierre de Ubuntu en su copia | `1a5f05112cd98f1411e089e914f6ad4309c46aaf` |
| Código de Board usado para cerrar | `e661cb0b6d728155fbc6171f571149f6326daaa2` |
| Runtime de KDD fijado por el publicador | `58d057c61f56ff46c26c0f99629fdfba44462fd4` |
| SHA-256 del recibo incorporado a `main` | `6302f760ee6c68e79a1d27371dd0755c8ab54dda5847181f210a063fbb907e08` |
| SHA-256 del ZIP activo | `7581affef9ec97d7dff09d7d66994c24fc5344df817406d9bd9c60c3ed69a844` |

Windows nativo y Ubuntu en WSL ejecutaron dos pasadas en el mismo equipo. En ambos sistemas se comprobaron 42 obligaciones de siete contratos con los mismos IDs por obligación. Cada pasada acreditó 245 resultados de caso al sumar los de cada obligación, incluidos los casos compartidos. Los cierres tardaron 1.254,62 s en Windows y 631,08 s en Ubuntu. El `main` del banco avanzó al cierre de Windows y Board volvió a mostrar su recibo.

El recibo versionado del cierre está en el banco en `docs/task-evidence/TASK-006-4d9e582711556bd2d4f493412c8bcbddd79c98e1.json`. El registro local de la adopción conserva `MAIN-ADOPTED.json` con las huellas por obligación, `BOARD-ON-MAIN.json` con la lectura del recibo y `ACTIVATED.json` con el marcador y las dos instalaciones. Los recibos de cada sistema están en `windows/PILOT-TASK-006-RECEIPT.json` y `ubuntu/PILOT-TASK-006-RECEIPT.json` del mismo registro.

## Cómo aplicar el aprendizaje a otra entrega

1. Escribir un contrato sobre algo que una persona pueda observar en el producto y aprobar el SHA de los oráculos y la política.
2. Integrar el candidato y pedir el cierre con aceptación sobre el SHA exacto. Comprobar los IDs de cada obligación en ambas pasadas.
3. Cotejar el recibo de Board con el commit que probó el código. Construir el paquete con ese árbol y ejecutar el observador aprobado sobre instalaciones limpias.
4. Activar el paquete al cumplir las comprobaciones y guardar en el marcador las huellas del ZIP y del recibo. Ejercitar también el rechazo previo a activar con un almacén de ensayo.

## Qué ocurrió al reiniciar Board

Se repitió la aceptación de TASK-006 sobre `4d9e582` en una copia aislada por sistema, con Board `e661cb0`. Cuando el trabajador ya tenía el bloqueo de Git y Board reportaba `running`, se detuvo el proceso de Board y se inició otro sobre la misma copia.

En ambos sistemas, la nueva instancia devolvió `idle` para el SHA en curso y perdió el `run_id` original. Repetir la solicitud devolvió HTTP 202 con otro identificador. El nuevo coordinador terminó con `TASK_LOCK` en ambos ensayos.

| Sistema | Trabajador y bloqueo tras el reinicio | Cierre observado |
| --- | --- | --- |
| Ubuntu en WSL | El trabajador original seguía activo y conservaba su bloqueo. | Publicó un único cierre, `e6fc606`. Board recuperó el recibo y usó el SHA del cierre como `run_id`. |
| Windows nativo | El trabajador original había terminado. `.git/kdd-tasks.lock` conservaba el PID de un proceso que ya no existía. | La tarea quedó en curso sobre `4d9e582`, con cero cierres. |

El recibo del ensayo Ubuntu volvió a acreditar las 42 obligaciones en dos pasadas y coincidió con el inventario de la entrega. La prueba muestra que conservar un cierre en Git y mantener el expediente de un trabajo en curso son garantías distintas. La evidencia está en `board-restart/BOARD-RESTART-RESULT.json` y la comprobación del bloqueo de Windows en `board-restart/windows/STALE-LOCK-VERIFIED.json`.

## Recuperación verificada con Board de `main`

El 29 de noviembre de 2026 se repitió el cierre real de TASK-006 en clones independientes de Windows nativo y Ubuntu en WSL. Ambos usaron Board de `fc6ec593bbafec9fdcb86ac878d661ebf70cf6c8`, el candidato del banco `4d9e582711556bd2d4f493412c8bcbddd79c98e1` y el baseline aprobado `ef416b5d264d6ad480df55fa6b5f9c56611a3516`. [PR #232](https://github.com/MauricioPerera/KDD/pull/232) · [Contrato de recuperación](../../knowledge/contracts/board-acceptance-recovery.md)

1. Board recibió la solicitud de cierre, guardó el intento en SQLite y devolvió HTTP 202 con su `run_id`. El observador confirmó que el coordinador tenía el bloqueo Git y que ya ejecutaba un oráculo real.
2. Se terminó el proceso de Board. En Windows terminó también el coordinador. En Ubuntu el coordinador seguía activo y se detuvo tras cotejar su PID y su marca de inicio. En ambos clones se confirmó que el coordinador original había terminado y que `main` seguía en el candidato.
3. Al arrancar de nuevo, Board lanzó un coordinador de reemplazo antes de recibir la primera petición HTTP. La consulta, la solicitud repetida y la consulta tras otro reinicio después del cierre devolvieron el `run_id` del intento inicial.

| Sistema | `run_id` conservado | Único cierre Git | Recibo de las dos pasadas |
| --- | --- | --- | --- |
| Windows | `f3bd8c47-29a4-4d94-afb0-672b4c01721a` | `e84bee5e3688dbfc481fd5c7282accbea930606b` | [JSON de Windows](task-006-board-recovery/windows-receipt.json) |
| Ubuntu | `3694c94b-102a-4241-800c-9af8e30ccfd0` | `82f2400a8ee147101c0409f2edccd85d9399c40a` | [JSON de Ubuntu](task-006-board-recovery/ubuntu-receipt.json) |

Cada cierre es hijo directo de `4d9e582` y reúne el nodo de TASK-006 y el recibo. El validador del diario registró cero errores en ambos clones. Cada recibo acredita **42 obligaciones de siete contratos en dos pasadas**, con 245 ejecuciones de caso por pasada contadas por obligación. Los conteos y las huellas de los IDs de cada obligación coincidieron en las cuatro pasadas y con el inventario de la entrega original. Se usó la misma política `release-acceptance.json`.

Los adjuntos reproducen los bytes de `docs/task-evidence/TASK-006-4d9e582711556bd2d4f493412c8bcbddd79c98e1.json` en los respectivos commits de cierre. Estas son las huellas SHA-256 de los blobs originales.

- Windows `9049a074d33ec0fcf8e60c0c82de736e58fb260b61f0ee9efaec9852b4c805f8`
- Ubuntu `806b37f5e46dbc10914a13b8ef8109f6cf8b935c9655ec2513224e600acf6092`

Los ensayos válidos se repitieron tras ajustar el observador para cotejar las marcas de inicio de proceso de cada sistema. Los cierres de la prueba quedaron en sus clones. Se cotejó el `main` habitual del banco en `3607cad` y las huellas originales del marcador y del ZIP activo.

La reentrega de eventos del piloto de coordinación ofrece evidencia de recuperación para su propio flujo. [Piloto de MCP Events](KDD-MCP-EVENTS-IMPACTO.md)

## Encargo efímero y cierre de TASK-007 desde Board

El piloto del 29 de noviembre de 2026 encargó a Codex la lectura de un resumen de corridas guardadas. Board inició el agente en una copia aislada, con el contrato y las pruebas aprobados. El agente entregó un cambio en `scripts/regbank_run_summary.py`. El primer candidato falló en Windows al emitir Unicode con CP1252. Una sesión nueva entregó la propuesta que pasó los mismos 11 casos en Windows con CP1252 y en Ubuntu. La integración se solicitó tras confirmar explícitamente ese SHA. [Contrato del encargo](../../knowledge/contracts/board-ephemeral-assignment.md)

| Referencia | Valor |
| --- | --- |
| Board del piloto | `0dd3a767454be732eaea647f8b10713549bf67c1` |
| Baseline aprobado del banco | `5d11fd1fee38a58290c43f4a472c51a755440829` |
| Propuesta confirmada | `70a722db69dce2e0d7d04109fbf07a9cbf14f420` |
| Commit integrado y probado | `caf64167c17c1033477cd65b4e509877b4b22065` |
| Único cierre Git | `58535ddd16d3711be678e4de6d1a506521b48ddf` |
| Encargo | `8996b6ba-a415-4fa9-bfb8-43055c057810` |
| Intento de aceptación | `28270421-8f62-4487-a5a6-f159666447d6` |

En el clon Windows del banco se detuvo Board después de publicar el merge y antes de despachar la aceptación. Al arrancar, Board recuperó `caf6416`. Dos solicitudes idénticas devolvieron HTTP 202 con el mismo `run_id`. Tras terminar las pruebas y reiniciar otra vez, la misma solicitud devolvió HTTP 200 con ese intento y el cierre ya registrado. Git muestra un único merge y un único cierre, hijo directo del commit probado.

El recibo acredita **dos pasadas de seis obligaciones** del contrato, con los mismos 11 IDs por obligación. El adjunto coincide byte a byte con el recibo del commit de cierre. Su SHA-256 es `6175115f92d91e263ac20a68ae3d19fe031ad9f23e5aaf7a0e5a4435a2275070`. Las 11 integraciones de Board pasaron también en Windows y Ubuntu sobre `0dd3a76`. El recorrido con Codex real y reinicio se comprobó en el clon Windows. [Recibo de TASK-007](task-007-board-assignment/receipt.json) · [Pruebas de Board](../../tools/kdd-board/tests/board-ephemeral-assignment.test.ts)

### Coordinación pendiente

1. La herramienta WebMCP `update_task_status` anuncia que cerrar verifica las pruebas. Se ejecutó su cliente real contra Board HTTP con `TASK-007` en `caf6416` y devolvió `503 TASK_UNAVAILABLE`. La aceptación quedó en `idle` y Git conservó el mismo SHA. El encargo y la confirmación están disponibles en la vista de Board. [Reproducción](task-007-board-assignment/coordination-check.json) · [Catálogo WebMCP](../../tools/kdd-board/src/git-bridge.ts)
2. En un clon que recibió solo el historial Git, Board volvió a mostrar el mismo cierre y la huella del recibo. El encargo quedó ausente y el campo `run_id` mostró el SHA del cierre. La continuidad del encargo y del intento depende del directorio Git del repositorio original. [Lectura desde el clon](task-007-board-assignment/coordination-check.json)
3. El relevo de revisión lee un v1 ya preparado para el SHA seleccionado. Incorporar esa revisión al encargo de Board sigue pendiente. La confirmación humana de la propuesta ya forma parte del flujo probado. [Relevo de revisión](../../knowledge/contracts/board-review-handoff.md)

### Build de Pages del candidato

En un clon limpio, el generador de Pages calculó 4.229.138 bytes en `0dd3a76` y 4.230.777 con la guía nueva. Ambos superan el límite de 4.194.304 bytes. El mismo generador produjo un snapshot de 4.185.034 bytes a partir de `main` en `eeb9ed5`.

Las fichas de cuatro auditorías conservan sus encabezados y enlazan el contenido completo en el archivo. Con ese ajuste, el snapshot queda en 4.187.348 bytes y deja 6.956 bytes de margen. [Expedientes de auditoría](ARCHIVO-AUDITORIAS-TAREAS-Y-BOARD.md)

## Repetir el encargo en Windows

Para usar Board con otro proyecto Git de KDD, instala sus dependencias con
`npm ci --ignore-scripts --prefix tools/kdd-board`. Desde la raíz de KDD,
indica el proyecto y el ejecutable local de Codex. Ejemplo en PowerShell.

```powershell
$env:KDD_PROJECT_DIR = 'C:\proyectos\mi-proyecto'
$env:KDD_BOARD_AGENT_ARGV = ConvertTo-Json -Compress -InputObject @(
  'C:\ruta\a\codex.exe', '-c', 'windows.sandbox="unelevated"'
)
npm --prefix tools/kdd-board start
```

Usa una sesión de Codex autenticada y una tarea `ready` con baseline
aprobado y política de aceptación. Abre la tarea y pulsa **Encargar a Codex**.
Board prepara una copia aislada. Pulsa **Consultar encargo** para ver el SHA
de la propuesta y revisa el cambio con `git show` en el proyecto. Pulsa
**Confirmar SHA e integrar** cuando apruebes ese SHA. Si Board se reinicia
después de integrar, vuelve a la tarea en el mismo repositorio y pulsa
**Retomar aceptación del SHA**.
El cierre registra las dos pasadas sobre el commit integrado.
