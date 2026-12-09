# Archivo del cierre operativo y de gobierno de KDD

Estos registros conservan la evidencia y el estado declarados en sus fechas originales.

## Registro original de operational-closure.md

Consultar la [ficha vigente](../../knowledge/operational-closure.md).

# Objetivo

Completar los pendientes identificados, con contratos y oraculos definidos
antes de implementar. Conservar Ubuntu/Windows, los casos y aserciones
existentes y dos pasadas completas de la suite. El cierre exige evidencia
por criterio; un CI verde no convierte un resultado inconcluso en PASS.

Este objetivo fue solicitado por el usuario el 26 de octubre de 2026.
Complementa la [validacion](../../knowledge/validacion.md), la
[aprobacion de calidad](../../knowledge/quality-approval.md) y los
[limites de confianza](../../knowledge/verification-guarantees.md).

# Criterios de cierre y orden de trabajo

- [x] **OP-1: integrar PR134.** Conservar el commit original
  `034c9f3e93fc56e04f899c0cc3d993126e698fc6`, verificar CI y Pages para el
  merge y dejar main limpio y sincronizado. Fusionado en
  `fbfd60b16190301be25e641c0479057334f0c37e`.
  El [CI de main](https://github.com/MauricioPerera/KDD/actions/runs/40278730755)
  verifica dos pasadas de 1349 IDs por SO y 40 pruebas de Board por SO.
  [Pages](https://github.com/MauricioPerera/KDD/actions/runs/40280452511)
  vincula sus inventarios al mismo merge; la respuesta publica es HTTP 200
  y muestra 1349 casos del inventario. Las protecciones se conservan.

- [x] **OP-2: aislar las referencias aprobadas.** Una aprobacion para un PR
  no debe invalidar main ni otro PR. Probar main y dos propuestas distintas
  con Git real, referencias externas revisadas y ausencia de interferencia.
  Rechazar referencias ausentes, ambiguas o invalidas; no elegir HEAD como
  aprobacion automatica ni ejecutar codigo del PR desde el guard confiable.
  Conservar los controles del workflow reutilizable y del bootstrap,
  incluido quality/product.json obligatorio en los proyectos inicializados.
  Integrado en el [PR135](https://github.com/MauricioPerera/KDD/pull/135),
  merge `b041a67429e124951cc6098a5548f18dbf4208b6`, con
  [CI del merge](https://github.com/MauricioPerera/KDD/actions/runs/40416165179).
  El [registro por arbol](../../knowledge/approval-registry.md) conserva las entradas anteriores
  y selecciona referencias distintas para main y propuestas concurrentes.

- [ ] **OP-3: mejorar coste y estabilidad de Windows.** Medir antes/despues
  el trabajo costoso de integracion y el job completo, indicando las muestras
  y la variacion del entorno. Resolver la sobrecarga observada alrededor de
  init-project sin ampliar sus 600 s, eliminar pruebas o aprobar un timeout
  inconcluso. Las dos pasadas, los IDs anteriores y las aserciones permanecen.
  El contrato de optimizacion fijara la metrica concreta tras perfilar el caso;
  no se atribuye una variacion de host al cambio de codigo sin evidencia.
  Estado parcial: PR135 reduce el perfil Git de cuatro tareas de 542 a 358
  procesos; PR136 reduce otra muestra de 356 a 299. Son perfiles de revisiones
  y cargas distintas, no cifras acumulables. La comparacion total del PR135
  observa 30:34 a 30:02 con una muestra por head y mas casos; no demuestra una
  reduccion sustancial ni causal del CI. El host Windows conserva un timeout
  local de bootstrap a 600 s; el runner Windows del
  [PR136](https://github.com/MauricioPerera/KDD/actions/runs/40440423481)
  lo ejecuta en 213,089 s. Se conserva esa distincion. La
  [siguiente optimizacion acotada](../../knowledge/audit-remediation-approval-mutation-board.md)
  define contratos y mediciones antes de implementar.

- [x] **OP-4: verificar el adaptador MCP opcional.** Ejecutar sus ocho
  pruebas reales de protocolo en Ubuntu y Windows con SDK fijado y entorno
  aislado. Un SDK ausente/incompatible, cero tests o un SKIP no acreditan ese
  check. Conservar el perfil sin SDK para los consumidores que no lo usan y
  las dos pasadas generales. El [alcance del servidor](../../knowledge/mcp-server.md)
  distingue el protocolo en memoria de un transporte stdio real.
  Integrado con SDK 1.30.0 y locks fijados: el
  [CI de main del PR135](https://github.com/MauricioPerera/KDD/actions/runs/40416165179)
  ejecuta ocho casos genuinos sin SKIP en cada SO, ademas de ambas suites.
  El [protocolo de CI](../../knowledge/mcp-sdk-ci.md) describe el entorno separado y el checker.

- [x] **OP-5: actualizar las instrucciones de desarrollo.** Corregir el
  nombre de presupuesto obsoleto del ejemplo de la skill y alinear la
  plantilla de PR con el runner aprobado, la doble pasada y el inventario.
  Documentar la operacion de las nuevas aprobaciones y la preparacion MCP.
  Enlazar la [fuente normativa](../../knowledge/validacion.md) para evitar duplicaciones.
  Skill y plantilla de PR actualizadas en PR135. Las tres guias de entrada,
  garantias y guia generada de onboarding se alinean con el registro externo
  en el [PR136](https://github.com/MauricioPerera/KDD/pull/136), integrado en
  `ffd7ef8d8989b9bcdecd8ee907f2a4f6f643c470`. Sus
  [contratos y controles reales](../../knowledge/audit-quality-cache-onboarding.md) conservan
  el modo de aprobaciones explicitas del consumidor y rechazan el fallback
  global en CI nativo.
  El [CI del merge](https://github.com/MauricioPerera/KDD/actions/runs/40447304734)
  verifica 108 contratos, dos pasadas de 1483 IDs, ocho casos SDK sin SKIP
  y 40 de Board en cada SO. [Pages del mismo SHA](https://github.com/MauricioPerera/KDD/actions/runs/40450312700)
  verifica los cuatro inventarios y publica el contador 1483. Las cinco
  protecciones y strict se conservaron sin excepcion durante esta fusion.

# Protocolo de ejecucion

Para cada cambio de codigo: contrato, integraciones reales, fase roja,
baseline revisable y aprobacion humana del SHA antes de adoptar el oraculo.
Las actualizaciones de runtime requieren su propia referencia revisada.
Conservar fallos, rechecks e inventarios originales junto con los resultados
posteriores; no fabricar un batch verde a partir de una ejecucion fallida.

Publicar mediante PR y verificar el CI del head exacto. Cualquier excepcion
a trusted-pr-gate o modificacion de protecciones requiere autorizacion
especifica posterior sobre un cambio concreto. Este objetivo no concede
una excepcion general a esos controles.

El objetivo permanece activo hasta cerrar OP-1 a OP-5 con sus evidencias.

## Registro original de kdd-governance-closure.md

Consultar la [ficha vigente](../../knowledge/kdd-governance-closure.md).

# Objetivo acordado

Cerrar las brechas observadas entre la propuesta de KDD y sus controles, empezando
por exigir el perimetro aprobado antes de cerrar una tarea y al auditar su historial.
Solicitud del usuario: 31 de octubre de 2026. Base de esta propuesta:
`36b69a03101181160a3299549c2d173b657ade97` de main; la auditoria previa observo
`a3be4913733d869819b75275e151a7b438a57d1a` y la brecha sigue presente en main.

La [ejecucion por contratos](../../knowledge/metodologia-ejecucion.md), la
[aprobacion independiente](../../knowledge/quality-approval.md) y la
[frontera de confianza](../../knowledge/verification-guarantees.md) siguen siendo normativas.
El contrato de proyecto es [CONTRACT-34](../../specs/CONTRACT-34-kdd-governance-closure.md).
Las entregas estan verificadas como candidatos; el cierre de CONTRACT-34 conserva
su evidencia separada y la integracion a main sigue pendiente.

## Entregas y criterio de cierre

- [x] **KG-1: perimetro obligatorio de tareas.** El coordinador y el auditor
  historico rechazan el mismo cambio ajeno, sin ejecutar el oraculo ni publicar
  un cierre cuando el rechazo es previo. Incluye evidencia reconstruible,
  atribucion de integracion y lectura honesta del legado. Contratos:
  [cierre](../../knowledge/contracts/task-finish-perimeter.md) e
  [historial](../../knowledge/contracts/task-perimeter-history.md).
- [x] **KG-2: controles coherentes por operacion.** Documentar y ejecutar una
  matriz obligatoria para ready, start, finish y aprobacion de producto.
  Las interfaces que realizan la misma operacion deben exigir los mismos
  controles; un control requerido ausente o no soportado bloquea esa operacion.
- [x] **KG-3: oraculos revisados y adversariales.** Exigir controles estructurales
  aplicables y contramuestras aprobadas segun riesgo, con controles sanos,
  defectos exactos y estados detectado/superviviente/inconcluso separados.
  La fuerza semantica del conjunto conserva revision humana.
- [x] **KG-4: restricciones con alcance declarado.** Cada restriccion y budget
  requerido identifica un mecanismo efectivo y evidencia, o bloquea por falta
  de soporte. Deteccion de cambios Git no se presenta como aislamiento.
- [x] **KG-5: contexto y aprendizaje trazables.** Registrar identidades y hashes
  de las fuentes entregadas, y enlazar hallazgos aceptados con decisiones y
  pruebas. Proporcionar contexto no prueba que el modelo lo comprendio.

KG-2 a KG-5 requieren sus propios contratos y oraculos antes de implementar.
Definirlos no cierra el objetivo: cada entrega debe conservar evidencia real.

El [historial de verificacion](HISTORIAL-GOBIERNO-KDD.md) conserva los cinco candidatos, las aprobaciones, los CI por sistema y las repeticiones de Windows.

## Primera entrega: alcance aprobado frente a cambios propios

`approved_ref` selecciona las reglas; `branch_base` y la punta preservada de
implementacion delimitan el trabajo de la tarea. No comparar todo el avance
de main contra un antiguo approved_ref. Auditar los cambios de cada commit
de implementacion, aun si despues se revierten, y el aporte de su integracion
contra el padre principal. Una resolucion de merge no puede introducir rutas
ajenas. Rechazar atribucion ambigua antes de emitir un PASS.

Usar la semantica de [touch_only](../../knowledge/contracts/perimeter-gate.md). Contar altas,
bajas, modificaciones, ambos extremos de renombres y cambios de tipo. Contrato
y oraculo aprobados permanecen protegidos. No conceder permisos genericos a
docs/ ni a knowledge/. Los commits canonicos de diario y evidencia del
coordinador conservan su comprobacion separada de
[transiciones](../../knowledge/contracts/task-validation.md); una rama de implementacion no
adquiere ese permiso por el nombre o mensaje de un commit.

Una rama que mezcle cambios ajenos sin una atribucion comprobable requiere
separar el trabajo o revisar explicitamente su alcance. Los avances ajenos de
main, posteriores al inicio, deben poder coexistir con una tarea valida.

Los recibos nuevos agregan un objeto perimeter a la evidencia existente:
schema_version, approved_ref, branch_base, branch_tip, tested_commit y paths
ordenados. No cambiar Task v1 ni reescribir evidencia ya publicada.
El auditor vuelve a calcular el alcance desde Git, incluso si un recibo
historico no trae ese objeto; su ausencia nunca omite el control. Un recibo
presente debe coincidir con lo calculado. Una auditoria actual no afirma que
el ejecutor antiguo haya hecho esa misma comprobacion en su momento.

El chequeo inicial precede al oraculo. Despues se vuelven a comprobar HEAD,
punta de la tarea, indice, checkout y artefactos antes de publicar el cierre.
Un fallo no publica done ni evidencia canonica. No se promete revertir
efectos arbitrarios de pruebas hostiles: el ejecutor sigue siendo confiable.

## Responsabilidades

| El codigo debe garantizar | La revision humana debe decidir |
| --- | --- |
| Comparar cambios con el permiso aprobado y rechazar desviaciones observadas | Elegir el alcance y autorizar cambios de requisitos |
| Conservar contratos, oraculos y referencias; ejecutar checks reales | Aprobar el criterio y juzgar su pertinencia y suficiencia |
| Registrar resultados, versiones, limites y casos no soportados | Definir riesgos aceptables y restricciones obligatorias |
| Entregar contexto identificable y registrar decisiones enlazadas | Evaluar coherencia, relevancia y generalizacion del aprendizaje |

## Frontera de revision y conservacion

Preparar contratos y nuevos oraculos sin modificar produccion ni pruebas
congeladas anteriores. Conservar la fase roja por aserciones de comportamiento,
los controles positivos y sus salidas en .agents/logs/governance-closure/.
Presentar el commit exacto del baseline a la persona revisora antes de implementar.

Mantener las firmas publicas, presupuestos vigentes, los cinco modulos del
auditor confiable y los controles de rutas, locks, rollback, hashes e identidad.
Una necesidad de ampliar esa base o editar otro oraculo requiere otra revision.
Conservar los IDs, metodos y aserciones existentes, Ubuntu/Windows y dos pasadas.
No debilitar protecciones ni seleccionar HEAD como aprobacion implicita.
