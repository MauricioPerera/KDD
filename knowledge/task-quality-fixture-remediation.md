---
type: 'Architecture'
title: 'Escrituras de tareas, referencias de calidad y fixtures efimeros'
description: 'Cerrar los tres hallazgos reproducidos de main sin perder pruebas ni confundir ahorro local con CI.'
tags: ['tasks', 'quality', 'ci', 'verification']
---

# Alcance y orden

Auditoría de `ba49821` sobre escrituras del diario, referencias locales y fixtures. [Expediente completo](../docs/reports/ARCHIVO-AUDITORIAS-TAREAS-Y-BOARD.md#diario-referencias-y-fixtures)

## Escrituras del diario

Validar los destinos antes de ejecutar el oráculo o publicar. [Contrato](contracts/task-write-boundary.md)

## Identidad de la aprobacion local

Resolver la referencia local al objeto aprobado exacto. [Contrato](contracts/quality-ref-canonical.md)

## Mantenimiento de fixtures

Medir los procesos de mantenimiento con el mismo historial de prueba. [Contrato](contracts/fixture-maintenance-budget.md)

## Medicion y criterios de cierre

El expediente conserva las muestras, los inventarios y los criterios de comparación de ambos sistemas.

## Fronteras de revision

La [aprobación independiente](quality-approval.md) vincula contratos y oráculos.
