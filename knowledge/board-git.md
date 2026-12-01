---
type: 'Concept'
title: 'KDD Board con tareas Git'
description: 'Tareas Git y revisiones por SHA en Board.'
tags: ['kdd-board', 'git', 'tasks']
---

# KDD Board con Git

Ejecutar `./scripts/run_board.ps1` o `bash scripts/run_board.sh` con Node 24,
Python 3.11+ y Git. Abrir la URL autenticada. [Raiz](contracts/board-project-root.md)
y [onboarding](contracts/board-empty-onboarding.md). El [diario](git-tasks.md) lee `main`.

## Operar tareas

La [API del diario](contracts/board-git-journal.md) usa `KDD_PYTHON` (default `python`).
Consultar `GET /api/board/contracts` para el catalogo y `GET /api/tools` para los
esquemas WebMCP. Consultar `main` antes de reintentar una transicion.
[Detalle](contracts/board-task-snapshot.md), [interfaz](contracts/board-git-ui.md),
[errores HTTP y WebMCP](contracts/board-webmcp-errors.md),
[catalogo](contracts/board-contract-refresh.md) y [recuperacion](contracts/board-polling-recovery.md).

## Encargar una tarea a Codex

Para usar Board con otro proyecto Git de KDD, instala sus dependencias con
`npm ci --ignore-scripts --prefix tools/kdd-board`. Desde la raíz de KDD,
indica el proyecto y el ejecutable local de Codex. Ejemplo en PowerShell.

```powershell
$env:KDD_PROJECT_DIR = 'C:\proyectos\mi-proyecto'
$env:KDD_BOARD_AGENT_ARGV = ConvertTo-Json -Compress -InputObject @(
  'C:\ruta\a\codex.exe', '-c', 'windows.sandbox="unelevated"'
)
npm --prefix tools/kdd-board start
```

Usa una sesión de Codex autenticada y una tarea `ready` con baseline
aprobado y política de aceptación. Abre la tarea y pulsa **Encargar a Codex**.
Board prepara una copia aislada. Pulsa **Consultar encargo** para ver el SHA
de la propuesta y revisa el cambio con `git show` en el proyecto. Pulsa
**Confirmar SHA e integrar** cuando apruebes ese SHA. Si Board se reinicia
después de integrar, vuelve a la tarea en el mismo repositorio y pulsa
**Retomar aceptación del SHA**.
El cierre registra las dos pasadas sobre el commit integrado.

[Contrato del encargo](contracts/board-ephemeral-assignment.md) ·
[Piloto de TASK-007 y recibo](../docs/reports/KDD-BANCO-REGRESIONES-LECCIONES.md#encargo-efímero-y-cierre-de-task-007-desde-board)

## Retomar una revision

Guardar `selection.json` en `.agents/logs/board-reviews/TASK-ID/` con SHA completos.

```json
{"current":{"base_commit":"<BASE>","candidate_commit":"<CANDIDATO>"},"previous":[]}
```

Guardar `<CANDIDATO>.json` con el v1 original. Pulsar **Consultar revision**
o leer `GET /api/tasks/ID/review-handoff`. Mover la seleccion anterior a
`previous` al cambiar de SHA.
[Relevo](contracts/board-review-handoff.md) y [aprobacion humana](baseline-risk-review.md).
El [piloto optativo Chromium](contracts/board-browser-pilot.md) verifica el relevo con Git y Board reales.

## Consultar evidencia de pruebas

Abre **Consultar evidencia** en el detalle de una tarea Git. La pestaña
**Evidencia Chromium** consulta un paquete local configurado por el operador.
Consulta la [guía del visor y la verificación del PR #223](../docs/reports/KDD-BOARD-TEST-EVIDENCE.md)
para interpretar los recibos, los casos y los alias de Windows.

## Vault y modo legacy

El vault `.kdd-board/vault.env` usa texto plano y exige exclusion Git persistente.
[Migracion](contracts/board-vault-isolation.md), [reinicio](contracts/board-secret-restart.md)
y [evidencia legacy](contracts/task-oracle-execution-proof.md).
