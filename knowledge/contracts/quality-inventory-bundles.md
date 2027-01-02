---
type: 'Task Contract'
title: 'Inventario aprobado para los controles de calidad'
description: 'Cargar el inventario de oráculos desde el commit aprobado en ambos ejecutores aislados.'
tags: ['quality', 'inventory', 'regression']
task: quality-inventory-bundles
intent: 'Validar contratos con oracle_files sin recurrir a módulos del candidato.'
target: scripts/verify_quality.py
signature: 'def approve(root, policy_path, reference, *, require_oracle_reviews=False)'
test_command: 'python -m unittest tests.test_quality_inventory_bundles'
test_runner: python-unittest
test_scope: infrastructure
tests: tests/test_quality_inventory_bundles.py
tests_sha256: '9fc841495c62fcc678cd1b75c23970fbfa4202e0b96d7dd680525554fa00941c'
oracle_files: ['tests/test_quality_inventory_bundles.py', 'tests/test_required_product_controls.py', 'tests/test_quality_oracle_reviews.py', 'tests/test_mutation_control_evidence.py', 'tests/test_fixture_preparation.py', 'tests/__init__.py']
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
Las [revisiones de oráculos](quality-oracle-reviews.md) y los [controles requeridos](quality-required-controls.md) deben poder validar el inventario protegido.

## Interface
Conservar approve, las políticas sin inventario y el paquete histórico de Task v1.

## Invariants
Extraer el módulo de inventario solo si figura en protected y es un archivo regular del commit aprobado. Incluir su identidad en el recibo de medición. Un archivo local no sustituye al protegido.

## Examples
- Contrato con inventario y helper protegido: dos pasadas con medición y revisión.
- Mismo contrato sin helper protegido: rechazo antes de ejecutar los checks ordinarios.

## Do / Don't
No importar desde el candidato ni exigir el módulo a contratos históricos sin inventario.

## Tests
Repositorio Git temporal, política congelada y CLI de aprobación real.

## Constraints
PARAR y reportar si hace falta modificar un oráculo anterior o ampliar los límites existentes.
