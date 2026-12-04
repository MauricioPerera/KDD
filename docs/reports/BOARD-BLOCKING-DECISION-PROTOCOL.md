# Aclarar una duda desde Board

El [contrato](../../knowledge/contracts/board-blocking-decision.md) amplía el
[encargo efímero](../../knowledge/contracts/board-ephemeral-assignment.md).
El piloto admite una pregunta por encargo local. El expediente existente,
bajo el directorio Git común, conserva la pregunta y la respuesta.
La tarea Git permanece en curso durante la pausa.

## Pregunta del agente

El paquete del primer trabajador describe el canal en su instrucción y en
`question_output`. Ese objeto declara `path: ".kdd-board-question.json"`,
`schema_version: 1`, `max_bytes: 4096` y `max_question_bytes: 1024`. El
agente puede terminar depositando solo ese archivo nuevo en la raíz de su
copia. El archivo contiene exactamente `schema_version: 1` y `question`.
Se requiere JSON UTF-8 válido, claves únicas, texto con contenido visible
y hasta 1.024 bytes de pregunta. El archivo tiene hasta 4.096 bytes.
La combinación de pregunta y cambio de producto, modos no regulares, enlaces,
una segunda pregunta o un esquema inválido produce `TASK_DECISION`
o `TASK_PERIMETER` y deja el encargo en `failed`.

Una pregunta válida lleva el encargo a `waiting_for_answer` con
`pending_decision: {decision_id, question}` y `proposed_commit: null`.
El inicio canónico ya creó el encargo y fijó su rama. Desde ese punto,
preguntar o consultar conserva ambas refs, el índice y el producto.
El archivo de pregunta permanece en la copia aislada hasta su limpieza.

## Consulta y respuesta

GET autenticado `/api/board/pending-decisions` muestra las preguntas abiertas.
Cada fila contiene `task_id`, `assignment_id`, `approved_ref`, `branch_base`,
`decision_id` y `question`. GET `/api/tasks/ID/assignment` devuelve el mismo
encargo al reabrir Board. Repetir su solicitud inicial consulta el expediente.

POST autenticado `/api/tasks/ID/assignment/answer` recibe únicamente
`{assignment_id, decision_id, branch_base, answer}`. La respuesta es texto
UTF-8 válido de 1 a 2.048 bytes con contenido visible. Las solicitudes HTTP
fragmentadas conservan los caracteres. Formato inválido devuelve 400.
Identidad distinta o respuesta competidora devuelve 409 con `TASK_DECISION`.
Una respuesta nueva también exige la aprobación y refs originales de la tarea.
Su deriva devuelve 409 con `TASK_RACE` antes de guardar o lanzar el agente.

El bloqueo canónico serializa las respuestas. La primera válida se guarda
antes de entregar el encargo a la continuación. La vista devuelve 202
mientras trabaja y 200 cuando existe un resultado. El reintento exacto
consulta el resultado con la misma identidad, incluida la respuesta
persistida tras una pérdida de la conexión. Si se pierde el propietario
después de guardar la respuesta y su ejecución es incierta, el reintento
devuelve 200 con `failed` y `TASK_AGENT_INTERRUPTED`. Esta lectura conserva
los bytes del expediente y de cualquier bloqueo presente. Mantiene un único
despacho de continuación por respuesta, incluso al competir dos instancias.

La continuación abre una copia del `branch_base` original y recibe
`decision: {decision_id, question, answer}`. La respuesta viaja como dato,
con la misma aprobación, contrato y perímetro. La continuación entrega
solo cambios de producto. La propuesta sigue en la rama de tarea hasta
confirmar su SHA por la ruta de integración. El coordinador de
[aceptación](../../knowledge/contracts/board-acceptance-recovery.md) acredita
el cierre y sus dos pasadas.

## Vista

La bandeja `git-board-pending-decisions` muestra el identificador y la
pregunta de cada tarea. La vista del encargo presenta la pregunta como texto.
Los controles `git-agent-decision-answer` y `git-agent-decision-submit`
recogen la aclaración. Cuando hay una propuesta se habilita la acción de
confirmación de SHA del encargo existente.

Responder aclara el contrato vigente. Cuando una decisión cambia sus
garantías, se aplica la [revisión del baseline](../../knowledge/quality-approval.md).
El piloto recupera el mismo encargo local y conserva la evidencia de una
deriva o interrupción. Una nueva aprobación sigue el flujo canónico de KDD.
