---
type: 'Concept'
title: 'Cierre de pendientes de KDD'
description: 'Objetivo, contratos y criterios de cierre de seguridad, evidencia, operacion y rendimiento detectados en el piloto de dependencias.'
tags: ['roadmap', 'quality', 'git', 'ci']
---

# Objetivo y criterio de cierre

El plan cubre los siete pendientes del piloto de cuatro tareas. El [expediente del piloto](../docs/reports/ARCHIVO-AUDITORIAS-TAREAS-Y-BOARD.md#piloto-de-dependencias) conserva los criterios y escenarios completos bajo estos encabezados. La aprobación externa de contratos y oráculos vincula el baseline. El [corte histórico](../docs/reports/ARCHIVO-ESTADO-KDD.md#mejoras-integradas-y-rendimiento-medido) registra su integración.

## Seguridad del tablero

Validar las dependencias instaladas y reproducir el rechazo con un límite de memoria. [Contrato](contracts/board-dependency-security.md) · [Aviso de Zod](https://github.com/advisories/GHSA-mrhx-c7xc-m3w5)

## Procedencia de scans

Retirar solo las muestras conocidas por ruta y digest y acreditar los informes propios. [Bootstrap](contracts/bootstrap-scan-provenance.md) · [Evidencia opcional](contracts/optional-evidence.md)

## Evidencias generadas de tareas

Verificar el recibo canónico, su transición Git y la política protegida. [Contrato](contracts/quality-task-evidence.md) · [Modelo de tarea](data_models/git-task.md)

## Errores operables por WebMCP

Entregar los códigos, el estado y los detalles permitidos de los errores HTTP y WebMCP. [Contrato](contracts/board-webmcp-errors.md)

## Lecturas Git y CI

Medir el coste real de agrupar lecturas y actualizar las acciones a Node 24. [Lecturas por lote](contracts/git-read-batching.md) · [Actions con Node 24](contracts/ci-node24-actions.md)

## Regresion del piloto

Reproducir el grafo de cuatro tareas con Board HTTP, Git y una plantilla inicializada. [Contrato](contracts/dependency-workflow-e2e.md)

## Concurrencia, recuperacion y publicacion

Comprobar el bloqueo compartido, los conflictos y la recuperación al integrar ramas de tarea. [Contrato](contracts/task-worktree-integration.md)

## Orden y aprobacion

Fijar contratos y oráculos, revisar el SHA exacto e informar el resultado por criterio. El plan incluye la [regresión de prefijos de secretos](contracts/context-secret-prefixes.md).
