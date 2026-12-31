---
type: 'Task Contract'
title: 'Cierre de Board por rama canónica'
description: 'Vincular la evidencia del cierre y los fallos del trabajador a la asignación vigente.'
tags: ['board', 'review', 'regression']
task: board-canonical-finish
intent: 'Vincular la evidencia del cierre y los fallos del trabajador a la asignación vigente.'
target: scripts/task_git.py
signature: 'def _finish(root, task, options, head)'
test_command: 'python -m unittest tests.test_board_canonical_finish'
test_runner: python-unittest
test_scope: infrastructure
test_timeout: 240
tests: tests/test_board_canonical_finish.py
tests_sha256: 'bd8acc203dcc05a4188a2f84ccf1514b29c4c2aefc4def325463575ceb84650d'
oracle_files: ['tests/test_board_canonical_finish.py', 'tests/test_board_assignment_start.py', 'tests/fixtures/board_finish_acceptance.py', 'tests/test_generated_task_evidence.py', 'tests/test_fixture_preparation.py', 'tests/__init__.py', 'scripts/trusted_ci.py']
touch_only: ['scripts/board_agent_assignment.py', 'scripts/task_git.py']
budget:
  cyclomatic_max: 12
  nesting_max: 4
  lines_max: 100
  params_max: 4
deps_allowed: ['stdlib', 'git', 'task_git', 'task_model', 'tasks', 'task_evidence', 'process_tree', 'validate_contracts', 'validate_tasks']
forbids: ['automatic-baseline-approval', 'automatic-proposal-integration', 'foreign-branch-replacement']
---

## Intent
Preservar la [titularidad de Board](board-branch-ownership.md) hasta el [cierre con aceptación](task-finish-acceptance.md).

## Interface
El CLI de tareas conserva los argumentos de cierre y el formato del recibo. La rama se identifica dentro de refs/heads, no mediante un nombre abreviado.

## Invariants
- Obtener la punta directa de la rama de la tarea antes y después de verificar. Una etiqueta homónima o una referencia simbólica no acredita integración.
- El trabajador que perdió la asignación no cambia la propuesta ni registra un fallo sobre el encargo anterior. Un fallo del trabajador vigente sí debe quedar registrado.

## Examples
- Una etiqueta que apunta a la base no bloquea una propuesta ya integrada.
- Una etiqueta integrada no permite cerrar una rama adelantada o redirigida. Si la punta cambia durante las pruebas, no hay recibo.

## Do / Don't
Reutilizar el bloqueo y la consulta de referencias de Git. No cambiar etiquetas, checkouts ni ramas ajenas.

## Tests
Git real, reanudación hasta el recibo, deriva de la rama durante la verificación y reasignación dentro de la ejecución del trabajador.

## Constraints
PARAR y reportar si hace falta cambiar la aprobación humana, el esquema de evidencia o un oráculo anterior.
