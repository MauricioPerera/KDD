---
type: 'Task Contract'
title: 'Admisión de encargos de Board'
description: 'Validar el inicio de un encargo antes de persistirlo, también al reanudar una tarea.'
tags: ['board', 'git', 'regression']
task: board-assignment-start
intent: 'Coordinar el inicio de un encargo sobre la rama original de una tarea admisible.'
target: scripts/board_agent_assignment.py
signature: 'def _submit(root, path, task_id, approved)'
test_command: 'python -m unittest tests.test_board_assignment_start tests.test_board_resume_safety'
test_runner: python-unittest
test_scope: infrastructure
tests: tests/test_board_assignment_start.py
tests_sha256: '804fa5984c14c80d221ee3f7d4582b098164d0d3f1073f6c7da070af82f3de65'
oracle_files: ['tests/test_board_assignment_start.py', 'tests/test_board_resume_safety.py', 'tests/fixtures/board_finish_acceptance.py', 'tests/test_generated_task_evidence.py', 'tests/test_fixture_preparation.py', 'tests/__init__.py', 'scripts/trusted_ci.py']
touch_only: ['scripts/board_agent_assignment.py', 'scripts/task_git.py']
budget:
  cyclomatic_max: 12
  nesting_max: 4
  lines_max: 100
  params_max: 5
deps_allowed: ['stdlib', 'git', 'task_git', 'task_model', 'tasks', 'task_evidence', 'process_tree', 'validate_contracts', 'validate_tasks']
forbids: ['automatic-baseline-approval', 'automatic-proposal-integration', 'foreign-branch-replacement']
---

## Intent
Aplicar el [diario Git](task-journal.md) al [encargo](board-ephemeral-assignment.md) sin dejar trabajo ficticio.

## Interface
Conservar la consulta y el envío por identificador y SHA aprobado.

## Invariants
Una transición inválida no publica registro, rama ni commit. El padre del inicio en main no sustituye a la base original de la rama. Solo se despacha una vez.

## Examples
- Una dependencia pendiente impide encargar hasta que termina.
- Al reanudar, la propuesta conserva el padre original.
- Una rama con trabajo previo, simbólica u ocupada por otro worktree no se sobrescribe. El contrato y la política de la base de trabajo deben coincidir con los aprobados.

## Do / Don't
Reutilizar el plan de la transición bajo el bloqueo canónico. No inferir una aprobación ni una confirmación.

## Tests
Git real, despacho interceptado y pérdida de respuesta después de publicar el inicio.

## Constraints
Mantener las garantías de [recuperación](board-assignment-state-recovery.md) y los oráculos anteriores. PARAR y reportar si hay que sustituir un bloqueo ajeno.
