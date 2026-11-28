---
type: 'Task Contract'
title: 'Recuperar el cierre con aceptación de Board'
description: 'Conservar el intento y su recibo al reiniciar Board mientras se comprueba una tarea Git.'
tags: ['board', 'acceptance', 'git', 'recovery']
task: board-acceptance-recovery
intent: 'Retomar una aceptación autorizada para el mismo candidato con un único cierre Git.'
target: tools/kdd-board/src/task-acceptance.ts
language: typescript
signature: 'POST y GET /api/tasks/ID/acceptance'
test_command: 'node --test tools/kdd-board/tests/board-acceptance-recovery.test.ts'
test_runner: node-test
test_scope: infrastructure
test_timeout: 240
tests: 'tools/kdd-board/tests/board-acceptance-recovery.test.ts'
tests_sha256: '75d19ee956f304d199575bcd1937ab9f1c7722a76b5dd752c790162ac3f800d3'
oracle_files: ['tools/kdd-board/tests/board-acceptance-recovery.test.ts', 'tools/kdd-board/tests/board-recovery-server.mjs', 'tools/kdd-board/tests/project-fixture.ts', 'tests/fixtures/board_finish_acceptance.py', 'tests/test_generated_task_evidence.py', 'tests/test_fixture_preparation.py', 'tests/__init__.py', 'scripts/trusted_ci.py', 'tools/kdd-board/package.json', 'tools/kdd-board/package-lock.json']
touch_only: ['tools/kdd-board/src/task-acceptance.ts', 'tools/kdd-board/src/git-api.ts', 'tools/kdd-board/src/git-task-store.ts', 'tools/kdd-board/src/server.ts', 'tools/kdd-board/src/task-acceptance-record.ts', 'scripts/tasks.py', 'scripts/task_git.py']
budget:
  cyclomatic_max: 12
  nesting_max: 4
  lines_max: 100
  params_max: 5
deps_allowed: ['node', 'python', 'git']
forbids: ['network-outside-board-loopback', 'llm', 'automatic-baseline-approval']
---

## Intent

El [cierre asíncrono](board-finish-acceptance.md) conserva el recibo en Git. En el banco de regresiones, reiniciar Board durante la matriz perdió el identificador HTTP. En Ubuntu el trabajador original llegó al cierre. En Windows se interrumpió y su bloqueo impidió continuar.

## Interface

Antes de responder HTTP 202, registrar de forma durable el `run_id`, el identificador de tarea, el `tested_commit` y el `approved_ref`. Al volver a abrir el repositorio, recuperar el intento sin una solicitud nueva. `GET` consulta el estado y `POST` del mismo candidato reutiliza ese identificador mientras el intento se recupera, se ejecuta o ya tiene cierre. El reintento explícito de un fallo confirmado conserva las reglas del contrato de cierre.

## Invariants

- Coordinar los intentos por repositorio Git. Dos procesos de Board comparten la identidad y puede haber un solo trabajador activo para el intento. Si el trabajador original sigue vivo, dejar que termine y cotejar su resultado. Si dejó una ejecución incompleta, reanudar el intento con una matriz nueva y completa.
- Recuperar únicamente el bloqueo comprobado de un trabajador propio que terminó. Conservar los bloqueos activos o cuya pertenencia al intento no se pueda demostrar, incluso al reiniciar. Si ese bloqueo impide recuperar el intento, registrar `failed` con `TASK_LOCK` y el identificador original. La consulta de estado carece de efectos de escritura o ejecución.
- Cotejar el SHA candidato y el baseline originales. Si `main` avanzó antes de reanudar, mostrar `failed` con `TASK_RACE` y el mismo `run_id`. Una matriz interrumpida carece de crédito para las dos pasadas y los resultados deben seguir vinculados al candidato exacto.
- Considerar completado el intento únicamente con el recibo canónico y un único cierre Git cuyo padre sea el candidato. Conservar `run_id` y la huella del recibo también tras reiniciar con el cierre ya publicado. Conservar también el fallo confirmado para exigir un reintento explícito.

## Examples

- Board vuelve a abrir un proyecto mientras su trabajador sigue con las pruebas y devuelve el identificador original.
- Tras perder al trabajador, Board recupera el intento, verifica ambas pasadas y publica un cierre.

## Do / Don't

Reutilizar el coordinador y la proyección de evidencia de Board. Verificar la relación del trabajador con el intento antes de recuperar sus recursos.

## Tests

Ejecutar Board en procesos separados con HTTP real, un Git desechable y el oráculo del cierre asíncrono. Cubrir la reconexión con trabajador vivo, la muerte del servidor y del trabajador, dos recuperadores simultáneos, el cambio de SHA durante la interrupción, el resultado tras otro reinicio, un fallo confirmado y un bloqueo externo preservado con o sin un intento pendiente. Cotejar el padre Git, la huella del recibo y los IDs de las dos pasadas.

## Constraints

Conservar autenticación, aprobación humana, límites vigentes y cierre histórico. Mantener Ubuntu, Windows, ambas pasadas y cobertura en la primera. PARAR y reportar si hace falta modificar otros oráculos o el runtime de CI.
