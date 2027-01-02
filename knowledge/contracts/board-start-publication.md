---
type: 'Task Contract'
title: 'Publicación recuperable del inicio de Board'
description: 'Vincular el reintento con el commit exacto de inicio cuando falla el registro privado.'
tags: ['board', 'review', 'regression']
task: board-start-publication
intent: 'Vincular el reintento con el commit exacto de inicio cuando falla el registro privado.'
target: scripts/board_agent_assignment.py
signature: 'def _submit(root, path, task_id, approved)'
test_command: 'python -m unittest tests.test_board_start_publication'
test_runner: python-unittest
test_scope: infrastructure
tests: tests/test_board_start_publication.py
tests_sha256: '9d8febfecf2950f17a3d88d5ca64e42767a2f49d6a492f7d40e5fd890e27ad27'
oracle_files: ['tests/test_board_start_publication.py', 'tests/test_board_assignment_start.py', 'tests/test_board_resume_safety.py', 'tests/fixtures/board_finish_acceptance.py', 'tests/test_generated_task_evidence.py', 'tests/test_fixture_preparation.py', 'tests/__init__.py', 'scripts/trusted_ci.py']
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
Complementar la [admisión del encargo](board-assignment-start.md) y la [recuperación](board-assignment-state-recovery.md) sin atribuir a Board un inicio manual.

## Interface
Mantener POST de asignación y los estados de consulta. La identidad de la publicación es privada del coordinador.

## Invariants
- Antes de guardar el intento, rechazar colisiones de la rama Git con una rama ancestro o descendiente, incluidas las empaquetadas.
- Si se publica el inicio y fallan las escrituras de su acuse, recuperar solo el SHA acreditado bajo el mismo bloqueo, con la rama sin tocar. Conservar la base y despachar una sola vez.

## Examples
- Una rama hermana no impide el inicio.
- Un inicio manual con el mismo motivo o un commit distinto con el mismo árbol no son el inicio acreditado.

## Do / Don't
No inferir propiedad solo por campos de la tarea. Sin identidad durable o ante deriva de la rama, no despachar.

## Tests
Repositorio Git real, colisiones en ambos sentidos, fallos consecutivos de escritura en primer inicio y reanudación y sustituciones ajenas.

## Constraints
PARAR y reportar si se necesita sustituir un bloqueo o una rama ajena. Se confía en el directorio privado de Git, no en datos del agente.
