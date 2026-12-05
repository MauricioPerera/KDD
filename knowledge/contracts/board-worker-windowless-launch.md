---
type: 'Task Contract'
title: 'Arranque del trabajador de Board sin ventana en Windows'
description: 'Evitar las esperas de Git observadas en el trabajador de un encargo desde Board.'
tags: ['board', 'windows', 'agent', 'recovery']
task: board-worker-windowless-launch
intent: 'Arrancar el trabajador local con el modo de proceso apropiado para cada plataforma.'
target: scripts/board_agent_assignment.py
signature: 'def _dispatch(root, path, record):'
test_command: 'python -m unittest tests.test_board_worker_windowless_launch'
test_runner: python-unittest
test_scope: infrastructure
test_timeout: 240
tests: 'tests/test_board_worker_windowless_launch.py'
tests_sha256: 'bfc3dbeac3f63e90ccee09848a34d7db8c59666ba6713bcf71f5e45dae725810'
oracle_files: ['tests/test_board_worker_windowless_launch.py', 'tests/fixtures/board_worker_launch_probe.py', 'tests/fixtures/board_ephemeral_assignment.py', 'tests/fixtures/board_finish_acceptance.py', 'tests/fixtures/board_recovery_project.py', 'tests/test_board_onboarding_audit.py', 'tests/test_generated_task_evidence.py', 'tests/test_fixture_preparation.py', 'tests/__init__.py', 'scripts/trusted_ci.py', 'scripts/process_tree.py', 'tools/kdd-board/tests/board-blocking-agent.mjs']
touch_only: ['scripts/board_agent_assignment.py']
budget:
  cyclomatic_max: 12
  nesting_max: 4
  lines_max: 100
  params_max: 5
deps_allowed: ['python', 'git', 'node', 'codex-cli']
forbids: ['shell', 'automatic-baseline-approval', 'automatic-proposal-integration']
---

## Intent

Corregir el arranque del [encargo](board-ephemeral-assignment.md) y de su
[continuación](board-blocking-decision.md) en Windows.

## Interface

El mismo despacho sirve al inicio y a la respuesta. En Windows usa
`CREATE_NO_WINDOW | CREATE_NEW_PROCESS_GROUP`; excluye `DETACHED_PROCESS`.
En Ubuntu usa una sesión POSIX propia.

## Invariants

- El trabajador sobrevive a la salida del coordinador y registra su PID nativo
  y hora de creación desde una venv ordinaria.
- Una respuesta conserva el encargo y genera una sola continuación.
- Siguen vigentes el bloqueo Git, la contención de descendientes, la verificación
  del perímetro y la confirmación humana del SHA.

## Examples

- Consultar desde otro coordinador recupera la pregunta del mismo encargo.
- Repetir una respuesta con propuesta publicada conserva el SHA y los bytes del expediente.

## Do / Don't

Cambiar el modo de lanzamiento. Conservar los límites de los oráculos y del
[post-init de Windows](../postinit-windows-runtime.md).

## Tests

Registrar la creación del proceso real y cotejar su identidad con el
coordinador ya cerrado, antes de liberar una barrera. Comprobar pregunta,
respuesta y propuesta con Git real. Medir la regresión completa de
Board y las 15 integraciones de `board-blocking-decisions.test.ts`. Comprobar
ambas pasadas de cada plataforma y la cobertura de la primera.

## Constraints

Mantener el post-init de Windows por debajo de 600 s con sus dos particiones.
El rendimiento se mide con el flujo completo. El oráculo del lanzador
comprueba flags e identidad de forma determinista.
PARAR y reportar si la corrección requiere cambiar otro oráculo o sus plazos.
