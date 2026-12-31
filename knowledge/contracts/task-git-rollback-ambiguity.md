---
type: 'Task Contract'
title: 'Rollback de publicación de tarea sin ambigüedad de refs'
description: 'Retirar únicamente la rama creada por la operación al revertir una publicación fallida.'
tags: ['tasks', 'git', 'regression']
task: task-git-rollback-ambiguity
intent: 'Retirar únicamente la rama creada por la operación al revertir una publicación fallida.'
target: scripts/task_git.py
signature: 'def _publish(root, expected_head, changes, publication)'
test_command: 'python -m unittest tests.test_task_git_rollback_ambiguity'
test_runner: python-unittest
test_scope: infrastructure
tests: tests/test_task_git_rollback_ambiguity.py
tests_sha256: 'f1bf46576e06efc1153bbfab204324840514529ab6eca632e6f5a4d5032bce42'
oracle_files: ['tests/test_task_git_rollback_ambiguity.py', 'tests/test_board_assignment_start.py', 'tests/test_generated_task_evidence.py', 'tests/fixtures/board_finish_acceptance.py', 'tests/test_fixture_preparation.py', 'tests/__init__.py', 'scripts/trusted_ci.py']
touch_only: ['scripts/task_git.py']
budget:
  cyclomatic_max: 12
  nesting_max: 4
  lines_max: 100
  params_max: 4
deps_allowed: ['stdlib', 'git', 'task_git', 'task_model', 'task_evidence', 'process_tree', 'validate_contracts', 'validate_tasks']
forbids: ['network', 'llm', 'foreign-ref-replacement']
---

## Intent
Asegurar que una etiqueta con el mismo nombre que una rama de tarea no impida recuperar una rama tras un inicio fallido.

## Interface
Conservar el coordinador de publicación y resolver siempre la referencia directa bajo refs/heads/ al limpiar el rollback.

## Invariants
- La limpieza de la rama debe verificar la ref directa creada por la operación, no un nombre abreviado que Git pueda resolver a una etiqueta.
- Una ref/tag ajena permanece intacta.
- El reintento después del rollback puede crear la rama de tarea normalmente y publicar el cambio.

## Examples
- Si refs/tags/task/TASK-001 existe y una publicación falla antes del commit, eliminar la rama temporal, preservar la etiqueta y permitir el reintento.
- Sin etiqueta homónima, la ruta normal también permite un rollback y reintento de la rama.

## Do / Don't
Usar nombres de ref completos para leer, crear y borrar referencias. No mover ni borrar una etiqueta homónima.

## Tests
El test usa un repositorio Git temporal, inyecta el fallo antes del commit, verifica el rollback y repite la publicación.

## Constraints
PARAR y reportar si se necesita cambiar la semántica pública de task_git, el modelo de refs o un sello previo.
