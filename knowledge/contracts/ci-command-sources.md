---
type: 'Task Contract'
title: 'Fuentes del comando aprobado en CI'
description: 'Derivar todos los archivos de prueba del comando aprobado sin delegar su alcance en el selector histórico.'
tags: ['ci', 'review', 'regression']
task: ci-command-sources
intent: 'Derivar todos los archivos de prueba del comando aprobado sin delegar su alcance en el selector histórico.'
target: .github/workflows/validate.yml
signature: 'verify_approved_oracle_execution_evidence(runtime, baseline, results)'
test_command: 'python -m unittest tests.test_ci_command_sources'
test_runner: python-unittest
test_scope: infrastructure
tests: tests/test_ci_command_sources.py
tests_sha256: '1dac7fe8ffc707169f5b0d6044cc33f4842c547f940390c7380d450615284d5d'
oracle_files: ['tests/test_ci_command_sources.py', 'tests/test_ci_oracle_runtime.py', 'tests/test_ci_trusted_execution.py', 'tests/test_fixture_preparation.py', 'tests/__init__.py', 'scripts/trusted_ci.py', 'scripts/validate_contracts.py', 'scripts/validate_test_commands.py', 'scripts/oracle_execution.py', 'scripts/oracle_inventory.py', 'scripts/unittest_oracle_runner.py', 'scripts/node_oracle_reporter.mjs', 'scripts/run_test_suite.py', 'scripts/process_tree.py', 'scripts/execution_profile.py']
touch_only: ['.github/workflows/validate.yml']
budget:
  cyclomatic_max: 12
  nesting_max: 4
deps_allowed: ['stdlib', 'git', 'trusted_ci', 'validate_contracts', 'oracle_execution']
forbids: ['network', 'llm', 'candidate-imports', 'self-approval']
---

## Intent
Cerrar omisiones de módulos completos en el [perímetro de evidencia](ci-evidence-perimeter.md) sin convertir los helpers del inventario en pruebas obligatorias.

## Interface
Conservar el paso de validación del informe para cada productor y los dos runners de [ejecución instrumentada](oracle-execution.md).

## Invariants
- Comparar la selección del runtime y las fuentes ejecutadas contra todos los módulos o archivos del comando aprobado, más la variante nativa cuando corresponda.
- Rechazar claves JSON duplicadas antes de interpretar resultados. No degradar a un exit code en contratos gestionados.

## Examples
- Dos módulos declarados y un único archivo con evidencia positiva no bastan, aunque el runtime omita el segundo al seleccionar.
- Una segunda clave exitosa no anula una omisión previa de la misma fuente.

## Do / Don't
No importar código del checkout ni inferir la selección desde la copia de trabajo. Conservar la compatibilidad de contratos anteriores sin runner.

## Tests
Productor instrumentado real, selector histórico sintético, fuentes Node explícitas y un informe ambiguo contra el paso del workflow.

## Constraints
PARAR y reportar si se requiere rotar el runtime o la referencia de aprobación.
