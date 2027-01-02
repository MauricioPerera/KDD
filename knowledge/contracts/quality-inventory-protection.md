---
type: 'Task Contract'
title: 'Perímetro del inventario de calidad'
description: 'Exigir protección de todas las entradas declaradas antes de admitir un control de calidad.'
tags: ['quality', 'review', 'regression']
task: quality-inventory-protection
intent: 'Exigir protección de todas las entradas declaradas antes de admitir un control de calidad.'
target: scripts/verify_quality.py
signature: 'def approve(root, policy_path, reference, *, require_oracle_reviews=False)'
test_command: 'python -m unittest tests.test_quality_inventory_protection'
test_runner: python-unittest
test_scope: infrastructure
tests: tests/test_quality_inventory_protection.py
tests_sha256: 'a71216fca494478f3def12effeb99f18e540072946120d6da4167e3852350da9'
oracle_files: ['tests/test_quality_inventory_protection.py', 'tests/test_quality_inventory_bundles.py', 'tests/test_required_product_controls.py', 'tests/test_quality_oracle_reviews.py', 'tests/test_mutation_control_evidence.py', 'tests/test_fixture_preparation.py', 'tests/__init__.py']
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
Completar la [carga de los bundles](quality-inventory-bundles.md) con el [inventario aprobado](oracle-inventory.md).

## Interface
Conservar las políticas de approve, el informe de dos pasadas y la compatibilidad histórica sin inventario.

## Invariants
- En los perfiles oracle_reviews y required_controls, toda entrada de oracle_files del contrato aprobado debe pertenecer a protected, incluidos paquetes y datos.
- Comprobar los bytes aprobados con el lector aislado antes de ejecutar el oráculo o los checks ordinarios.

## Examples
- Un paquete y un archivo de datos protegidos permiten ejecutar las dos pasadas.
- Un inicializador editable bloquea la aprobación, incluso sin cambios de contenido.

## Do / Don't
No importar módulos locales ni sustituir la protección por una comparación del estado final.

## Tests
Políticas reales en Git temporal, con y sin deriva de una dependencia, por cada perfil.

## Constraints
PARAR y reportar si se requiere cambiar sellos históricos o ejecutar un módulo no protegido.
