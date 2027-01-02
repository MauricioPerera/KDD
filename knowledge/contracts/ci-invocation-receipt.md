---
type: 'Task Contract'
title: 'Recibo de la invocación efectiva en CI'
description: 'Cotejar los argumentos lanzados por cada ejecutor gestionado con la selección aprobada.'
tags: ['ci', 'review', 'regression']
task: ci-invocation-receipt
intent: 'Cotejar los argumentos lanzados por cada ejecutor gestionado con la selección aprobada.'
target: .github/workflows/validate.yml
signature: 'verify_instrumented_oracle_launches(bundle, launches)'
test_command: 'python -m unittest tests.test_ci_invocation_receipt'
test_runner: python-unittest
test_scope: infrastructure
tests: tests/test_ci_invocation_receipt.py
tests_sha256: '800ddba45026de4ae579de52e21a36bf3fd21df28411967a144da282bfca4f89'
oracle_files: ['tests/test_ci_invocation_receipt.py', 'tests/test_ci_command_sources.py', 'tests/test_ci_oracle_runtime.py', 'tests/test_ci_trusted_execution.py', 'tests/test_fixture_preparation.py', 'tests/__init__.py', 'scripts/trusted_ci.py', 'scripts/validate_contracts.py', 'scripts/oracle_execution.py', 'scripts/oracle_inventory.py', 'scripts/node_oracle_reporter.mjs', 'scripts/run_test_suite.py', 'scripts/process_tree.py', 'scripts/execution_profile.py']
touch_only: ['.github/workflows/validate.yml', 'scripts/validate_test_commands.py', 'scripts/unittest_oracle_runner.py', 'knowledge/ci-audit-remediation.md']
budget:
  cyclomatic_max: 12
  nesting_max: 4
deps_allowed: ['stdlib', 'git', 'node', 'trusted_ci', 'validate_contracts', 'oracle_execution']
forbids: ['network', 'llm', 'candidate-imports', 'self-approval']
---

## Intent
Cerrar la brecha entre la [selección del contrato](ci-command-selection.md) y la ejecución del proceso sin confiar en los archivos del candidato.

## Interface
El productor conserva el vector instrumented_argv de la ejecución. El recorder de unittest informa además la selección que recibió, incluida la [variante de Windows](windows-oracle-variants.md). Los dos pasos obligatorios de CI verifican la evidencia y el lanzamiento, respectivamente, sobre el mismo informe.

## Invariants
- Comparar los argumentos recibidos por unittest con la lista completa y ordenada derivada del contrato aprobado, no solo con los nombres de archivo.
- Exigir el intérprete, los indicadores de instrumentación y todos los argumentos de Python y Node. Un recibo parcial, ajeno o ausente no acredita una ejecución gestionada.
- Conservar el modo histórico sin runner y los recibos portables de casos. Mantener las rutas de ejecución en el temporal privado del job, fuera de los artefactos públicos.

## Examples
- Un productor que agrega un filtro de clase después de seleccionar dos módulos debe fallar aun si ambos archivos tienen casos exitosos.
- Dos archivos de Node con resultados positivos no justifican una opción de filtrado adicional ni cambiar el orden dispuesto.

## Do / Don't
Usar el [paquete confiable](../ci-audit-remediation.md) y el registro del proceso real. No reconstruir los argumentos observados desde el comando planeado.

## Tests
Ejecutar los dos pasos YAML con repositorios temporales reales, el selector intacto y un constructor de argumentos alterado, además de controles positivos y negativos de ambos runners.

## Constraints
PARAR y reportar si hace falta modificar sellos previos, un pin o la política de aprobación.
