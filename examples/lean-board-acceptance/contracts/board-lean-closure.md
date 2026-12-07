---
type: 'Task Contract'
title: 'Comprobación en Lean del cierre con aceptación de Board'
description: 'Verificar la identidad del cierre y las dos pasadas por obligación en el recibo publicado.'
tags: ['lean', 'board', 'acceptance']
task: board-lean-closure
intent: 'Cotejar un cierre real de Board con su regla formal de aceptación.'
target: examples/lean-board-acceptance/Closure.lean
language: lean
signature: 'def checkClose (expected : Expected) (receipt : Option Receipt) : Bool'
test_command: 'node --test examples/lean-board-acceptance/closure.test.mjs'
test_runner: node-test
test_scope: infrastructure
test_timeout: 300
tests: examples/lean-board-acceptance/closure.test.mjs
tests_sha256: '3c0bc989cc11bf3e3e570d57e67bb3feead2011f8c269b5b586f70a12f90955d'
oracle_files: ['examples/lean-board-acceptance/closure.test.mjs', 'examples/lean-board-acceptance/Spec.lean', 'examples/lean-board-acceptance/Check.lean', 'examples/lean-board-acceptance/Proofs.lean', 'examples/lean-board-acceptance/lean-toolchain', 'tests/fixtures/board_finish_acceptance.py', 'tests/test_generated_task_evidence.py', 'tests/test_fixture_preparation.py', 'tests/__init__.py', 'scripts/trusted_ci.py', 'tools/kdd-board/tests/project-fixture.ts', 'tools/kdd-board/package.json', 'tools/kdd-board/package-lock.json']
touch_only: ['examples/lean-board-acceptance/Closure.lean', 'examples/lean-board-acceptance/README.md']
budget:
  cyclomatic_max: 5
  nesting_max: 2
  lines_max: 35
  params_max: 2
deps_allowed: ['lean', 'node', 'python', 'git']
forbids: ['network-outside-board-loopback', 'sorry', 'custom-proof-axioms', 'automatic-baseline-approval']
---

## Intent

Revisar el [cierre por aceptación](../../../knowledge/contracts/task-finish-acceptance.md) desde la [ruta de Board](../../../knowledge/contracts/board-finish-acceptance.md) en una tarea que declare una política aprobada.

## Interface

Las estructuras y el predicado ClosedUnderPolicy se fijan en [Spec.lean](../Spec.lean). checkClose devuelve el veredicto de ese predicado para Expected y Option Receipt. La demostración checkClose_correct establece la equivalencia para toda entrada de esos tipos. El oráculo Lean comprueba la firma de la demostración y coteja sus axiomas transitivos con la lista estándar autorizada.

## Invariants

- El SHA del pedido y el baseline de la tarea se fijan antes de iniciar Board. El modelo coteja esos valores y la huella de la política aprobada con el recibo. El cierre tiene un único padre y ese padre es el SHA probado.
- Cada obligación ejecutable de la política consta exactamente una vez. Sus dos pasadas, numeradas 1 y 2, acreditan conteo positivo e idéntico, el mismo hash del inventario y hashes de salida válidos.
- El cotejo en vivo obtiene la política de su objeto Git aprobado y el recibo de su commit de cierre. Comprueba la huella que expone Board y el SHA observado por los oráculos del proyecto. Los datos capturados alimentan el mismo predicado usado en la demostración.
- Una solicitud obsoleta o un fallo de aceptación dejan la tarea en curso. Se comprueba el estado antes de liberar el oráculo y después del fallo. El reintento correcto produce un solo cierre.

## Examples

- Con la matriz completa y el commit probado como único padre, Board muestra done y Lean acepta el recibo.
- Con un SHA distinto, una obligación omitida o una segunda pasada con otro inventario, Lean rechaza el recibo. La ruta de evidencia de Board acepta el recibo reordenado con su nueva huella y rechaza la variante que carece de la segunda pasada de budget.

## Do / Don't

Ejecutar con el Lean fijado por [lean-toolchain](../lean-toolchain), desde un directorio temporal. Leer archivos reales de la instancia local de Board y del repositorio Git de prueba.

## Tests

Ejecutar la comprobación formal y el cotejo HTTP con el comando declarado. El cotejo usa la misma ejecución de Board para la solicitud obsoleta, el fallo real y el reintento. Usar copias del recibo real para contramuestras aisladas. Repetir ambas pruebas en Ubuntu y Windows, cotejando el mismo inventario de casos.

## Constraints

El piloto se ejecuta por petición explícita desde el directorio examples. La equivalencia formal abarca los datos de cierre declarados. La prueba HTTP cubre los escenarios y el fixture descritos. Los presupuestos Lean del frontmatter son declarativos. PARAR y reportar si falta el ejecutable fijado o se necesita cambiar el cierre de producción.
