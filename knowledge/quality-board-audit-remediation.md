---
type: 'Concept'
title: 'Remediacion de objetos aprobados, manifiesto y reinicio de Board'
description: 'Contratos y criterios de cierre para los tres defectos reproducidos en main 71630f0.'
tags: ['quality', 'baseline', 'board', 'integration']
---

# Alcance definido antes de implementar

Baseline `ee0d4e6` para los tres defectos de `71630f0`. [Expediente completo](../docs/reports/ARCHIVO-AUDITORIAS-TAREAS-Y-BOARD.md#objetos-aprobados-manifiesto-y-reinicio-de-board)

## QBR-1: identidad de objetos aprobados

Leer los objetos Git originales del SHA aprobado. [Contrato](contracts/quality-approved-objects.md)

## QBR-2: reinicio de Board legacy

Recuperar la configuración de credenciales al iniciar Board. [Contrato](contracts/board-secret-restart.md)

## QBR-3: identidad del manifiesto

Cotejar los bytes exactos del manifiesto. [Contrato](contracts/quality-manifest-bytes.md)

## Perimetro y cierre

El expediente conserva los controles de regresión y sus límites. [Aprobación](quality-approval.md)

## Resultado integrado

El [PR #171](https://github.com/MauricioPerera/KDD/pull/171) integró los cambios en `e9689aa`. [CI de main](https://github.com/MauricioPerera/KDD/actions/runs/42535919312)
