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
tests_sha256: '4094d87452cecdfec59ad9b6b0015dc27889ada4d3922cdae74fb8495875a8ee'
oracle_files: ['docs/reports/BOARD-BLOCKING-DECISION-PROTOCOL.md', 'tools/kdd-board/tests/board-blocking-decisions.test.ts', 'tools/kdd-board/tests/board-blocking-agent.mjs', 'tools/kdd-board/tests/board-ephemeral-fixture.mjs', 'tools/kdd-board/tests/project-fixture.ts', 'tests/fixtures/board_ephemeral_assignment.py', 'tests/fixtures/board_finish_acceptance.py', 'tests/test_generated_task_evidence.py', 'tests/test_fixture_preparation.py', 'tests/__init__.py', 'scripts/trusted_ci.py', 'scripts/oracle_execution.py', 'scripts/oracle_inventory.py', 'scripts/unittest_oracle_runner.py', 'tools/kdd-board/package.json', 'tools/kdd-board/package-lock.json']
touch_only: ['tools/kdd-board/src/git-api.ts', 'tools/kdd-board/src/server.ts', 'tools/kdd-board/src/git-task-store.ts', 'tools/kdd-board/src/board-agent-assignment.ts', 'tools/kdd-board/public/index.html', 'tools/kdd-board/public/git-board.js', 'scripts/board_agent_assignment.py']
budget:
  cyclomatic_max: 12
  nesting_max: 4
  lines_max: 100
  params_max: 5
deps_allowed: ['node', 'python', 'git', 'codex-cli']
forbids: ['automatic-baseline-approval', 'automatic-proposal-integration', 'client-controlled-executable']
---

## Intent

Retomar el [encargo efímero](board-ephemeral-assignment.md) tras una aclaración.

## Interface

Usar el [protocolo de decisión](../../docs/reports/BOARD-BLOCKING-DECISION-PROTOCOL.md).

## Invariants

- Una respuesta autenticada identifica la tarea, la decisión, el encargo y su base.
- La respuesta durable precede a la continuación. Repetirla recupera su resultado.
- Solo la confirmación del SHA propuesto permite integrar y ejecutar aceptación.

## Examples

- Reiniciar Board durante la pausa y responder conserva el identificador del encargo.
- Dos respuestas distintas dejan registrada una sola continuación.

## Do / Don't

Reutilizar el expediente local, la autenticación y el bloqueo de Board.

## Tests

Ejecutar HTTP, Git y procesos reales para la pausa, la respuesta, la recuperación y el cierre.

## Constraints

Una aclaración por encargo. Conservar ambas plataformas, dos pasadas y cobertura.
PARAR y reportar si cambia un oráculo anterior o el flujo de aprobación.
