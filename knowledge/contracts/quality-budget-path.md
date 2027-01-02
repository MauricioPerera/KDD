---
type: 'Task Contract'
title: 'Ruta exacta de presupuesto en calidad'
description: 'Medir el archivo exacto del control requerido con el ejecutor congelado correspondiente.'
tags: ['quality', 'review', 'regression']
task: quality-budget-path
intent: 'Medir el archivo exacto del control requerido con el ejecutor congelado correspondiente.'
target: scripts/verify_quality.py
signature: 'def _control_run(root, context, entry)'
test_command: 'python -m unittest tests.test_quality_budget_path'
test_runner: python-unittest
test_scope: infrastructure
tests: tests/test_quality_budget_path.py
tests_sha256: '3c3bdf10166ad66e14bb1a0efdc0c5771df153d68baa1ea2b712c6b9eb4e3696'
oracle_files: ['tests/test_quality_budget_path.py', 'tests/test_required_product_controls.py', 'tests/test_quality_oracle_reviews.py', 'tests/test_mutation_control_evidence.py', 'tests/test_fixture_preparation.py', 'tests/__init__.py']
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
Conservar la identidad de la ruta al aplicar los [controles requeridos](quality-required-controls.md) con el [selector de presupuestos](budget-selector.md).

## Interface
El bundle aprobado que admite rutas recibe la ruta relativa completa. El anterior conserva el nombre sin la última extensión.

## Invariants
- Seleccionar un único contrato en ambas pasadas, aunque su nombre ya termine en .md antes de la extensión.
- No reintentar una medición fallida con otro selector ni ignorar la ruta declarada en el recibo.

## Examples
- Con app.md y app.md.md, el control de app.md.md cumple su propio límite, aunque el vecino falle.
- Invertir los límites no puede acreditar el control estricto con la medición del vecino.

## Do / Don't
Respetar la capacidad del ejecutor aprobado, sin importar módulos locales para decidir el selector.

## Tests
Ejecutar el verificador real con dos contratos vecinos, límites opuestos y un ejecutor de interfaz histórica en repositorios temporales.

## Constraints
PARAR y reportar si hace falta cambiar la política, el formato del recibo o los ejecutores congelados existentes.
