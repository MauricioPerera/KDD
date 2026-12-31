---
type: 'Task Contract'
title: 'Bytes binarios del inventario de calidad'
description: 'Comparar los oráculos binarios con sus bytes exactos según los atributos del commit aprobado.'
tags: ['quality', 'review', 'regression']
task: quality-binary-oracles
intent: 'Comparar los oráculos binarios con sus bytes exactos según los atributos del commit aprobado.'
target: scripts/verify_quality.py
signature: 'def approve(root, policy_path, reference, *, require_oracle_reviews=False)'
test_command: 'python -m unittest tests.test_quality_binary_oracles'
test_runner: python-unittest
test_scope: infrastructure
tests: tests/test_quality_binary_oracles.py
tests_sha256: '487cee26a137f7be47f2c048ef70fff497c5083b63bf7dfbfebad8cb142e2fdf'
oracle_files: ['tests/test_quality_binary_oracles.py', 'tests/test_quality_inventory_bundles.py', 'tests/test_required_product_controls.py', 'tests/test_quality_oracle_reviews.py', 'tests/test_mutation_control_evidence.py', 'tests/test_fixture_preparation.py', 'tests/__init__.py']
touch_only: ['scripts/verify_quality.py']
budget:
  cyclomatic_max: 12
  nesting_max: 4
  lines_max: 150
  params_max: 5
deps_allowed: ['stdlib', 'git', 'oracle_inventory', 'mutation_audit', 'validate_contracts', 'validate_budgets', 'process_tree']
forbids: ['network', 'llm', 'candidate-imports']
---

## Intent
Completar la [protección de inventario](quality-inventory-protection.md) incluso sin evidencia de tareas generadas.

## Interface
Aplicar el criterio binario de [inventario](oracle-inventory.md) antes de ejecutar controles y después de cada operación del perfil de calidad.

## Invariants
- Los perfiles oracle_reviews y required_controls usan los atributos del commit aprobado, no los del candidato. Un archivo marcado -text conserva sus bytes exactos aunque no contenga NUL.
- Comprobar el checkout, el índice y el commit. Mantener la equivalencia de fines de línea de texto y la compatibilidad histórica de perfiles sin inventario.

## Examples
- Cambiar CRLF por LF en una muestra binaria protegida es un fallo, aunque el candidato cambie sus atributos a texto.
- Un paquete de texto equivalente y una muestra intacta permiten las dos pasadas.

## Do / Don't
Usar únicamente módulos aprobados. No confiar en los atributos del árbol de trabajo para clasificar el inventario.

## Tests
Repositorio Git temporal, ambos perfiles por separado, sustitución en cada superficie y un control positivo conjunto.

## Constraints
PARAR y reportar si el commit aprobado no permite determinar la integridad del inventario.
