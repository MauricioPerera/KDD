---
type: 'Task Contract'
title: 'Selección exacta de presupuestos'
description: 'Medir la tarea elegida por nombre o ruta y bloquear aprobaciones sin cobertura.'
tags: ['budget', 'validation', 'regression']
task: budget-selector
intent: 'Exigir medición positiva del contrato seleccionado en el perfil estricto.'
target: scripts/validate_budgets.py
signature: 'def measure_required(contracts_dir, repo_root, contract_name=None)'
test_command: 'python -m unittest tests.test_budget_selector'
test_runner: python-unittest
test_scope: infrastructure
tests: tests/test_budget_selector.py
tests_sha256: 'bf20b31a7f2da896dca54f704d7c14541a91ac5229344edbc66c5e578bb1fdea'
oracle_files: ['tests/test_budget_selector.py', 'tests/test_mutation_control_evidence.py', 'tests/__init__.py', 'knowledge/contracts/validate-specs.md']
touch_only: ['scripts/validate_budgets.py', 'scripts/run_profile.py', 'scripts/validate_specs.py', 'knowledge/adoption-profiles.md']
budget:
  cyclomatic_max: 16
  nesting_max: 5
  lines_max: 180
  params_max: 3
deps_allowed: ['stdlib', 'validate_contracts']
forbids: ['network', 'llm', 'relaxed-budgets']
---

## Intent
Aplicar la [cobertura requerida](required-budget-coverage.md) al selector de [perfiles](run-profile.md).

## Interface
Admitir el nombre, el archivo o su ruta en el directorio de contratos. Mantener el diagnóstico global.

## Invariants
No descartar el directorio de una ruta ajena. El perfil estricto requiere funciones medidas. Conservar métricas y límites de [validate-specs](validate-specs.md).

## Examples
- app y knowledge/contracts/app.md identifican la misma tarea.
- other/app.md no selecciona knowledge/contracts/app.md.

## Do / Don't
Compartir el selector. No interpretar un valor vacío como selección global.

## Tests
CLI del perfil, recibo, exceso controlado y presupuesto real del validador de specs.

## Constraints
PARAR y reportar si se requiere relajar un límite o un sello.
