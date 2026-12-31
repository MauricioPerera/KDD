---
type: 'Task Contract'
title: 'Reserva y titularidad de la rama de Board'
description: 'Rechazar ramas reservadas e inicios ajenos antes de publicar una entrega de Board.'
tags: ['board', 'review', 'regression']
task: board-branch-ownership
intent: 'Rechazar ramas reservadas e inicios ajenos antes de publicar una entrega de Board.'
target: scripts/board_agent_assignment.py
signature: 'def _submit(root, path, task_id, approved)'
test_command: 'python -m unittest tests.test_board_branch_ownership'
test_runner: python-unittest
test_scope: infrastructure
tests: tests/test_board_branch_ownership.py
tests_sha256: '34e3401e2b1713c09fe5c30516e2b16518ee73fc7122508acd8e14a61d7fd24d'
oracle_files: ['tests/test_board_branch_ownership.py', 'tests/test_board_assignment_start.py', 'tests/test_board_resume_safety.py', 'tests/fixtures/board_finish_acceptance.py', 'tests/test_generated_task_evidence.py', 'tests/test_fixture_preparation.py', 'tests/__init__.py', 'scripts/trusted_ci.py']
touch_only: ['scripts/board_agent_assignment.py']
budget:
  cyclomatic_max: 12
  nesting_max: 4
  lines_max: 100
  params_max: 5
deps_allowed: ['stdlib', 'git', 'task_git', 'task_model', 'tasks', 'task_evidence', 'process_tree', 'validate_contracts', 'validate_tasks']
forbids: ['automatic-baseline-approval', 'automatic-proposal-integration', 'foreign-branch-replacement']
---

## Intent
Conservar la [publicación recuperable](board-start-publication.md) sin reclamar un nombre reservado ni la tarea de otra persona.

## Interface
Usar el bloqueo y las identidades del [inicio de Board](board-assignment-start.md). La comprobación de disponibilidad no publica referencias.

## Invariants
- Antes de persistir el primer intento, descartar conflictos con referencias simbólicas sin destino y ramas reservadas en otros worktrees, incluso si todavía no tienen commit.
- Exigir el SHA de inicio canónico antes de publicar la propuesta, igual que al integrar. Una nueva asignación con la misma base no autoriza al trabajador anterior.

## Examples
- Un ancestro, el nombre exacto o un descendiente sin destino impiden iniciar. Una rama hermana no lo impide.
- Tras bloqueo, reanudación e inicio manual, el encargo anterior no modifica el registro ni la rama al intentar publicar.

## Do / Don't
No ejecutar hooks de publicación durante la consulta de disponibilidad. No cambiar la publicación real ni su verificación de Git.

## Tests
Git real, ramas simbólicas, checkout huérfano, reintento válido y cambio de responsable durante el trabajo.

## Constraints
PARAR y reportar si hace falta limpiar una referencia o un checkout ajeno. Se presupone la coordinación con el bloqueo común de KDD.
