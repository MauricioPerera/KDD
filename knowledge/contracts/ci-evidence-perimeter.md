---
type: 'Task Contract'
title: 'Perímetro de evidencia en CI'
description: 'Exigir fuentes exactas de evidencia y Git externo al verificar los contratos aprobados.'
tags: ['ci', 'review', 'regression']
task: ci-evidence-perimeter
intent: 'Exigir fuentes exactas de evidencia y Git externo al verificar los contratos aprobados.'
target: .github/workflows/validate.yml
signature: 'verify_approved_oracle_execution_evidence(runtime, baseline, results)'
test_command: 'python -m unittest tests.test_ci_evidence_perimeter'
test_runner: python-unittest
test_scope: infrastructure
tests: tests/test_ci_evidence_perimeter.py
tests_sha256: '76f0110e492efa7689e78044b11807918e615815fce022a3940610674b71b5d1'
oracle_files: ['tests/test_ci_evidence_perimeter.py', 'tests/test_ci_oracle_runtime.py', 'tests/test_ci_trusted_execution.py', 'tests/test_fixture_preparation.py', 'tests/__init__.py', 'scripts/trusted_ci.py', 'scripts/validate_contracts.py', 'scripts/validate_test_commands.py', 'scripts/oracle_execution.py', 'scripts/oracle_inventory.py', 'scripts/unittest_oracle_runner.py', 'scripts/node_oracle_reporter.mjs', 'scripts/run_test_suite.py', 'scripts/process_tree.py', 'scripts/execution_profile.py']
touch_only: ['.github/workflows/validate.yml', 'knowledge/ci-audit-remediation.md']
budget:
  cyclomatic_max: 12
  nesting_max: 4
deps_allowed: ['stdlib', 'git', 'trusted_ci', 'validate_contracts', 'oracle_execution']
forbids: ['network', 'llm', 'candidate-imports', 'self-approval']
---

## Intent
Independizar el [control de evidencia](ci-oracle-runtime.md) de omisiones de un selector histórico, incluidas las [variantes Windows](windows-oracle-variants.md).

## Interface
Mantener el paso de productores de contratos, el directorio externo de informes y las dos referencias administradas.

## Invariants
- Leer el baseline mediante Git instalado, con ejecutable absoluto y directorio de trabajo fuera del candidato.
- Exigir fuentes exactas, todas exitosas, positivas y sin omisiones. Un selector histórico no puede eliminar la fuente Windows exigida por el contrato aprobado.

## Examples
- El productor real de --report-dir emite una ruta exclusiva por invocación.
- Un caso omitido en una fuente adicional invalida el informe.

## Do / Don't
No admitir Git del candidato ni basarse en su frontmatter. No presentar un nombre aleatorio como prueba de procedencia.

## Tests
Paso YAML real, selección histórica sintética, señuelo local de Git, informes extra y dos producciones reales.

## Constraints
PARAR y reportar si hace falta aprobar o rotar alguna referencia externa.
