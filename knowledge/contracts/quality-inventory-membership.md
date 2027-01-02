---
type: 'Task Contract'
title: 'Membresía de inventario en perfiles mixtos de calidad'
description: 'Validar todos los inventarios activos antes de emitir cualquier recibo del perfil.'
tags: ['quality', 'review', 'regression']
task: quality-inventory-membership
intent: 'Validar todos los inventarios activos antes de emitir recibos de calidad.'
target: scripts/verify_quality.py
signature: 'def approve(root, policy_path, reference, *, require_oracle_reviews=False)'
test_command: 'python -m unittest tests.test_quality_inventory_membership'
test_runner: python-unittest
test_scope: infrastructure
tests: tests/test_quality_inventory_membership.py
tests_sha256: '62ca83c58772495e0dc9d355c4ab13113a89cf18c8630eb96a1f351c5ac569c8'
oracle_files: ['tests/test_quality_inventory_membership.py', 'tests/test_quality_inventory_precheck.py', 'tests/test_quality_inventory_protection.py', 'tests/test_quality_inventory_bundles.py', 'tests/test_quality_legacy_inventory.py', 'tests/test_required_product_controls.py', 'tests/test_quality_oracle_reviews.py', 'tests/test_mutation_control_evidence.py', 'tests/test_fixture_preparation.py', 'tests/__init__.py']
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
Evitar que un perfil mixto emita una medición histórica positiva antes de descubrir que otra entrada no satisface la política de inventario protegido.

## Interface
Inspeccionar todas las entradas seleccionadas de los perfiles de controles y revisiones, antes de ejecutar la primera.

## Invariants
- Si cualquier contrato activo declara oracle_files, verificar la política completa antes de emitir recibos o crear archivos de controles.
- Un control histórico válido no puede ocultar un inventario no protegido que aparece después en otro perfil.
- Los perfiles históricos sin inventario y los perfiles con helper binario protegido conservan su comportamiento válido.

## Examples
- Control histórico seguido de revisión con inventario parcialmente editable: rechazo sin recibos de control ni revisión.
- Inventario completamente protegido: la suite normal emite sus recibos.

## Do / Don't
Validar el conjunto completo antes de iterar y ejecutar. No producir un PASS parcial y luego rechazar el mismo paquete.

## Tests
El oráculo construye un perfil mixto con control histórico y revisión inventariada cuya ruta de paquete no está protegida.

## Constraints
PARAR y reportar si se necesita cambiar un sello anterior, ampliar archivos protegidos o relajar la política de inventario.
