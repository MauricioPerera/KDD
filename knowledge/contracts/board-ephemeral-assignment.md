---
type: 'Task Contract'
title: 'Encargo efímero e integración desde Board'
description: 'Encargar una tarea Git aprobada a un agente local y cerrar la propuesta exacta con aceptación recuperable.'
tags: ['board', 'agent', 'git', 'acceptance']
task: board-ephemeral-assignment
intent: 'Coordinar el encargo, la entrega y la confirmación humana de una tarea Git desde Board.'
target: tools/kdd-board/src/git-api.ts
language: typescript
signature: 'GET y POST /api/tasks/ID/assignment; POST /api/tasks/ID/integration'
test_command: 'node --test tools/kdd-board/tests/board-ephemeral-assignment.test.ts'
test_runner: node-test
test_scope: infrastructure
test_timeout: 240
tests: 'tools/kdd-board/tests/board-ephemeral-assignment.test.ts'
tests_sha256: '8f7083626a29cbab220f92e3dfc98476e089cd60f0d932770d0296784c0fc915'
oracle_files: ['tools/kdd-board/tests/board-ephemeral-assignment.test.ts', 'tools/kdd-board/tests/board-ephemeral-fixture.mjs', 'tools/kdd-board/tests/project-fixture.ts', 'tests/fixtures/board_ephemeral_assignment.py', 'tests/fixtures/board_finish_acceptance.py', 'tests/test_generated_task_evidence.py', 'tests/test_fixture_preparation.py', 'tests/__init__.py', 'scripts/trusted_ci.py', 'tools/kdd-board/package.json', 'tools/kdd-board/package-lock.json']
touch_only: ['tools/kdd-board/src/git-api.ts', 'tools/kdd-board/src/git-task-store.ts', 'tools/kdd-board/src/board-agent-assignment.ts', 'tools/kdd-board/public/git-board.js', 'scripts/board_agent_assignment.py', 'scripts/task_git.py']
budget:
  cyclomatic_max: 12
  nesting_max: 4
  lines_max: 100
  params_max: 5
deps_allowed: ['node', 'python', 'git', 'codex-cli']
forbids: ['automatic-baseline-approval', 'automatic-proposal-integration', 'client-controlled-executable']
---

## Intent

Continuar el [piloto del banco](../../docs/reports/KDD-BANCO-REGRESIONES-LECCIONES.md) desde la asignación hasta el [cierre recuperable](board-acceptance-recovery.md). Aplicar el [contexto de delegación](../delegacion-efimera-goldfish.md).

## Interface

- En modo Git, con la autenticación vigente, GET `/api/tasks/ID/assignment` consulta el encargo o devuelve `null`. POST de la misma ruta recibe solo `{approved_ref}`, un SHA completo que debe coincidir con el del nodo `ready`. Un primer encargo devuelve HTTP 202. Repetir el pedido devuelve el mismo `assignment_id` y su estado. Un SHA de aprobación distinto devuelve HTTP 409.
- El encargo publica `assignment_id`, `task_id`, `approved_ref`, `branch_base`, `contract_sha256`, `state` y `proposed_commit` o `null`. Los estados son `working`, `proposed`, `integrated` y `failed`. Un fallo publica un código estable. Un encargo integrado identifica también `integrated_commit`.
- El operador configura la invocación local con `KDD_BOARD_AGENT_ARGV`, una lista de argumentos fija cuyo primer elemento es un ejecutable absoluto. Board abre una sesión `codex exec --ephemeral --skip-git-repo-check` con sandbox `workspace-write` en una copia separada del árbol Git original, sin metadatos Git, y suministra por stdin un encargo JSON con versión, identidad de tarea, SHA de aprobación, base, ruta y huella SHA-256 del contrato, perímetro y comando de prueba. El token de Board y cualquier dato del vault quedan fuera del encargo y del entorno del agente. Pasar solo las variables de proceso necesarias para el ejecutor local.
- POST `/api/tasks/ID/integration` recibe solo `{assignment_id, proposed_commit}`. Es la confirmación explícita del operador sobre la entrega visible. Devuelve `assignment_id`, `proposed_commit`, `integrated_commit` y el estado de `acceptance` de la ruta canónica, con HTTP 202 mientras se ejecuta y 200 al confirmar el cierre. Un SHA distinto o un avance de main incompatible devuelve 409 antes de integrar.
- La vista Git permite iniciar el encargo desde una tarea lista, consultar su estado y confirmar el SHA visible. Las acciones tienen los IDs git-agent-assignment-start y git-agent-assignment-confirm. Volver a abrir la tarea permite recuperar la propuesta y el estado del cierre.

## Invariants

- KDD toma el contrato y sus bytes del baseline explícito ya registrado por una persona. El encargo usa el inicio y la rama canónicos de KDD. Una llamada inválida preserva el nodo, refs, registros y archivos. El ejecutable, los argumentos fijos y el checkout los elige la configuración de Board.
- Persistir el identificador del encargo y su base antes de despachar. Serializar el registro y la publicación con el bloqueo Git canónico. Cotejar el estado del trabajador antes de despachar otro. Una propuesta persistida se recupera tras reiniciar y no vuelve a ejecutar al agente. Una salida sin entrega o una interrupción durante la generación con resultado incierto queda visible y el mismo pedido no despacha otro trabajo.
- Registrar como propietario al proceso que ejecuta el trabajo, identificado por su PID y su hora de inicio. El trabajador conserva el entorno virtual del Python configurado por el operador, incluso al iniciar desde un lanzador de `venv` en Windows.
- Solo el coordinador incorpora al repositorio la entrega del agente. Comprobar el perímetro sobre cambios reales y conservar contrato, oráculos, políticas y referencia aprobada. Una entrega fuera del perímetro, vacía o con modos no regulares falla sin avanzar la rama de la tarea. Una entrega válida produce un commit de propuesta que desciende de `branch_base`, sin merge ni aceptación automática.
- Registrar la confirmación humana sobre el SHA exacto antes de integrar. Bajo el directorio Git común, kdd-board-assignments/ID.json conserva confirmation con assignment_id, proposed_commit y expected_main. El coordinador persiste esos datos antes de preparar el avance de main. Cotejar tip, base y main bajo el bloqueo canónico. Si el merge ya quedó publicado por una confirmación registrada, recuperar el SHA de integración y reutilizarlo. Un merge externo por sí solo no acredita esa confirmación. Verificar las dos pasadas con el coordinador de aceptación existente y su recibo Git. Una repetición durante o después del cierre devuelve la misma entrega y el mismo intento de aceptación. El cierre cuenta una sola vez y su padre es el SHA probado.
- Cada ruta de lectura es de solo lectura. La autoridad del agente se limita a entregar un cambio dentro del perímetro en el checkout aislado. La recuperación canónica de una aceptación y las operaciones manuales existentes conservan su interfaz.

## Examples

- El operador encarga una tarea aprobada, reinicia Board después de recibir la propuesta, recupera el identificador original y confirma el SHA. Dos peticiones de integración y la reapertura tras el cierre muestran un solo merge y un solo recibo.
- Un agente modifica un oráculo o una ruta ajena. Board registra el fallo y conserva la rama y los oráculos.
- El operador recibe una propuesta y main avanza antes de confirmar. Board rechaza la integración obsoleta.

## Do / Don't

Reutilizar la rama, el bloqueo y la aceptación de KDD. El integrador local anterior aporta el patrón de propuesta por SHA. El nuevo flujo delega el cierre al coordinador recuperable.

## Tests

Las integraciones usan Board HTTP, procesos nuevos, Git y el oráculo instrumentado de aceptación. Comprueban aprobación y autenticación, un despacho observable, envíos concurrentes y reinicio del Board que despachó a un trabajador vivo, entrega vacía o fuera de perímetro, deriva de main y del tip de la tarea, rechazo de un merge externo, confirmación explícita con su registro presente antes de cambiar la ref Git, recuperación después de reiniciar, el mismo identificador al repetir y la identidad, los IDs y el número de pasadas del recibo canónico. La prueba de vista ejecuta el JavaScript real de Board contra ese servidor HTTP en un DOM simulado. Una integración crea un `venv` estándar, coteja el prefijo y el PID del trabajador vivo y comprueba el rechazo del mismo PID con hora de inicio distinta. Reinicia Board con el agente activo y exige un único encargo que publica la propuesta en su rama. El piloto adicional usa el agente local real sobre TASK-007 del banco. El CI puede ejecutar las pruebas mediante un ejecutable determinista del fixture, sin contactar al proveedor del agente.

## Constraints

Conservar la aprobación humana del baseline y de la propuesta, la autenticación de Board, el perímetro de la tarea y las dos pasadas del coordinador. El piloto coordina en el mismo repositorio local; la recuperación entre máquinas sigue el alcance del diario existente. PARAR y reportar si se necesita cambiar un oráculo anterior o una protección.
