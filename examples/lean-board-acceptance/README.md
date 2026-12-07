# Lean y el cierre con aceptación de Board

El [contrato](contracts/board-lean-closure.md) aplica Lean 4.36.0 a las tareas Git que declaran una política de aceptación. KDD fija la regla y su oráculo por Git. Lean comprueba la equivalencia entre el veredicto ejecutable y la regla declarada para todo valor de los tipos del modelo.

## Qué comprueba

[Spec.lean](Spec.lean) exige el SHA probado, el baseline, la huella de la política, un único padre para el cierre y todas las obligaciones esperadas con dos pasadas de inventario idéntico. [Closure.lean](Closure.lean) decide esa regla. [Proofs.lean](Proofs.lean) verifica la equivalencia y permite solo los axiomas estándar de Lean en su demostración. [Manual de Lean sobre comprobación de axiomas](https://lean-lang.org/doc/reference/4.36.0/Axioms/)

El cotejo de integración usa Board, HTTP autenticado y Git reales sobre un proyecto temporal. La prueba lee la política desde su commit aprobado y coteja con ella el recibo publicado. Tras una solicitud obsoleta y un fallo de política, un reintento ejecuta dos pasadas para cada una de las seis filas esperadas. Board muestra el cierre y el modelo Lean acepta su recibo. La ruta de evidencia admite el recibo reordenado con su nueva huella y rechaza una fila de presupuesto que pierde la segunda pasada.

La demostración formal cubre los valores de las estructuras del modelo. La integración comprueba cómo se obtienen esos valores de una ejecución concreta de Board. El fixture reutiliza la prueba de política en cinco filas y observa el SHA y el número de ejecuciones reales.

[Informe del piloto y evidencia del PR #235](../../docs/reports/KDD-LEAN-BOARD-PILOTO.md)

## Repetir el piloto

Instalar Node.js 24, Python, Git y la [distribución de Lean 4.36.0](https://github.com/leanprover/lean4/releases/tag/v4.36.0). El archivo [lean-toolchain](lean-toolchain) fija la versión. El oráculo coteja también el commit de la distribución de Lean. KDD_LEAN_BIN identifica el directorio bin real que contiene lean o lean.exe. KDD_PYTHON puede indicar el intérprete que usará Board.

Desde la raíz de KDD en Ubuntu.

~~~bash
export KDD_LEAN_BIN=/ruta/lean-4.36.0-linux/bin
npm ci --prefix tools/kdd-board --ignore-scripts
python3 scripts/validate_contracts.py examples/lean-board-acceptance/contracts
node --test examples/lean-board-acceptance/closure.test.mjs
~~~

Desde la raíz de KDD en Windows.

~~~powershell
$env:KDD_LEAN_BIN = 'C:\ruta\lean-4.36.0-windows\bin'
npm ci --prefix tools/kdd-board --ignore-scripts
python scripts/validate_contracts.py examples/lean-board-acceptance/contracts
node --test examples/lean-board-acceptance/closure.test.mjs
~~~

Para verificar la repetibilidad, ejecutar el comando de pruebas dos veces por plataforma. La salida registra el SHA probado, el cierre, la huella del recibo, los códigos HTTP de calibración y los 21 veredictos. Las observaciones y los módulos compilados usan directorios temporales. El piloto se ejecuta a demanda.
