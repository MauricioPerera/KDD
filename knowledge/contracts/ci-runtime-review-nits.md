---
type: 'Task Contract'
title: 'Contramuestras de integridad para recibos y salida de CI'
description: 'Atar el recibo al paso verificado y aislar fixtures de la variable de salida del workflow.'
tags: ['ci', 'review', 'regression']
task: ci-runtime-review-nits
intent: 'Atar los recibos de pruebas a su verificación sin heredar una salida ajena.'
target: .github/workflows/validate.yml
signature: 'workflow steps for managed oracle evidence'
test_command: 'python -m unittest tests.test_ci_runtime_review_nits'
test_runner: python-unittest
test_scope: infrastructure
tests: tests/test_ci_runtime_review_nits.py
tests_sha256: '0214ad0706a1cb28ee7803207d217c352d3d0d2024d814c50c7e2ff7ca9e1057'
oracle_files: ['tests/test_ci_runtime_review_nits.py', 'tests/test_ci_oracle_runtime.py', 'tests/test_ci_trusted_execution.py', 'tests/test_fixture_preparation.py', 'tests/__init__.py', 'scripts/trusted_ci.py', 'scripts/validate_contracts.py', 'scripts/validate_test_commands.py', 'scripts/oracle_execution.py', 'scripts/oracle_inventory.py', 'scripts/unittest_oracle_runner.py', 'scripts/node_oracle_reporter.mjs', 'scripts/run_test_suite.py', 'scripts/process_tree.py', 'scripts/execution_profile.py']
touch_only: ['.github/workflows/validate.yml']
budget:
  cyclomatic_max: 12
  nesting_max: 4
deps_allowed: ['stdlib', 'git', 'node', 'trusted_ci', 'validate_contracts', 'oracle_execution']
forbids: ['network', 'llm', 'self-approval']
---

## Intent
Cerrar observaciones menores de revisión sobre el traspaso de recibos CI y los fixtures ejecutados bajo GitHub Actions.

## Interface
El paso que valida el reporte publica una huella no vacía; el paso posterior consume esa huella. Los tests heredan el mismo entorno, por lo que GITHUB_OUTPUT debe desactivarse para comandos que corren dentro del loop del contrato.

## Invariants
- El segundo paso referencia el output SHA-256 del paso verificador activo, no un identificador de paso sin declarar.
- El runner rechaza una fuente adicional aunque los contadores de pruebas del recibo también se aumenten para parecer coherentes.
- Los tests de test_command no escriben en el archivo de outputs del host ni afectan los outputs de Actions.

## Examples
- Una fuente no inventariada agregada a un recibo coherente falla por la discrepancia de fuentes.
- Un paso del loop con GITHUB_OUTPUT: '' no hereda el path del job.

## Do / Don't
Leer la configuración YAML del workflow activo y verificar cada origen por sí mismo. No inferir la conexión desde texto que no sea el paso realmente ejecutado.

## Tests
Probar el mapping YAML, agregar una fuente adicional al recibo sintético y exigir la variable vacía en el paso del loop.

## Constraints
PARAR y reportar si se necesita reemplazar el mecanismo de recibos, eliminar verificaciones de origen o alterar los sellos protegidos.
