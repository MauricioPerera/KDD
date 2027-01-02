---
type: 'Task Contract'
title: 'No degradar ejemplos de scans omitidos a fallos'
description: 'Mantener SKIP para scans de ejemplo opcionales cuando el validador fue omitido, sin ocultar fallos reales.'
tags: ['kdd', 'ci', 'evidence', 'regression']
task: optional-evidence-summary
intent: 'Evitar que evidencia de ejemplo opcional bloquee CI como si el validador hubiera fallado.'
target: scripts/optional_evidence.py
signature: 'def _example_scan_status(data, required, status):'
test_command: 'python -m unittest tests/test_optional_evidence_summary.py'
test_runner: python-unittest
test_scope: infrastructure
tests: tests/test_optional_evidence_summary.py
tests_sha256: 'fbb9888d5ccd4e7edcad957b04174db50772c71247f00b4d9541f541125ad922'
oracle_files: ['tests/test_optional_evidence_summary.py', 'tests/__init__.py']
touch_only: ['scripts/optional_evidence.py']
budget:
  cyclomatic_max: 12
  nesting_max: 4
  lines_max: 180
  params_max: 4
deps_allowed: ['stdlib']
forbids: ['network', 'llm', 'misrepresenting skipped evidence']
---

## Intent

Los informes de ejemplo no acreditan scans del proyecto. Si el validador de una capa opcional se omite, el resumen debe informar SKIP, no FAIL.

## Interface

The helper receives parsed scan data, whether the layer is required, and the validator status tuple; it returns the final status and reason tuple.

## Tests

Run `python -m unittest tests/test_optional_evidence_summary.py`. The regression covers optional skipped, required skipped, and an actual validator failure.

## Invariants

- Un scanId con prefijo example_ no cuenta como evidencia real.
- Si el validador opcional fue omitido, un scan de ejemplo permanece SKIP.
- Las capas requeridas y los fallos reales del validador siguen siendo FAIL.

## Examples

- Scan de ejemplo, capa opcional y validador skipped: SKIP.
- Scan de ejemplo, capa requerida y validador skipped: FAIL.
- Scan de ejemplo, validador failure: FAIL.

## Do / Don't

Distinguir que el validador no se ejecutó de que el validador falló. No convertir un fallo real en omisión.

## Constraints

PARAR y reportar si la corrección requiere tratar scans de ejemplo como evidencia del proyecto o degradar un fallo real a SKIP.
