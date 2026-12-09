---
type: 'Task Contract'
title: 'Catalogo publico de recibos para el complemento KDD'
description: 'Proyectar evidencia versionada de TASK-006 con identidad y alcance comprobables.'
tags: ['plugin', 'mcp', 'evidence']
task: plugin-public-receipt-catalog
intent: 'Consultar la evidencia publica del cierre de TASK-006 sobre el commit exacto.'
target: examples/plugin-remote-mcp/catalog.py
signature: 'load_catalog(bundle_root: Path) -> dict'
test_command: 'python -m unittest tests.test_plugin_public_receipt_catalog'
test_runner: python-unittest
test_timeout: 30
budget:
  cyclomatic_max: 12
  nesting_max: 4
tests: tests/test_plugin_public_receipt_catalog.py
tests_sha256: 'c237a5e52631700e1742d11bb2c30512d80df241bab4e04557ce0e88722fb4c9'
oracle_files: ['tests/test_plugin_public_receipt_catalog.py', 'tests/__init__.py', 'docs/reports/task-006-board-recovery/.gitattributes', 'docs/reports/task-006-board-recovery/ubuntu-receipt.json', 'docs/reports/task-006-board-recovery/windows-receipt.json']
touch_only: ['examples/plugin-remote-mcp/catalog.py']
deps_allowed: ['stdlib']
forbids: ['network', 'subprocess', 'llm']
---

## Intent

Proporcionar una ficha de contrato y evidencia historica para el piloto del
[complemento remoto](plugin-public-receipt-mcp.md). La ficha describe el
contrato de publicacion local del banco; su resumen y su huella se respaldan
con el [informe del banco](../../docs/reports/KDD-BANCO-REGRESIONES-LECCIONES.md)
y sus dos recibos publicos. El contrato original del banco no se distribuye aqui.

## Interface

`load_catalog(bundle_root: Path) -> dict` lee los adjuntos publicados en el
arbol de KDD `8766a14e6fef08a465a607346fb58703ee5291b0`. La raiz pertenece al
operador y puede ser una extraccion Git sin directorio `.git`.

Devuelve dos claves, `contract` y `evidence`.

- `contract` tiene `task_id`, `contract_sha256`, `oracle_sha256`,
  `oracle_command`, `summary`, `source_url`. El resumen indica que el ZIP
  se vincula al commit aceptado y que su activacion exige dos instalaciones
  limpias antes de sustituir la version activa. La URL inmutable apunta al
  informe del banco en KDD.
- `evidence` tiene `task_id`, `tested_commit`, `recorded_approved_ref`,
  `policy_sha256` y `platforms`. Las plataformas son `ubuntu` y `windows`
  en ese orden. Cada una tiene `platform`, `receipt_sha256`, `source_url`,
  `oracle_passed_tests`, `obligations`, `passes` y `checks`.
  `passes` resume `iteration` y `executed_by_obligation`.
  Cada elemento de `checks` conserva `contract`, `obligation` y `passes`
  con `iteration`, `executed` y `case_ids_sha256` de cada pasada.
  Las URL apuntan al blob de cada recibo en el SHA de KDD, no al SHA del banco.

## Invariants

- Cotejar los bytes originales de cada adjunto regular con el SHA256
  publicado en el informe. Los atributos Git de esas dos rutas preservan
  los bytes al extraer los adjuntos en ambos sistemas.
  Rechazar ausencia, mutacion, archivo no regular, enlaces simbolicos y
  junctions en la ruta bajo la raiz del paquete. Si falla
  uno, `load_catalog` lanza `ValueError` y no entrega un catalogo parcial.
- Exigir recibos v2 del mismo TASK-006, con salida 0 y el mismo SHA probado
  del banco, contrato, oraculo, baseline y politica. Cotejar las identidades
  del candidato y el baseline con la matriz interna de cada recibo.
- Mantener separados los siete casos del oraculo de tarea y las 42
  obligaciones de siete contratos con dos pasadas y 245 ejecuciones
  por pasada contadas por obligacion. Las huellas por obligacion y los
  conteos coinciden entre pasadas y sistemas. El total no son IDs unicos.
- El catalogo solo incluye campos declarados. Excluir stdout, stderr, datos
  de entorno, rutas absolutas e instrucciones embebidas en los recibos.
  `recorded_approved_ref` cita una aprobacion historica. La consulta no
  emite una aprobacion ni vuelve a ejecutar los comandos del recibo.

## Examples

- Dos recibos validos producen las cuatro pasadas del SHA del banco.
- Una copia del recibo de Ubuntu en la ruta Windows invalida el catalogo.

## Do / Don't

- DO conservar la identidad de publicacion y la de ejecucion por separado.
- DON'T sustituir una fuente ausente por el otro recibo.

## Tests

Leer los dos artefactos completos versionados, cotejar cada proyeccion
contra sus fuentes y probar ausencia, bytes alterados y swap de artefactos
en temporales. Un enlace real al directorio de recibos validos se rechaza en
ambos sistemas. El control positivo verifica huellas fuera del catalogo.

## Constraints

Solo stdlib, archivos publicos fijos y lectura local. No usar red, Git en
tiempo de consulta, subprocess ni modelos. El SHA de KDD identifica las
fuentes; el SHA del banco identifica lo probado.

PARAR y reportar si el piloto requiere ejecutar pruebas del banco o cambiar la aprobacion humana.
