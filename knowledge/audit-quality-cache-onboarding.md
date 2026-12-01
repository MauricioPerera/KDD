---
type: 'Architecture'
title: 'Correcciones de calidad, cache Git y configuracion de arranque'
description: 'Cerrar el P1 y dos P2 de main b041a67 con contratos previos y reproducciones reales.'
tags: ['quality', 'git', 'bootstrap', 'integration']
---

# Alcance y evidencia inicial

Auditoría de `b041a67` con Git y procesos reales. [Expediente completo](../docs/reports/ARCHIVO-AUDITORIAS-TAREAS-Y-BOARD.md#procesos-lectores-git-y-arranque)

# P1: ciclo de vida de los checks de producto

Contener y esperar los procesos propios con el helper aprobado antes de volver a verificar la integridad. [Contrato](contracts/quality-process-lifecycle.md)

# P2: referencias moviles en todos los lectores Git

Resolver las referencias móviles otra vez en cada operación. [Contrato](contracts/git-reader-ref-cache.md)

# P2: una configuracion de onboarding coherente

Alinear la guía, el workflow inicializado y la selección de la referencia aprobada. [Contrato](contracts/approval-onboarding-consistency.md)

# Secuencia y cierre

Consultar las reproducciones y los criterios de cierre en el expediente. [Aprobación](quality-approval.md)
