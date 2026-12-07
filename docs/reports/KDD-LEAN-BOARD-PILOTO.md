# Piloto de Lean para el cierre con aceptación de Board

El piloto verifica la regla de cierre de una tarea Git con política de aceptación.
Se integró el 7 de diciembre de 2026 en `main` mediante el PR #235. El ejemplo
se ejecuta a demanda con Lean 4.36.0 y conserva su receta junto al contrato.
[PR #235](https://github.com/MauricioPerera/KDD/pull/235) ·
[Contrato y receta del piloto](https://github.com/MauricioPerera/KDD/tree/d24811d91a0032a66c1d3577c29923ea9d9bd477/examples/lean-board-acceptance) ·
[Aceptación por obligación](../../knowledge/acceptance.md)

## Qué demuestra Lean

`checkClose_correct` demuestra que `checkClose expected receipt = true` si y
solo si se cumple `ClosedUnderPolicy expected receipt`, para todo `Expected` y
`Option Receipt` del modelo. `Closure.lean` implementa el veredicto con `decide`.
`Proofs.lean` comprueba la firma del teorema y admite como dependencias
axiomáticas únicamente `propext`, `Classical.choice` y `Quot.sound`. El oráculo
fija también el commit `611c117bfaf7b7ae1cfcf246ce6fba31e8f509e9` de Lean.
[Predicado](https://github.com/MauricioPerera/KDD/blob/d24811d91a0032a66c1d3577c29923ea9d9bd477/examples/lean-board-acceptance/Spec.lean) ·
[Veredicto y teorema](https://github.com/MauricioPerera/KDD/blob/d24811d91a0032a66c1d3577c29923ea9d9bd477/examples/lean-board-acceptance/Closure.lean) ·
[Control de axiomas](https://github.com/MauricioPerera/KDD/blob/d24811d91a0032a66c1d3577c29923ea9d9bd477/examples/lean-board-acceptance/Proofs.lean)

La regla exige un recibo que coincida con el baseline, el SHA probado y la
huella de la política esperada. El cierre tiene como único padre el SHA probado.
La lista esperada de obligaciones es no vacía y cada par de contrato y
obligación aparece exactamente una vez en el recibo. Cada fila lleva las
pasadas 1 y 2, con el mismo conteo positivo y la misma huella de inventario.
Las huellas del inventario y de cada salida deben tener el formato SHA-256
hexadecimal en minúsculas. [Regla formal](https://github.com/MauricioPerera/KDD/blob/d24811d91a0032a66c1d3577c29923ea9d9bd477/examples/lean-board-acceptance/Spec.lean)

La demostración abarca los datos del modelo. El ensayo de integración obtiene
esos datos de una política y un recibo versionados en Git. También calcula la
huella de los bytes del recibo y la coteja con el cierre y la vista de Board.
[Cotejo de Git y Board](https://github.com/MauricioPerera/KDD/blob/d24811d91a0032a66c1d3577c29923ea9d9bd477/examples/lean-board-acceptance/closure.test.mjs)

## Qué verificamos con Board real

Sobre el candidato `c51813f5464321791a9bbd1a1cef45501e0eb7bf` se ejecutó el
piloto dos veces en Ubuntu bajo WSL y dos en Windows nativo. Cada ejecución
compiló la prueba formal y probó un servidor real de Board con HTTP autenticado,
Git y una tarea temporal. El contrato y los oráculos se cotejaron con el
baseline aprobado `23d5c751df169c98a2856aa5d23a0d38f15355b3`.
[Prueba de integración](https://github.com/MauricioPerera/KDD/blob/c51813f5464321791a9bbd1a1cef45501e0eb7bf/examples/lean-board-acceptance/closure.test.mjs)

1. Una solicitud con SHA obsoleto devolvió HTTP 409 y `TASK_RACE`. El registro
   de ejecuciones quedó vacío.
2. Durante la aceptación válida, la tarea seguía `in_progress` y su evidencia
   estaba `pending`. El fallo inducido de política dejó la aceptación en
   `failed` con `TASK_ACCEPTANCE` y `main` del fixture en el SHA probado.
3. El reintento explícito produjo un cierre `done`. El registro del fixture
   mostró doce ejecuciones para las seis obligaciones, todas en el SHA probado.
   El recibo publicado tenía dos pasadas por obligación y se verificó su huella
   contra los bytes del archivo en el commit de cierre.
4. La consulta de evidencia de Board devolvió HTTP 200 para el recibo reordenado
   con su huella recalculada. Al quitar la segunda pasada de `budget`, devolvió
   HTTP 409 y `TASK_EVIDENCE_INVALID`.

En cada ejecución Lean devolvió 21 veredictos. Aceptó el recibo publicado y el
reordenado. Rechazó 19 observaciones, entre ellas ausencia de recibo, SHA o padre
incorrecto, obligaciones incompletas y pasadas con conteos o huellas inválidos.
Board se cotejó por HTTP con el cierre real y con las dos variantes del punto 4.
[Casos y veredictos](https://github.com/MauricioPerera/KDD/blob/d24811d91a0032a66c1d3577c29923ea9d9bd477/examples/lean-board-acceptance/closure.test.mjs)

| Sistema | Pasada del piloto | Pruebas aprobadas | SHA-256 del recibo de cierre |
| --- | ---: | ---: | --- |
| Ubuntu bajo WSL | 1 | 2/2 | `93aa3b96167148942ccb7bd42c583dd4e21f24953c14b12cc5d1fc1c82a988df` |
| Ubuntu bajo WSL | 2 | 2/2 | `9f332d7e2bb6ee494e04445992929f47b9f6875186cb62ee4538c7f8377b7bf7` |
| Windows nativo | 1 | 2/2 | `af4680480561f1d7214cd2762d63c0cf3efa4d676969a234d7acd2eb7c29de58` |
| Windows nativo | 2 | 2/2 | `cb6bc5c47aba8ebd6ce2433cfcd1635edb4cf19f6a441c10db633cfb9c84f45a` |

También pasaron los 20 casos vecinos de cierre y recuperación de Board en cada
sistema. [Pruebas de cierre](https://github.com/MauricioPerera/KDD/blob/d24811d91a0032a66c1d3577c29923ea9d9bd477/tools/kdd-board/tests/board-finish-acceptance.test.ts) ·
[Pruebas de recuperación](https://github.com/MauricioPerera/KDD/blob/d24811d91a0032a66c1d3577c29923ea9d9bd477/tools/kdd-board/tests/board-acceptance-recovery.test.ts)

## Qué quedó verificado en main tras el PR #235

El merge `d24811d91a0032a66c1d3577c29923ea9d9bd477` conservó los cuatro commits
del PR y el árbol validado `b9ccc9e15a8cb96cc79ba2c4185ef462150a0823`. Antes de
la fusión pasaron los cinco checks requeridos y Entire Gates. El guard remoto
cotejó el candidato `c51813f` contra la base `b29ce00`. [Merge](https://github.com/MauricioPerera/KDD/commit/d24811d91a0032a66c1d3577c29923ea9d9bd477) ·
[Checks del PR](https://github.com/MauricioPerera/KDD/pull/235/checks) ·
[Guard remoto](https://github.com/MauricioPerera/KDD/actions/runs/47909724281)

El CI de `main` aplicó el perfil de KDD con el runtime
`39e402e4377aa5e97947888b9b5934202af8302e`. Las cuatro pasadas registraron el
mismo inventario de 2.805 IDs y `fixture_omitted_count=0`. La huella SHA-256 del
inventario común fue
`ac057537f426dbc7c8572e5044c467d7c9b99364dcab3c4f81cf61936022efb8`.
[CI de main](https://github.com/MauricioPerera/KDD/actions/runs/47918894054)

| Sistema | Pasadas de la suite | SKIP por pasada | Líneas cubiertas en la primera pasada | Board |
| --- | ---: | ---: | ---: | --- |
| Ubuntu | 2/2 | 10 | 15.863 de 21.510 | Pasó |
| Windows | 2/2 | 11 | 16.293 de 21.510 | Pasó |

Las dos particiones del post-init de Windows cumplieron la ventana común de
600 s con una cota medida de **416 s**. Pages desplegó el mismo SHA y la portada
pública devolvió HTTP 200 con un enlace a esa ejecución del CI. [Post-init y CI](https://github.com/MauricioPerera/KDD/actions/runs/47918894054) ·
[Despliegue de Pages](https://github.com/MauricioPerera/KDD/actions/runs/47924210672)
