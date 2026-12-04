---
type: 'Task Contract'
title: 'Aclaración bloqueante en un encargo de Board'
description: 'Retomar un encargo aprobado desde Board después de una respuesta vinculada a su SHA.'
tags: ['board', 'agent', 'git', 'recovery']
task: board-blocking-decision
intent: 'Reanudar el mismo encargo efímero con una aclaración persistida.'
target: tools/kdd-board/src/git-api.ts
language: typescript
signature: 'GET /api/board/pending-decisions; POST /api/tasks/ID/assignment/answer'
test_command: 'node --test tools/kdd-board/tests/board-blocking-decisions.test.ts'
test_runner: node-test
test_scope: infrastructure
test_timeout: 240
tests: 'tools/kdd-board/tests/board-blocking-decisions.test.ts'
tests_sha256: '06bb2dde0d5fca47b946587cb92debd5d56e1ff0120fc0e4b4665ae310fb8636'
oracle_files: ['tools/kdd-board/tests/board-blocking-decisions.test.ts', 'tools/kdd-board/tests/board-blocking-agent.mjs', 'tools/kdd-board/tests/board-ephemeral-fixture.mjs', 'tools/kdd-board/tests/project-fixture.ts', 'tests/fixtures/board_ephemeral_assignment.py', 'tests/fixtures/board_finish_acceptance.py', 'tests/test_generated_task_evidence.py', 'tests/test_fixture_preparation.py', 'tests/__init__.py', 'scripts/trusted_ci.py', 'tools/kdd-board/package.json', 'tools/kdd-board/package-lock.json']
touch_only: ['tools/kdd-board/src/git-api.ts', 'tools/kdd-board/src/git-task-store.ts', 'tools/kdd-board/src/board-agent-assignment.ts', 'tools/kdd-board/public/index.html', 'tools/kdd-board/public/git-board.js', 'scripts/board_agent_assignment.py']
budget:
  cyclomatic_max: 12
  nesting_max: 4
  lines_max: 100
  params_max: 5
deps_allowed: ['node', 'python', 'git', 'codex-cli']
forbids: ['automatic-baseline-approval', 'automatic-proposal-integration', 'client-controlled-executable']
---

## Intent

Permitir una aclaración en el [encargo efímero](board-ephemeral-assignment.md).
La pregunta y su respuesta viven en el registro de ese encargo bajo el
directorio Git común. La respuesta aclara el alcance aprobado. Si modifica
una garantía, corresponde [revisar el baseline](../quality-approval.md).

## Interface

- El agente puede dejar como única entrega un nuevo archivo raíz regular
  `.kdd-board-question.json` en su copia aislada. Su JSON UTF-8 contiene
  exactamente `schema_version: 1` y `question` de 1 a 1.024 bytes UTF-8 con
  contenido visible. Se rechazan claves duplicadas y archivos de más de
  4.096 bytes. La pregunta es texto no vacío. Una pregunta malformada,
  enlazada o junto con cambios de producto falla con `TASK_DECISION`
  o `TASK_PERIMETER`.
- La consulta de encargo publica `waiting_for_answer` y `pending_decision`
  con `decision_id` único y `question`. El listado autenticado GET
  `/api/board/pending-decisions` muestra las decisiones abiertas con esos
  campos, `task_id`, `assignment_id`, `branch_base` y `approved_ref`.
- POST autenticado `/api/tasks/ID/assignment/answer` recibe solo
  `{assignment_id, decision_id, branch_base, answer}`, con respuesta de
  1 a 2.048 bytes UTF-8 con contenido visible. Devuelve la vista del mismo
  encargo con 202 durante el trabajo y 200 cuando existe un resultado.
  Formato inválido da 400. Un identificador distinto o una respuesta
  competidora da 409 `TASK_DECISION`. Deriva de refs da 409 `TASK_RACE`.
- Board muestra la bandeja `git-board-pending-decisions` con el identificador
  y la pregunta de cada tarea. En el encargo muestra la pregunta como texto
  y permite responder con `git-agent-decision-answer` y
  `git-agent-decision-submit`. Integrar sigue siendo una acción aparte.

## Invariants

- La pregunta pausa el encargo. Conserva su identidad y base. Después del
  inicio canónico, preguntar o consultar conserva main, rama de tarea,
  índice y producto. La pregunta nunca forma parte de una propuesta.
- Cotejar tarea, aprobación, main y rama originales antes de guardar
  una respuesta nueva. Serializar respuesta y despacho con el bloqueo
  existente. Guardar la respuesta antes de reanudar. Repetir la respuesta
  exacta recupera el estado sin otro despacho, incluso tras reiniciar.
- Una continuación abre una copia de la misma base y recibe en el paquete
  `decision: {decision_id, question, answer}`. Conserva el perímetro y la
  aprobación. Si se pierde la propiedad del trabajador en una fase incierta,
  conservar la respuesta y reportar la interrupción con el contrato vigente.
- La aclaración no autoriza un merge. La propuesta posterior pasa por la
  confirmación explícita del SHA y las dos pasadas de la aceptación existente.

## Examples

- Tras la pregunta, reiniciar Board y volver a pedir el encargo muestra la
  misma decisión. Dos respuestas idénticas concurrentes producen un solo
  despacho de continuación.
- Con la rama o main avanzados se conserva la pregunta. El operador puede
  revisar la deriva antes de abrir otro encargo.

## Do / Don't

Reutilizar el expediente, propietario de proceso y bloqueo del encargo.
Presentar preguntas y respuestas como datos y usar la autenticación de Board.

## Tests

Board por HTTP real, Git real y un proceso controlado en la copia del agente.
Cotejar pausa y reinicio, escrituras y referencias, autenticación y formatos,
deriva de ambas refs, reentrega y concurrencia, texto de la vista y el recibo
canónico con dos pasadas del mismo SHA. Probar entrega ambigua y esquema inválido.

## Constraints

El piloto abarca una aclaración por encargo local. Conservar Ubuntu, Windows,
dos pasadas, cobertura en la primera y el post-init vigente.
PARAR y reportar si se necesitan cambiar oráculos existentes o la aprobación.
