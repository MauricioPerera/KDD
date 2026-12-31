---
type: 'Task Contract'
title: 'Evidencia del ejecutor aprobado en CI'
description: 'Rechazar un runtime desactualizado que solo conserva el exit code de oráculos gestionados.'
tags: ['ci', 'oracle', 'regression']
task: ci-oracle-runtime
intent: 'Exigir evidencia del ejecutor declarado en el baseline independiente y corregir sus invocaciones.'
target: .github/workflows/validate.yml
language: yaml
signature: 'verify_approved_oracle_execution_evidence(runtime, baseline, results)'
test_command: 'python -m unittest tests.test_ci_oracle_runtime'
test_runner: python-unittest
test_scope: infrastructure
tests: tests/test_ci_oracle_runtime.py
tests_sha256: '225f93cdbb25fb51c2cea19f4dac035ca0c9ed17241b6d274660dcb8e77d6792'
oracle_files: ['tests/test_ci_oracle_runtime.py', 'tests/test_ci_trusted_execution.py', 'tests/test_fixture_preparation.py', 'tests/__init__.py', 'scripts/trusted_ci.py', 'scripts/validate_contracts.py', 'scripts/validate_test_commands.py', 'scripts/oracle_execution.py', 'scripts/oracle_inventory.py', 'scripts/unittest_oracle_runner.py', 'scripts/node_oracle_reporter.mjs', 'scripts/run_test_suite.py', 'scripts/process_tree.py', 'scripts/execution_profile.py']
touch_only: ['.github/workflows/validate.yml', 'knowledge/ci-audit-remediation.md', 'knowledge/contracts/ci-module-order.md', 'knowledge/contracts/postinit-fixture-config.md', 'knowledge/contracts/postinit-git-read-semantics.md', 'knowledge/contracts/postinit-initialized-profile-copy.md', 'knowledge/contracts/postinit-module-order.md', 'knowledge/contracts/postinit-windows-concurrency.md', 'knowledge/contracts/task-fixture-snapshot-read.md', 'knowledge/contracts/task-perimeter-merge-read.md', 'knowledge/contracts/task-perimeter-stage-batch.md', 'knowledge/contracts/task-root-identity.md', 'knowledge/contracts/validation-native-git-path.md']
budget:
  cyclomatic_max: 12
  nesting_max: 4
deps_allowed: ['stdlib', 'git', 'trusted_ci', 'validate_contracts', 'oracle_execution']
forbids: ['network', 'llm', 'candidate-imports', 'self-approval']
---

## Intent
Aplicar la [ejecución instrumentada](oracle-execution.md) incluso cuando el [runtime confiable](ci-trusted-execution.md) sea anterior a esa garantía.

## Interface
Comprobar el reporte de commands en cada productor de contratos. El baseline y el runtime provienen de referencias aprobadas independientes.

## Invariants
- Exigir un reporte único, una fila por contrato y el comando aprobado; no usar stdout ni el checkout para decidir los requisitos.
- Verificar el runner y el recuento positivo de todos los archivos seleccionados, sin omisiones. Mantener la semántica histórica de contratos sin runner.
- Completar los inventarios y seleccionar módulos enteros sin permitir filtros de casos. No editar pruebas selladas ni sus hashes.

## Examples
- Un contrato gestionado y una fila histórica exit 0 sin instrumentación bloquean la entrega.
- Un reporte coherente de un contrato sin runner conserva su alcance histórico.

## Do / Don't
Usar el bundle externo y Python aislado. No fijar el runtime al candidato ni modificar permisos o variables remotas.

## Tests
Git temporal, lanzador de CI y paso YAML reales. Probar el diagnóstico ante un SHA distinto, filas ausentes o duplicadas, archivos omitidos y recuentos incoherentes.

## Constraints
PARAR y reportar si se requiere sustituir la aprobación independiente del baseline, del workflow o del ejecutor.
