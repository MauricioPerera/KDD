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
test_timeout: 360
tests: 'tools/kdd-board/tests/board-acceptance-recovery.test.ts'
tests_sha256: 'c8df78fad2acf90cc2f23f08808d8607c13534be52fef910297b56b8c24074e9'
oracle_files: ['tools/kdd-board/tests/board-acceptance-recovery.test.ts', 'tools/kdd-board/tests/board-recovery-server.mjs', 'tools/kdd-board/tests/project-fixture.ts', 'tests/fixtures/board_finish_acceptance.py', 'tests/fixtures/board_recovery_project.py', 'tests/test_generated_task_evidence.py', 'tests/test_fixture_preparation.py', 'tests/__init__.py', 'scripts/trusted_ci.py', 'tools/kdd-board/package.json', 'tools/kdd-board/package-lock.json']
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

Retomar el [cierre con aceptación](board-finish-acceptance.md) después de reiniciar Board.

## Interface

Antes de responder 202 persistir `run_id`, tarea, `tested_commit` y `approved_ref`. Despachar en segundo plano. Recuperar al abrir el repositorio. `GET` solo consulta. Repetir `POST` reusa el intento. Un fallo confirmado admite otro identificador únicamente con un reintento explícito.

## Invariants

- Un intento activo por repositorio. Si su trabajador sigue vivo, esperar su resultado. Si se interrumpió, reanudar con las dos pasadas completas una vez contenido el árbol anterior.
- Recuperar solo un bloqueo propio sin procesos activos. Un bloqueo ajeno o de pertenencia incierta produce `TASK_LOCK` y conserva sus bytes.
- Conservar la identidad del intento y cotejar sus dos SHA. Un candidato obsoleto produce `TASK_RACE`. Si quedaron cambios locales sin cierre confirmado, preservar índice y archivos y reportar `TASK_DIRTY`.
- Conservar el resultado aunque se pierda el proceso HTTP. Acreditar `done` con un único cierre Git cuyo padre sea el candidato, el recibo canónico y su hash.

## Examples

- Con el trabajador vivo, otra instancia devuelve el mismo intento sin lanzarlo de nuevo.
- Tras una interrupción con Git limpio, se ejecutan ambas pasadas del SHA original.

## Do / Don't

Reutilizar el coordinador y la proyección de recibos vigentes.

## Tests

HTTP, Git y oráculos reales en procesos separados. Interrumpir antes de despachar y durante la matriz. Comprobar identidad, bloqueos, deriva del SHA, archivos locales, reintento y recibo. La interrupción, la barrera y la limpieza cotejan PID e inicio.

## Constraints

Conservar aprobación humana, autenticación, límites existentes, Ubuntu y Windows, dos pasadas y cobertura en la primera. PARAR y reportar si se necesita ampliar el perímetro.
