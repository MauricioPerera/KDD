---
type: 'Task Contract'
title: 'Condicionar el reporte de duración al runner de comandos'
description: 'No exigir un reporte de init cuando el step que lo genera fue omitido antes de ejecutarse.'
tags: ['ci', 'workflow', 'regression']
task: ci-init-command-timing
intent: 'Evitar un fallo secundario de INIT_TIMING si el runner de comandos fue omitido por un gate previo.'
target: .github/workflows/validate.yml
language: yaml
signature: 'report-init-command-duration(contract_command_step.outcome)'
test_command: 'python -m unittest tests/test_ci_init_command_timing.py'
test_runner: python-unittest
test_scope: infrastructure
test_timeout: 60
tests: tests/test_ci_init_command_timing.py
tests_sha256: '4832ce91c25e9a7e9d94f31e5f45f81fdcc793505e3c22de2c983863a405fb4b'
oracle_files: ['tests/test_ci_init_command_timing.py', 'tests/__init__.py']
touch_only: ['.github/workflows/validate.yml']
budget:
  cyclomatic_max: 8
  nesting_max: 3
deps_allowed: ['stdlib']
forbids: ['network', 'llm', 'suppressing a report after tests run']
---

## Intent

El step Report init command duration necesita el recibo creado por Run each contract's test_command. Si ese runner se omite por un fallo previo, el reporte no debe producir un segundo fallo INIT_TIMING.

## Interface

The workflow links the command-test step outcome to the init-duration report step using a stable step id.

## Tests

Run `python -m unittest tests/test_ci_init_command_timing.py`. The regression verifies that the duration step remains guarded by always() but is skipped when its producer is skipped.

## Invariants

- El step del runner tiene un id estable.
- El reporte conserva always() para ejecutarse cuando el runner sí comenzó, incluso si reportó fallos.
- El reporte se omite únicamente cuando el runner quedó skipped; no se oculta un resultado fallido del runner.

## Examples

- Runner skipped: el paso de duración queda skipped, sin buscar un recibo inexistente.
- Runner failure con recibo: el paso de duración valida y resume ese recibo.

## Do / Don't

Vincular el gate de telemetría al resultado del paso productor. No exigir que exista un recibo si ese productor fue omitido.

## Constraints

PARAR y reportar si la corrección requiere suprimir errores de un runner que sí se ejecutó o alterar la matriz de CI.
