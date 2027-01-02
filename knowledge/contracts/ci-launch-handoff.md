---
type: 'Task Contract'
title: 'Entrega verificable del recibo de CI'
description: 'Publicar un recibo nuevo tras cada verificación y rechazar evidencia inválida por su causa real.'
tags: ['ci', 'review', 'regression']
task: ci-launch-handoff
intent: 'Publicar un recibo nuevo tras cada verificación y rechazar evidencia inválida por su causa real.'
target: .github/workflows/validate.yml
signature: 'publish_verified_launches(temporary, payload)'
test_command: 'python -m unittest tests.test_ci_launch_handoff'
test_runner: python-unittest
test_scope: infrastructure
tests: tests/test_ci_launch_handoff.py
tests_sha256: 'ba556f25e27c7723dd0e1232c67ac74888e71c19c941f638655655bb3e22aea2'
oracle_files: ['tests/test_ci_launch_handoff.py', 'scripts/validate_test_commands.py', 'scripts/unittest_oracle_runner.py', 'tests/test_ci_invocation_receipt.py', 'tests/test_ci_command_sources.py', 'tests/test_ci_oracle_runtime.py', 'tests/test_ci_trusted_execution.py', 'tests/test_fixture_preparation.py', 'tests/__init__.py', 'scripts/trusted_ci.py', 'scripts/validate_contracts.py', 'scripts/oracle_execution.py', 'scripts/oracle_inventory.py', 'scripts/node_oracle_reporter.mjs', 'scripts/run_test_suite.py', 'scripts/process_tree.py', 'scripts/execution_profile.py']
touch_only: ['.github/workflows/validate.yml', 'knowledge/ci-audit-remediation.md']
budget:
  cyclomatic_max: 12
  nesting_max: 4
deps_allowed: ['stdlib', 'git', 'node', 'trusted_ci', 'validate_contracts', 'oracle_execution']
forbids: ['network', 'llm', 'candidate-imports', 'self-approval']
---

## Intent
Evitar que un archivo previo o un error de E/S enmascare la aceptación incorrecta de un [comando gestionado](ci-invocation-receipt.md).

## Interface
Usar el temporal del job y el canal de salidas de Actions. Mantener la ruta privada y la comprobación del SHA-256 entre ambos pasos.

## Invariants
- Dos verificaciones positivas sucesivas publican evidencia nueva completa, sin abrir ni seguir el archivo anterior para escritura.
- Rechazar el informe por el diagnóstico correspondiente antes de publicar un recibo o su referencia. Un fallo incidental no demuestra rechazo del comando.
- Un recibo cambiado y una huella vacía deben fallar en el segundo paso aunque los contadores manipulados coincidan.

## Examples
- Un comando ajeno falla por la comparación con Git, sin depender del resultado de otro intento.
- Un recibo cambiado a cero lanzamientos no sirve con la huella anterior.

## Do / Don't
Preparar los bytes en privado y publicar de forma atómica. No usar el archivo anterior como prueba de la ejecución presente ni escribir resultados en el checkout.

## Tests
Ejecutar ambos pasos reales con su propio archivo de salidas y diagnósticos específicos; retirar el recibo válido antes de las contramuestras.

## Constraints
PARAR y reportar si se requiere cambiar un sello, el pin o las reglas de aprobación existentes.
