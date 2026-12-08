---
type: 'Task Contract'
title: 'RecuperaciÃ³n del estado de encargos efÃ­meros de Board'
description: 'Recuperar un encargo y una propuesta ante fallos de persistencia entre el registro local y Git.'
tags: ['board', 'agent', 'git', 'recovery']
task: board-assignment-state-recovery
intent: 'Recuperar el mismo encargo de Board tras un fallo de persistencia.'
target: scripts/board_agent_assignment.py
language: python
signature: 'def _submit(root, path, task_id, approved)'
test_command: 'node --test tools/kdd-board/tests/board-assignment-state-recovery.test.ts'
test_runner: node-test
test_scope: infrastructure
test_timeout: 300
tests: 'tools/kdd-board/tests/board-assignment-state-recovery.test.ts'
tests_sha256: '5b8dab02b5e7a199f1b44675ce802429a554d41e3dbf24c1465247fd3b7420df'
oracle_files: ['tools/kdd-board/tests/board-assignment-state-recovery.test.ts', 'tools/kdd-board/tests/board-ephemeral-fixture.mjs', 'tools/kdd-board/tests/project-fixture.ts', 'tests/fixtures/board_assignment_storage_fault.py', 'tests/fixtures/board_ephemeral_assignment.py', 'tests/fixtures/board_finish_acceptance.py', 'tests/test_generated_task_evidence.py', 'tests/test_fixture_preparation.py', 'tests/__init__.py', 'scripts/trusted_ci.py', 'tools/kdd-board/package.json', 'tools/kdd-board/package-lock.json']
touch_only: ['scripts/board_agent_assignment.py']
budget:
  cyclomatic_max: 12
  nesting_max: 4
  lines_max: 100
  params_max: 5
deps_allowed: ['node', 'python', 'git']
forbids: ['automatic-baseline-approval', 'automatic-proposal-integration', 'client-controlled-executable', 'unsafe-recovery-of-foreign-locks']
---

## Intent
Recuperar el [encargo efímero](board-ephemeral-assignment.md) ante fallos de persistencia.

## Interface
Conservar las rutas de Board, el identificador del encargo y la confirmación del SHA.

## Invariants
- Si falla el primer guardado, preservar la tarea lista, main y las ramas.
- Si se publica el inicio antes de perder la respuesta, recuperar el encargo
  persistido y despachar una sola vez. Rechazar un inicio ajeno o deriva de main.
- Si falla el guardado final tras publicar la propuesta, recuperar su SHA exacto.
  Una rama distinta bloquea la confirmación. Consultar conserva el registro.
- Reutilizar el bloqueo canónico. Un despacho incierto sigue el contrato
  original. La persona conserva la decisión de integrar.

## Examples
- Una escritura fallida deja la tarea lista.
- Reintentar la propuesta confirmada deja un cierre con dos pasadas.

## Do / Don't
Cotejar el registro y Git. Preservar bloqueos ajenos y el perímetro vigente.

## Tests
Board HTTP, procesos Python y Git reales. Fallar la escritura o la respuesta
de Git en la copia de prueba y reiniciar Board. Cotejar refs, despacho,
rechazo de deriva y el recibo tras confirmar.

## Constraints
Cubrir fallos de escritura con el bloqueo liberado. El piloto real de Codex
usa workspace-write y corre fuera de CI. Conservar Ubuntu y Windows.
PARAR y reportar si se requiere cambiar el bloqueo general o un oráculo aprobado.
