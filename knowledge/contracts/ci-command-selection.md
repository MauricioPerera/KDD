---
type: 'Task Contract'
title: 'Selección íntegra de argumentos en CI'
description: 'Exigir la invocación completa y tipos exactos en los recibos del ejecutor aprobado.'
tags: ['ci', 'review', 'regression']
task: ci-command-selection
intent: 'Exigir la invocación completa y tipos exactos en los recibos del ejecutor aprobado.'
target: .github/workflows/validate.yml
signature: 'verify_approved_oracle_execution_evidence(runtime, baseline, results)'
test_command: 'python -m unittest tests.test_ci_command_selection'
test_runner: python-unittest
test_scope: infrastructure
tests: tests/test_ci_command_selection.py
tests_sha256: '0759f99e9d3acb8745ac1faaa8c7adbef688c92794130e863a734049f5edb1de'
oracle_files: ['tests/test_ci_command_selection.py', 'tests/test_ci_command_sources.py', 'tests/test_ci_oracle_runtime.py', 'tests/test_ci_trusted_execution.py', 'tests/test_fixture_preparation.py', 'tests/__init__.py', 'scripts/trusted_ci.py', 'scripts/validate_contracts.py', 'scripts/validate_test_commands.py', 'scripts/oracle_execution.py', 'scripts/oracle_inventory.py', 'scripts/unittest_oracle_runner.py', 'scripts/node_oracle_reporter.mjs', 'scripts/run_test_suite.py', 'scripts/process_tree.py', 'scripts/execution_profile.py']
touch_only: ['.github/workflows/validate.yml']
budget:
  cyclomatic_max: 12
  nesting_max: 4
deps_allowed: ['stdlib', 'git', 'trusted_ci', 'validate_contracts', 'oracle_execution']
forbids: ['network', 'llm', 'candidate-imports', 'self-approval']
---

## Intent
Comprobar los argumentos de ejecución además de las [fuentes del comando aprobado](ci-command-sources.md).

## Interface
El paso de evidencia mantiene la compatibilidad de contratos históricos. Para los gestionados exige el runner, la lista ordenada de argumentos y los archivos derivados del contrato en Git.

## Invariants
- Solo se permite el prefijo de [variante nativa](windows-oracle-variants.md) previsto en Windows. Ningún filtro de clase o método puede reducir el comando.
- Versión, cantidad de contratos y código de salida deben ser enteros JSON, nunca booleanos ni números de punto flotante.

## Examples
- Dos archivos con pruebas exitosas no bastan si uno se ejecutó con un filtro de clase no declarado.
- false no acredita una salida 0; true no acredita la versión 1.

## Do / Don't
Derivar la selección independientemente del selector del runtime. No inferir la invocación a partir del total de pruebas.

## Tests
Ejecutar el productor con dos módulos y con una selección parcial sobre las mismas fuentes. Contrastar el verificador real con recibos de tipos alterados.

## Constraints
PARAR y reportar si la corrección requiere cambiar un pin, una protección o los comandos aprobados.
