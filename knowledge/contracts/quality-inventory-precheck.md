---
type: 'Task Contract'
title: 'Precondición de inventario de calidad'
description: 'Exigir el helper aprobado de inventario antes de emitir recibos de cualquier perfil mixto.'
tags: ['quality', 'review', 'regression']
task: quality-inventory-precheck
intent: 'Exigir el helper aprobado de inventario antes de emitir recibos de cualquier perfil mixto.'
target: scripts/verify_quality.py
signature: 'def approve(root, policy_path, reference, *, require_oracle_reviews=False)'
test_command: 'python -m unittest tests.test_quality_inventory_precheck'
test_runner: python-unittest
test_scope: infrastructure
tests: tests/test_quality_inventory_precheck.py
tests_sha256: '0b91b3b453451b19f89fc78cc719b83b8f9d2b50eb012faac193949ba8e73983'
oracle_files: ['tests/test_quality_inventory_precheck.py', 'tests/test_quality_inventory_protection.py', 'tests/test_quality_inventory_bundles.py', 'tests/test_quality_legacy_inventory.py', 'tests/test_required_product_controls.py', 'tests/test_quality_oracle_reviews.py', 'tests/test_mutation_control_evidence.py', 'tests/test_fixture_preparation.py', 'tests/__init__.py']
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
Completar la [compatibilidad de inventario](quality-legacy-inventory.md) sin permitir mediciones parciales de un perfil no ejecutable.

## Interface
Examinar los contratos activos aprobados antes del primer control o revisión. Conservar el resultado histórico sin inventario y la validación binaria para contratos con inventario.

## Invariants
- El inventario de cualquier entrada exige que scripts/oracle_inventory.py esté protegido. Un helper ausente o solo local no habilita la ejecución de otras entradas.
- Rechazar antes de emitir REQUIRED_CONTROL u ORACLE_REVIEW, incluso si la primera entrada es histórica y válida.
- La ausencia de importación de un paquete editable se verifica con una marca externa, no buscando texto en una salida que el ejecutor puede capturar.

## Examples
- Un control histórico seguido de una revisión con inventario sin helper protegido no publica ningún recibo.
- El mismo paquete protegido sí genera la marca en el control positivo.

## Do / Don't
Usar los contratos del commit aprobado. No resolver el helper desde el checkout ni omitir validaciones de integridad.

## Tests
Probar los dos órdenes de perfil mixto, con y sin helper local, y la ejecución observable mediante un archivo temporal ajeno a la copia de trabajo.

## Constraints
PARAR y reportar si se requiere cambiar un sello previo o aceptar una dependencia sin protección.
