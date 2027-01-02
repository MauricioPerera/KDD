---
type: 'Task Contract'
title: 'Recuperación del acuse de publicación de propuestas Board'
description: 'Conservar la identidad de una propuesta cuando se pierde el acuse posterior a actualizar la rama.'
tags: ['board', 'git', 'regression']
task: board-proposal-ack
intent: 'Conservar la identidad de una propuesta cuando se pierde el acuse de publicación.'
target: scripts/board_agent_assignment.py
signature: 'def _work(root, path, assignment_id)'
test_command: 'python -m unittest tests.test_board_proposal_ack'
test_runner: python-unittest
test_scope: infrastructure
tests: tests/test_board_proposal_ack.py
tests_sha256: 'f0a32ac191bd32978543d0b0d1eb35048dd2e1ae94be6d056513a152dced1fba'
oracle_files: ['tests/test_board_proposal_ack.py', 'tests/test_board_assignment_start.py', 'tests/test_board_start_publication.py', 'tests/test_board_resume_safety.py', 'tests/fixtures/board_finish_acceptance.py', 'tests/test_generated_task_evidence.py', 'tests/test_fixture_preparation.py', 'tests/__init__.py', 'scripts/trusted_ci.py']
touch_only: ['scripts/board_agent_assignment.py']
budget:
  cyclomatic_max: 12
  nesting_max: 4
  lines_max: 100
  params_max: 5
deps_allowed: ['stdlib', 'git', 'task_git', 'task_model', 'task_evidence', 'process_tree', 'validate_contracts', 'validate_tasks']
forbids: ['network', 'llm', 'automatic-proposal-integration']
---

## Intent
Hacer que una publicación ya confirmada por update-ref sobreviva a la pérdida del acuse local y sea recuperable como propuesta.

## Interface
El trabajador conserva el assignment_id, verifica la titularidad vigente y registra el commit exacto publicado en el estado durable de Board.

## Invariants
- Si la ref de propuesta apunta al commit publicado aunque update-ref informe un error, registrar ese OID en proposed_commit y dejar el estado en proposed.
- No marcar como failed ni dejar proposed_commit vacío cuando la publicación fue efectiva y la asignación sigue siendo vigente.
- Si la asignación perdió titularidad, no alterar su registro ni publicar una propuesta nueva.

## Examples
- update-ref avanza la rama y el acuse falla: Board sigue mostrando una propuesta recuperable con el mismo OID.
- La ref cambia a un commit ajeno: no se registra como propuesta de la asignación.

## Do / Don't
Releer la ref directa bajo bloqueo y asociar su OID a la asignación. No integrar automáticamente ni aceptar una ref que haya cambiado a otro commit.

## Tests
El oráculo inyecta un fallo inmediatamente después de que Git aplica update-ref y comprueba el estado durable y la vista.

## Constraints
PARAR y reportar si se requiere cambiar el esquema durable de asignación, alterar los oráculos anteriores o relajar la titularidad de rama.
