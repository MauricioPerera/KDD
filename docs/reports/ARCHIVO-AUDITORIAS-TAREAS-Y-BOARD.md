# Expedientes de auditoría de tareas, calidad y Board

Cada expediente conserva el detalle original de la ficha enlazada.

## Piloto de dependencias

[Ficha](../../knowledge/pending-improvements.md)

### Objetivo y criterio de cierre

Completar los siete pendientes observados en el piloto de cuatro tareas.
Cada cambio conserva la aprobacion externa de contratos/oraculos, las
protecciones de main y el historial original. El baseline candidato no se
convierte en aprobado por ser HEAD. El avance y las mediciones reales se
registran en .agents/logs/pending-improvements-REPORT.md.

#### Seguridad del tablero

[Dependencias del tablero](../../knowledge/contracts/board-dependency-security.md): elevar el
minimo Zod a 4.6.6 en manifest y lock, compatible con fastwebmcp; comprobar la
version instalada y la validacion real en un proceso con memoria limitada.
No contar un proceso abortado por memoria/timeout como rechazo correcto.
Ejecutar typecheck y toda la suite del tablero tras instalar desde el lock.
Referencia: [GHSA-mrhx-c7xc-m3w5](https://github.com/advisories/GHSA-mrhx-c7xc-m3w5).

#### Procedencia de scans

[Bootstrap y procedencia](../../knowledge/contracts/bootstrap-scan-provenance.md): los seis
findings de ejemplo actuales no deben llegar como evidencia del nuevo
proyecto. Remover de la copia solo los contenidos de ejemplo conocidos por
ruta y digest; conservar un informe propio incluso en la misma ruta. El
dry-run no escribe y lista los ejemplos que quitara. Los casos personalizados
no se borran por prefijo, glob ni heuristica.

En [evidencia opcional](../../knowledge/contracts/optional-evidence.md), scanId que comienza
con example_ identifica una muestra: optional -> SKIP; required -> FAIL,
incluido outcome success. Un JSON invalido no acredita evidencia. Las reglas,
schemas y tests de validadores de scans siguen distribuidos como infraestructura.
La calidad de producto sigue siendo obligatoria y no se sustituye por scans.

#### Evidencias generadas de tareas

[Calidad con evidencia de tareas](../../knowledge/contracts/quality-task-evidence.md) extiende
opcionalmente la politica revisada con generated_task_evidence, una lista no
vacia de objetos {task_id, contract}. IDs unicos TASK-NNN y contrato exacto
bajo knowledge/contracts; el contrato y su oraculo deben estar protegidos.
No se permiten glob, prefijos de directorio, rutas ejecutables ni IDs ajenos.

La extension autoriza exclusivamente el artefacto JSON canonico de un nodo
Task done seleccionado. Ese nodo debe estar confirmado en HEAD, apuntar al
contrato declarado y a docs/task-evidence/TASK-ID-TESTED_SHA.json. Working tree,
indice y objeto Git del artefacto deben coincidir byte a byte. Se exige
integracion, sellos, output reconocido, SHA probado como padre del cierre y
diario de transiciones valido, segun el [modelo existente](../../knowledge/data_models/git-task.md).
No se admite evidencia huerfana, fabricada, staged sin commit o de otra tarea.

El verificador usa los cinco modulos canonicos validate_tasks.py, task_git.py,
task_model.py, task_evidence.py y validate_contracts.py extraidos del commit
aprobado a un temporal externo, con imports del bundle congelado. Todos deben
figurar en protected. Nunca se importa un helper candidato ni se ejecuta el
oraculo almacenado en el reporte. Se audita desde la raiz de la cadena
first-parent hasta HEAD, incluidas importaciones, antes y despues de checks.
La politica antigua conserva su esquema, permisos exactos y comportamiento.
Cualquier cambio de politica o de oraculos sigue requiriendo revision humana.

#### Errores operables por WebMCP

[Errores estructurados](../../knowledge/contracts/board-webmcp-errors.md): mantener los
resultados exitosos de las cinco tools y el formato HTTP error string.
HTTP agrega code, status y details. Los errores de dominio invocados por
WebMCP se resuelven como {isError: true, error: {code, message, status, details}},
sin lanzar una excepcion que el navegador convierta en UnknownError.
TASK_DEPENDENCIES incluye task_id y pending_dependencies con los IDs realmente
no cerrados; no revelar tokens, entorno, stack ni secretos en errores internos.
El fallo no produce commit, rama, cambio de nodo o evidencia.

#### Lecturas Git y CI

[Lecturas por lote](../../knowledge/contracts/git-read-batching.md): agrupar lecturas de blobs
inmutables y del indice sin persistir evidencia entre invocaciones. Resolver
refs mutables de nuevo en cada operacion. Validar protocolo de cat-file,
tamanos/tipos/rutas y errores; preservar Unicode, saltos de linea y bytes
cuando correspondan. Los archivos e indice se vuelven a comprobar antes y
despues de cada check; no cachear ese estado mutable.

La auditoria historica puede reutilizar objetos solo por raiz+SHA inmutable y
dentro de una llamada. La prueba debe medir procesos Git reales: leer 12
nodos usa <=5 procesos y verificar una politica con 24 protegidos y dos checks
2x usa <=30 procesos Git, conservando rechazo de mutaciones. Medir tiempo
antes/despues en el mismo entorno y registrar tambien los conteos, sin
prometer un porcentaje de ahorro a partir de un unico run.

[Actions con Node24](../../knowledge/contracts/ci-node24-actions.md): actualizar checkout,
setup-python y setup-node en todos los workflows y la accion compuesta si
los usan, a commits oficiales revisados que declaran runs.using node24.
Actualizar tambien configure-pages, deploy-pages y upload-pages-artifact;
para esta ultima accion compuesta verificar el runtime node24 del commit
anidado de upload-artifact. El build de Pages usa Node24.
Conservar permissions, persist-credentials:false existentes, fetch-depth:0,
la precondicion de baseline, los 19 gates, validacion de tareas, dual-OS
validate/board, Python 3.11, Node24 y los dos comandos/entornos de suite.
Conservar concurrencia y deduplicacion; no agregar continue-on-error ni
cancelar push/callers reutilizables. No modificar protecciones para probarlo.

#### Regresion del piloto

[Recorrido reproducible](../../knowledge/contracts/dependency-workflow-e2e.md): instanciar la
plantilla real en un temporal, definir producto y cuatro contratos/oraculos
propios, preparar un baseline simulado local y gestionar las transiciones
mediante el HTTP autenticado real de KDD-Board. Grafo A -> B/C -> D.
Probar rechazos antes de A y cuando solo B esta cerrada, rama conservada tras
block/resume, implementaciones reales, merges que preservan commits, cuatro
cierres y artefactos auditados, y los cuerpos Python del CI generado.
No hacer requests a GitHub ni publicar repos desde los tests; no afirmar
prueba de navegador renderizado a partir de HTTP o VM.

#### Concurrencia, recuperacion y publicacion

[Worktrees y publicacion](../../knowledge/contracts/task-worktree-integration.md): mantener un
coordinador de estados en main y trabajadores en worktrees de ramas de tarea.
Probar dos procesos de implementacion vivos a la vez, integracion de hermanos
sin perdida, conflicto real y merge --abort que conserva tips/checkout, y
lock compartido entre worktrees. Un lock que sigue presente tras una
interrupcion se conserva y bloquea hasta recuperacion explicita; nunca
borrarlo por suposicion de antiguedad ni recuperar cambios ajenos.

Un remoto bare local con hook que rechaza push directo a main y exige diario
valido permite probar publicacion/rechazo sin permisos externos. Es una
simulacion local de proteccion; la verificacion de GitHub requiere consultar
su proteccion real y verificar el PR/CI reales, sin atribuir esa garantia al
hook local. No reescribir SHAs, forzar pushes ni deshabilitar controles.

#### Orden y aprobacion

La regresion completa detecto un falso positivo del patron sk- al cargar el
nombre del contrato de worktrees. El [contrato de prefijos](../../knowledge/contracts/context-secret-prefixes.md)
delimita esa correccion de configuracion, conserva los demas controles y
agrega evidencia positiva y negativa; no modifica el oraculo del ensamblador.

1. Contratos, oraculos nuevos y fase roja/controles existentes.
2. Revision humana del SHA candidato antes de implementar.
3. Seguridad y procedencia de scans.
4. Evidencias generadas y errores WebMCP.
5. Lecturas por lote y Actions, con mediciones.
6. Piloto repetible y worktrees; verificacion de regresion y CI.
7. Informe final por criterio y limitaciones pendientes.

Las extensiones legitimas de contratos existentes se revisan con el nuevo
baseline. No se reducen ni resellan aserciones anteriores para obtener verde.

## Diario, referencias y fixtures

[Ficha](../../knowledge/task-quality-fixture-remediation.md)

### Alcance y orden

Corregir la escritura externa por hardlinks del diario, las referencias moviles
de las herramientas locales de calidad y el mantenimiento redundante de dos
fixtures de uso frecuente. Aplicar la [aprobacion independiente](../../knowledge/quality-approval.md)
y conservar la [validacion](../../knowledge/validacion.md), el [diario](../../knowledge/git-tasks.md) y las
[referencias externas](../../knowledge/approval-registry.md). El punto de partida es main
`ba49821cb2f31673bc83f0d5cf764510691658f4`.

#### Escrituras del diario

Antes de ejecutar el oraculo de finish, crear una rama, respaldar o escribir,
comprobar todos los destinos gestionados por la operacion. Recorrer componentes
con lstat: rechazar symlinks y reparse points; un destino existente debe ser un
archivo regular con st_nlink=1. Un destino nuevo admite ancestros ordinarios y
ausencia, pero no componentes enlazados. Revalidar al publicar y restaurar.

Una ruta rechazada produce TASK_PATH y no cambia archivos propios, indice,
refs, canarios externos ni ejecuta el oraculo. Crear tarea tambien comprueba
knowledge/index.md si va a escribirlo. Conservar el flujo backlog -> ready ->
in_progress -> done, bloqueo/reanudacion, pruebas reales y commit acotado.
Un error de commit conserva el rollback de sus propios cambios y ramas.

Esto no es un sandbox para callbacks o escritores concurrentes ni autentica
al autor de un hardlink. El coordinador solo declara la frontera de sus rutas.
Contrato: [escrituras de tareas](../../knowledge/contracts/task-write-boundary.md).

#### Identidad de la aprobacion local

approve y build_baseline aceptan unicamente el OID hexadecimal completo,
canonico en minusculas, de un objeto commit que exista en el formato nativo
del repositorio. SHA-1 exige 40 caracteres; SHA-256 exige 64. Git verifica
identidad y tipo; no basta comprobar longitud ni desreferenciar un tag.

Rechazar HEAD y expresiones equivalentes, ramas/tags, abreviaturas, OIDs de
trees/blobs/tags anotados y ramas hexadecimales de longitud ajena al formato.
Un rechazo ocurre antes de ejecutar checks; no produce un manifiesto parcial.
Conservar los SHA aprobados validos, hashes LF, integridad, perimetro y las
dos vueltas de calidad. La referencia sigue siendo una decision humana.
No modificar el selector de CI ni usar un fallback a HEAD.
Contrato: [referencias locales canonicas](../../knowledge/contracts/quality-ref-canonical.md).

#### Mantenimiento de fixtures

configure_git incorpora un opt-in ephemeral=False. En ephemeral=True escribe
maintenance.auto=false y gc.auto=0 en el .git/config local del fixture, junto
con las opciones anteriores sin detach. Rechazar tipos distintos de bool.
El modo por defecto conserva el mantenimiento habilitado.

Repository y TaskProject, que solo crean repositorios temporales propios,
incorporan automatic_maintenance=False y eligen el modo efimero antes del
primer commit. Los controles dedicados al mantenimiento solicitan
automatic_maintenance=True: siguen observando los hijos reales y su salida
antes del padre mediante Trace2. ChangeContractTests conserva su modo previo.

No cambiar configuracion global/sistema, el repositorio KDD ni otros proyectos.
No alterar cuerpos/aserciones de pruebas anteriores, timeouts, limpieza,
workers, workflows ni runtime. Los ajustes de llamadas de los dos oraculos
de ciclo de vida y los tres helpers congelados requieren revision conjunta;
sus metodos y aserciones se conservan. No simular Git ni ocultar limpieza fallida.
Contrato: [presupuesto de mantenimiento](../../knowledge/contracts/fixture-maintenance-budget.md).

#### Medicion y criterios de cierre

Antes: conservar los reportes y logs de dos intentos completos del run
40625252718 sobre el mismo SHA main. El intento 1 mide Windows 31:44 y Ubuntu
7:49; contratos 15:19/2:47, suites 7:36+7:30 / 2:13+2:13. El intento 2 se
solicita antes de cambiar fuentes; conservar tambien fallos e inconclusos.

Despues: dos intentos completos del mismo head final en GitHub, con ambos OS,
dos pasadas y recibos frescos. Registrar SHA/arbol, evento, intento, limites,
workers, duracion total del workflow, jobs, lote y cada pasada. Comparar
medianas y muestras; declarar que PR agrega build de Pages y que los runners
no son hardware controlado. Un intento fallido no se cuenta como ahorro.

La correccion funcional exige las integraciones nuevas verdes y las cuatro
pasadas completas, todos los IDs anteriores, metodos y aserciones conservados,
SDK 8 sin SKIP, Board 53/53, los 19 gates y Pages. Los SKIP previos de
aplicabilidad conservan su alcance; no agregar SKIP para ocultar carencias.
La optimizacion exige cero hijos de mantenimiento en ambos fixtures efimeros,
los mismos commits/trees de producto y una mediana Windows posterior menor
que la anterior; informar tambien Ubuntu y la suma de jobs. Si no mejora el
CI, mantener abierta esa conclusion: el microbenchmark no la sustituye.

Los nuevos oraculos deben funcionar tambien desde una copia fuente sin .git
y sin test_init_project.py. En KDD todos sus casos se ejecutan sin SKIP.

#### Fronteras de revision

Definir contratos, oraculos y propuesta de helpers congelados, conservar fase
roja de produccion y revisar su SHA antes de implementar el diario o calidad.
La propuesta de fixtures forma parte del baseline; no autoriza otra mutacion
posterior de esos helpers. Verificar por AST la preservacion de metodos y
aserciones anteriores y por discovery los IDs previos.

Registrar el arbol candidato con el baseline solo tras aprobacion del revisor,
conservar las diez entradas externas y el runtime 57cb3e7 aprobado. Publicar
un PR para medir requiere autorizacion; fusion y excepciones de proteccion
quedan fuera del alcance. No cambiar workflows ni los seis archivos del
runtime. PARAR y reportar si hace falta otro oraculo, runtime o proteccion.

## Objetos aprobados, manifiesto y reinicio de Board

[Ficha](../../knowledge/quality-board-audit-remediation.md)

### Alcance definido antes de implementar

La auditoría de `71630f0` reprodujo los tres defectos en Windows y Ubuntu.
Las garantías se definieron antes de implementar y se congelaron en el
baseline aprobado `ee0d4e614dff81e09e971edbf727b7a3c0a31948`.
Aplicar la [aprobacion](../../knowledge/quality-approval.md) y la
[revision proporcional del candidato](../../knowledge/baseline-risk-review.md) antes de adoptar
el commit de contratos y oraculos.

#### QBR-1: identidad de objetos aprobados

El mismo OID aprobado debe seleccionar sus objetos originales. Un replacement
de commit o blob, la variable GIT_REPLACE_REF_BASE o un reemplazo creado durante
un check no pueden sustituir politica, oraculos, helper confiable o perimetro.
La [lectura de calidad](../../knowledge/contracts/quality-approved-objects.md) debe cubrir las
invocaciones generales y batch de Git y la preparacion del manifiesto.
Los lectores no borran ni reescriben refs de reemplazo para lograrlo.

El control positivo aprueba un producto correcto. El producto incorrecto y los
oraculos debilitados se rechazan antes y despues de instalar el replacement;
el helper no revisado nunca se importa. Un check que confirma un archivo fuera
del perimetro no puede ocultarlo sustituyendo el commit aprobado.

#### QBR-2: reinicio de Board legacy

El [ciclo de reinicio](../../knowledge/contracts/board-secret-restart.md) inicializa el vault
antes de que TaskStore pueda consultar credenciales. Un requisito secreto
persistido no convierte almacenamiento valido en un error de formato.
Los controles recorren HTTP autenticado, cierre y un proceso Node nuevo:
credencial vigente, credencial retirada y migracion del vault antiguo.
Se conserva la [aislacion del vault](../../knowledge/contracts/board-vault-isolation.md).

#### QBR-3: identidad del manifiesto

El [hash del manifiesto](../../knowledge/contracts/quality-manifest-bytes.md) identifica los
bytes del blob Git aprobado, sin normalizar CR, LF, CRLF, NUL o UTF-8.
Esto incluye policy_sha256 y cada protected.sha256. La forma JSON y las firmas
historicas se mantienen; cambia deliberadamente el hash cuando los bytes
aprobados contienen CR. La comparacion de texto normalizado de verify_quality
conserva su semantica: comparar oraculos y describir la identidad de un blob
son operaciones diferentes.

El fixture previo de quality-baseline escribe `frozen\n` como bytes explicitos,
conservando el hash esperado, sus dos metodos y sus aserciones. Evita que la
traduccion de write_text de Windows convierta esa entrada conocida en CRLF.
Los casos nuevos cubren tambien binarios sin NUL y politicas JSON con CRLF.

#### Perimetro y cierre

El cambio de producción se limitó a `scripts/verify_quality.py`,
`scripts/quality_baseline.py` y `tools/kdd-board/src/server.ts`.
Las guías de calidad y Board documentan las garantías de cada componente.

Antes de implementar se exigieron: contratos validos, sellos exactos, fase roja equivalente
en Windows/Ubuntu y copias inicializadas, inventario anterior conservado,
revision del candidato exacto y aprobacion humana del baseline. El primer candidato
se conservo bloqueado al faltar la sustitucion independiente de la politica;
el segundo agrega ese control y fue revisado antes de aprobarse.
El cierre exige los 19 gates y comandos de contratos aplicables, dos pasadas completas
por sistema, IDs previos conservados, integraciones nuevas reales y controles
de mutacion pertinentes. Las pruebas Node de Board pueden omitirse unicamente
en la copia Python inicializada que no incluye sus dependencias; en la plantilla
deben ejecutarse y fallar si faltan esas dependencias.

#### Resultado integrado

El PR #171 integró las tres correcciones en `e9689aa` con sus commits
originales. El guard verificó la revisión externa exacta del cambio en
`verify_quality.py` y el CI comprobó la selección del baseline aprobado.
[PR #171](https://github.com/MauricioPerera/KDD/pull/171) ·
[CI de main](https://github.com/MauricioPerera/KDD/actions/runs/42535919312)

La regresión del SHA integrado pasó en Ubuntu y Windows. El corte vigente
reúne los inventarios, la verificación de Pages y los resultados de
rendimiento y complejidad. [Estado verificable de KDD](../../knowledge/estado-actual-kdd.md)

## Procesos, lectores Git y arranque

[Ficha](../../knowledge/audit-quality-cache-onboarding.md)

### Alcance y evidencia inicial

Base: main b041a67429e124951cc6098a5548f18dbf4208b6. El
[CI de ese merge](https://github.com/MauricioPerera/KDD/actions/runs/40416165179)
paso Ubuntu/Windows y dos pasadas con 1444 IDs por sistema. Los defectos
se reprodujeron con Git y procesos reales sin modificar ese main.

La [aprobacion humana](../../knowledge/quality-approval.md) se conserva. Este protocolo no
registra variables, autoriza publicaciones ni modifica protecciones. Los
[limites verificables](../../knowledge/verification-guarantees.md) siguen vigentes.

### P1: ciclo de vida de los checks de producto

El [contrato de contencion](../../knowledge/contracts/quality-process-lifecycle.md) extiende
[verify-quality](../../knowledge/contracts/verify-quality.md). Un check que termina, falla o
agota su timeout debe devolver solo despues de contener y esperar los
descendientes propios observados, antes de comprobar integridad otra vez.
Mantener argv sin shell, cwd, entorno, salida, timeout por check y dos rondas.
No confundir contencion con sandbox o aislamiento frente a codigo hostil.

El runner reutiliza process_tree.py desde el MISMO commit aprobado que la
politica. Leer el blob regular scripts/process_tree.py de ese commit y cargarlo
desde un temporal externo al checkout. No importarlo del candidato, resolver
otro baseline, consultar HEAD como fallback ni depender de un helper vecino
al runner aislado. La API del backend y sus seis archivos aprobados no cambian.
Mantener su gracia compartida de cinco segundos y los limites POSIX/Windows.

Un helper aprobado ausente, con modo Git 120000, directorio o objeto invalido
rechaza antes de ejecutar checks. Se admiten archivos regulares 100644/100755.
Un baseline historico sin ese helper necesita otra referencia revisada para
usar el runner nuevo; los runners historicos fijados conservan su semantica.

La carga se integra en el batch de objetos existente mas una comprobacion
de modo. Preservar el control previo de treinta procesos Git del oraculo de
batching. El temporal se mantiene durante los checks y se libera al terminar.
Un error de contencion/espera/lectura nunca acredita PASS.

Las integraciones nuevas cubren hijos y nietos con readiness real, salida
exitosa, no cero, timeout, vecinos independientes y escritura posterior a la
devolucion. Cubren el runner extraido solo, helpers alterados del checkout,
modos Git y referencias ausentes sin mocks de procesos ni respuestas de Git.
La referencia de cada fixture es sintetica; no aprueba un proyecto real.

Los fixtures antiguos test_verify_quality.py y test_quality_workflow.py
agregan el helper a su repositorio de pruebas y permiten que scripts/ ya exista.
No cambia ningun metodo ni asercion anterior. Esa adaptacion y el sello de
verify-quality requieren revision explicita del baseline propuesto.

### P2: referencias moviles en todos los lectores Git

El [contrato de lectores](../../knowledge/contracts/git-reader-ref-cache.md) completa la
[politica de coste](../../knowledge/task-history-read-cost.md). commit_sha, blobs, paths y
_committed_paths deben resolver de nuevo las referencias moviles durante una
operacion, incluso nombres hexadecimales de la longitud de otro formato Git.
La cache solo reutiliza valores asociados a OIDs completos del formato nativo.

Mantener aislamiento por raiz fisica/repositorio, descarte al terminar o
salir con excepcion, orden de resultados y rechazo de blobs/rutas invalidos.
No cachear fallos ni comprobaciones positivas de modo bajo un alias mutable.
Conservar la cache de ancestros ya corregida y la auditoria completa.
Git decide que nombres identifica como objetos; no inventar SHA a partir de
su forma. SHA-1 y SHA-256 se prueban con repositorios reales.

Conservar los presupuestos anteriores: doce nodos usan como maximo cinco
procesos Git y el piloto de historial no supera 380. No introducir cache de
evidencia ni persistencia entre operaciones. Las pruebas usan Trace2 real.

### P2: una configuracion de onboarding coherente

El [contrato de guia](../../knowledge/contracts/approval-onboarding-consistency.md) alinea
las tres traducciones del README y los nodos canonicos validacion y
verification-guarantees con el [registro externo](../../knowledge/approval-registry.md).
La configuracion nativa usa KDD_APPROVAL_REGISTRY con el arbol exacto y los
SHA revisados. Las dos variables antiguas son resultados de la seleccion,
no una alternativa global de configuracion. Los callers reutilizables
conservan inputs explicitos, sin mezclar ambos modos ni elegir HEAD aprobado.

Enlazar el protocolo en cada entrada de inicio y conservar las instrucciones
de politica propia, revision humana, calidad obligatoria y dos rondas. La guia
generada ya describe el registro y debe seguir coherente. Los documentos
fechados historicos conservan su revision; no se reescribe su evidencia.

Las pruebas crean producto, politica y Git propios, ejecutan el bootstrap
cuando la fuente es la plantilla y consumen los cuerpos Python reales del
workflow resultante. Una fuente ya inicializada no se inicializa otra vez;
los mismos controles de seleccion y calidad siguen ejecutandose, aunque la
fuente ya inicializada no conserve .git. El fixture enumera esa fuente fisica
y crea Git solo para su propio producto; una regresion ejecuta los seis casos
de integracion desde una copia sin repositorio de origen. No hay SKIP de
infraestructura. El registro correcto selecciona y ejecuta los checks reales
dos veces; solo variables antiguas, registro ausente, arbol desconocido
o calidad sin referencia fallan antes de esos checks.

### Secuencia y cierre

1. Congelar contratos, oraculos nuevos y adaptacion minima de fixtures.
2. Registrar fase roja en Windows/Ubuntu y comprobar controles independientes.
3. Presentar SHA y hashes para revision humana antes de implementar.
4. Implementar solo verify_quality.py y task_git.py y actualizar documentacion.
5. Pasar 19 gates, contratos/sellos, Board, SDK y dos suites completas por SO.
   Conservar los 1444 IDs y las aserciones anteriores; agregar los casos nuevos.
6. Una publicacion o cambio de referencia remota necesita su autorizacion
   correspondiente. Workflows, runtime de seis archivos y protecciones no
   cambian en esta correccion.

El cierre exige procesos terminados, lecturas frescas y configuracion utilizable;
un test que falla por entorno o readiness no cuenta como fase roja del defecto.
