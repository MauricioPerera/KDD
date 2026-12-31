---
type: 'Task Contract'
title: 'Inventario opcional de perfiles históricos'
description: 'Exigir soporte binario solo para contratos de calidad aprobados que declaran inventario.'
tags: ['quality', 'review', 'regression']
task: quality-legacy-inventory
intent: 'Exigir soporte binario solo para contratos de calidad aprobados que declaran inventario.'
target: scripts/verify_quality.py
signature: 'def approve(root, policy_path, reference, *, require_oracle_reviews=False)'
test_command: 'python -m unittest tests.test_quality_legacy_inventory'
test_runner: python-unittest
test_scope: infrastructure
tests: tests/test_quality_legacy_inventory.py
tests_sha256: 'cea5d99aca35abfabff75b81c7078374d26115b8dc8910d17a6647dd73f0022a'
oracle_files: ['tests/test_quality_legacy_inventory.py', 'tests/test_required_product_controls.py', 'tests/test_quality_oracle_reviews.py', 'tests/test_mutation_control_evidence.py', 'tests/test_fixture_preparation.py', 'tests/__init__.py']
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
Conservar la compatibilidad histórica sin debilitar la [integridad binaria](quality-binary-oracles.md).

## Interface
Antes de cargar el helper, usar el parser aprobado y las versiones aprobadas de los contratos de oracle_reviews y required_controls. No cambiar los [paquetes aislados](quality-inventory-bundles.md) ni la verificación de tareas.

## Invariants
- Proteger un helper histórico no obliga a importarlo si ningún contrato de esos perfiles declara oracle_files. Ignorar menciones en el cuerpo y contratos no solicitados.
- Un inventario en cualquier entrada mantiene obligatoria la capacidad de comprobar atributos binarios antes de los controles. No permitir un fallback al checkout.

## Examples
- Un control histórico con un helper protegido que solo conoce inventory_paths se verifica dos veces.
- Un contrato con inventario junto a otro histórico requiere el helper completo, aunque no sea la primera entrada de la política.

## Do / Don't
Leer los metadatos con el módulo congelado. No deducir la presencia de inventario por búsqueda textual ni por la mera existencia del helper.

## Tests
Pruebas con Git real, dos pasadas de cada perfil histórico y políticas mixtas sin soporte binario.

## Constraints
PARAR y reportar si se requiere relajar el perímetro del inventario, los límites o un sello existente.
