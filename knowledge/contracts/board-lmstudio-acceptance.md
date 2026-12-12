---
type: 'Task Contract'
title: 'Aceptacion de una propuesta de LM Studio desde Board'
description: 'Vincular la propuesta del backend local a la confirmacion humana y al recibo de dos pasadas.'
tags: ['board', 'agent', 'lmstudio', 'acceptance']
task: board-lmstudio-acceptance
intent: 'Conservar la confirmacion humana sobre la propuesta exacta de LM Studio.'
target: scripts/board_lmstudio_agent.py
signature: 'def main(argv=None)'
test_command: 'node --test tools/kdd-board/tests/board-lmstudio-acceptance.test.ts'
test_runner: node-test
test_scope: infrastructure
test_timeout: 180
tests: tools/kdd-board/tests/board-lmstudio-acceptance.test.ts
tests_sha256: '9e5f5f80d8c5bc2ccb26b9cad85c4f3bb5e5e8b67874c4a9cc45a7ae0a30c352'
oracle_files: ['tools/kdd-board/tests/board-lmstudio-acceptance.test.ts', 'tools/kdd-board/tests/board-ephemeral-fixture.mjs', 'tools/kdd-board/tests/project-fixture.ts', 'tests/fixtures/board_ephemeral_assignment.py', 'tests/fixtures/board_finish_acceptance.py', 'tests/test_generated_task_evidence.py', 'tests/test_fixture_preparation.py', 'tests/__init__.py', 'scripts/trusted_ci.py', 'tools/kdd-board/package.json', 'tools/kdd-board/package-lock.json']
touch_only: ['scripts/board_lmstudio_agent.py']
budget:
  cyclomatic_max: 12
  nesting_max: 4
  lines_max: 100
  params_max: 5
deps_allowed: ['stdlib', 'task_git', 'validate_contracts', 'node', 'git']
forbids: ['automatic-baseline-approval', 'automatic-proposal-integration', 'automatic-task-finish']
---

## Intent

Enchufar el [adaptador](board-lmstudio-agent.md) al coordinador de
[encargos existente](board-ephemeral-assignment.md) por `KDD_BOARD_AGENT_ARGV`.

## Interface

Usar exactamente las rutas HTTP de asignacion, integracion, aceptacion y
evidencia de Board. El operador configura el ejecutor con argumentos fijos.
El modelo solo entrega contenido de producto al checkout aislado. Board
publica el SHA de propuesta por la via canonica y espera la decision humana.

## Invariants

- Encargar con el baseline registrado. Un SHA ajeno no produce una llamada
  a LM Studio. El paquete aprobado excluye el token de Board.
- Publicar una propuesta dentro de `touch_only`. Antes de la confirmacion
  explicita del SHA, main solo registra el inicio de tarea y no se ejecuta
  el oraculo de aceptacion. Rechazar un SHA de propuesta diferente.
- La confirmacion exacta origina el merge y la aceptacion canonicos.
  Vincular las dos pasadas y sus IDs por obligacion al mismo SHA integrado
  y baseline. El recibo Git identifica al SHA propuesto.
- Repetir la confirmacion conserva el `run_id` y el mismo cierre, sin una
  segunda consulta al modelo.

## Examples

- Una propuesta valida en el estado `proposed` requiere la accion humana
  de integrar.
- Un identificador de propuesta ajeno no ejecuta aceptacion.

## Do / Don't

Reutilizar el flujo Git, confirmacion y recibo de Board para los dos
ejecutores locales. Mantener la inferencia como dependencia optativa.

## Tests

Integracion con Board HTTP, Git, proceso adaptador, servidor de protocolo
en loopback, oraculos instrumentados y recibo versionado. El ensayo real,
fuera del CI, reproduce TASK-007 del banco de regresiones web desde su
estado listo con su baseline y oraculos historicos. Fijar el auxiliar
`src/regbank/store.py` con la huella del blob del baseline del banco para
entregar el esquema SQLite. Usar Inkling 2 Mini
en LM Studio y solicitar confirmacion humana del SHA real antes de
integrarlo en una copia aislada. Verificar dos pasadas y un cierre.

## Constraints

Conservar el backend por defecto y el flujo de aprobacion de KDD.
La matriz de pruebas automatizadas no necesita el modelo instalado.

PARAR y reportar si se necesita cambiar el flujo de confirmacion o los oraculos existentes.
