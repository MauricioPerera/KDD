---
type: 'Task Contract'
title: 'Casos nativos de Windows sin omisiones del oráculo'
description: 'Conservar las pruebas POSIX selladas y acreditar las dos comprobaciones equivalentes en Windows.'
tags: ['oracle', 'windows', 'evidence']
task: windows-oracle-variants
intent: 'Ejecutar una comprobación nativa por cada uno de los dos casos POSIX no aplicables en Windows.'
target: scripts/unittest_oracle_runner.py
signature: 'def load_suite(names, root):'
test_command: 'python -m unittest tests.test_windows_oracle_variants tests.test_windows_timing_entry tests.test_windows_quality_filemode'
test_runner: python-unittest
test_scope: infrastructure
tests: tests/test_windows_oracle_variants.py
tests_sha256: 'f33a1ace98d6b3f0341c536fb5b98b897fb01442b92d06ab47db3d3ffbcfb6b3'
oracle_files: ['tests/test_windows_oracle_variants.py', 'tests/test_windows_timing_entry.py', 'tests/test_windows_quality_filemode.py', 'tests/test_ci_timing_diagnostics.py', 'tests/test_ci_timing_workflow.py', 'tests/test_quality_approval_perimeter.py', 'tests/test_verify_quality.py', 'tests/test_quality_required_oracle_evidence.py', 'tests/test_quality_oracle_reviews.py', 'tests/test_mutation_control_evidence.py', 'tests/test_fixture_preparation.py', 'tests/__init__.py', 'scripts/validate_contracts.py', 'scripts/oracle_inventory.py']
touch_only: ['scripts/unittest_oracle_runner.py', 'scripts/oracle_execution.py', 'knowledge/contracts/ci-timing-diagnostics.md', 'knowledge/contracts/quality-approval-perimeter.md', 'knowledge/ci-audit-remediation.md']
budget:
  cyclomatic_max: 12
  nesting_max: 4
  params_max: 5
deps_allowed: ['stdlib', 'git', 'oracle_inventory', 'unittest_oracle_runner']
forbids: ['network', 'skip-allowlist', 'self-approval']
---

## Intent
Resolver las dos incompatibilidades de plataforma sin relajar la [ejecución instrumentada](oracle-execution.md) ni cambiar los sellos existentes.

## Interface

test_command sigue declarando módulos completos en ambos sistemas. El atributo windows_oracle declara un módulo adicional del [inventario aprobado](oracle-inventory.md). Solo las dos parejas cerradas de archivo original, sello, ID y archivo nativo son válidas. La selección se resuelve antes de correr unittest, no a partir de su resultado.

## Invariants
- En Windows, resolver exactamente una prueba POSIX marcada por su decorador y una prueba nativa concreta. Mantener los demás casos en su orden original. No mutar métodos ni decoradores.
- En POSIX ejecutar los casos originales. En Windows exigir evidencia positiva del módulo original, de sus módulos adicionales y del caso nativo con su identidad real.
- Un inventario incompleto, una variante ambigua, una omisión, un fallo o un informe incompleto no acreditan la ejecución. No cambiar el veredicto común del runner.

## Examples
- [Tiempos](ci-timing-diagnostics.md): una junction en la entrada final debe rechazarse por redirección, no solo por no ser un archivo regular.
- [Perímetro](quality-approval-perimeter.md): un índice con modo ejecutable y los mismos bytes en disco debe respetar core.filemode aunque Git oculte el cambio.

## Do / Don't
Usar fixtures locales sin privilegios. No filtrar clases, acreditar el caso POSIX por el nativo, quitar test_runner ni aprobar referencias del candidato.

## Tests
Probar la correspondencia entre IDs descubiertos y ejecutados, los rechazos por inventario o sello incorrecto, evidencia ausente y un SKIP ajeno. Comprobar la CLI de tiempos y ambos valores de core.filemode con Git real.

## Constraints
Mantener la matriz, las dos pasadas y las [aprobaciones independientes](../approval-registry.md). PARAR y reportar si hace falta rotar el runtime o modificar una protección remota.
