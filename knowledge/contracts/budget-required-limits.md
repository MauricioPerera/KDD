---
type: 'Task Contract'
title: 'Cobertura de límites explícitos'
description: 'Rechazar una selección ajena o una medición obligatoria sin límites efectivos.'
tags: ['budget', 'review', 'regression']
task: budget-required-limits
intent: 'Rechazar una selección ajena o una medición obligatoria sin límites efectivos.'
target: scripts/validate_budgets.py
signature: 'def measure_required(contracts_dir, repo_root, contract_name=None)'
test_command: 'python -m unittest tests.test_budget_required_limits'
test_runner: python-unittest
test_scope: infrastructure
tests: tests/test_budget_required_limits.py
tests_sha256: '9f77193907174b153d9bb61033d4f05d09f109a1531ab7db6533f29ac2b983a9'
oracle_files: ['tests/test_budget_required_limits.py', 'tests/test_budget_selector.py', 'tests/test_mutation_control_evidence.py', 'tests/__init__.py', 'knowledge/contracts/validate-specs.md']
touch_only: ['scripts/validate_budgets.py']
budget:
  cyclomatic_max: 16
  nesting_max: 5
  lines_max: 180
  params_max: 3
deps_allowed: ['stdlib', 'validate_contracts']
forbids: ['network', 'llm', 'relaxed-budgets']
---

## Intent
Preservar la ruta del [selector de presupuestos](budget-selector.md) antes de normalizarla y exigir [cobertura efectiva](required-budget-coverage.md).

## Interface
Conservar --contract, --required y el JSON de measure_required.

## Invariants
- Un separador explícito identifica una ruta relativa al repositorio, no un nombre corto.
- La cobertura requerida sin ninguna métrica declarada falla antes de informar funciones medidas.

## Examples
- Desde la raíz, ./knowledge/contracts/app.md selecciona el mismo contrato que el nombre app.
- ./app.md no nombra knowledge/contracts/app.md. Un bloque con solo comentarios se rechaza.

## Do / Don't
Aceptar nombres cortos y rutas explícitas correctas. No relajar límites ni confundir el diagnóstico histórico con el perfil estricto.

## Tests
CLI y perfil estricto con rutas de ambos sistemas, nombres válidos y bloque de límites vacío.

## Constraints
PARAR y reportar si se requiere relajar una métrica o ignorar la cobertura.
