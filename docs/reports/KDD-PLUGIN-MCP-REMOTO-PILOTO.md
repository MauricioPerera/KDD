# Consulta de recibos de KDD desde Codex

El [PR #239](https://github.com/MauricioPerera/KDD/pull/239) incorporó un servidor
MCP con dos herramientas de solo lectura. Codex pudo consultar la ficha del
contrato y el resultado histórico de TASK-006 del banco de regresiones web.
El transporte fue **Streamable HTTP sobre loopback**. El endpoint HTTPS público,
el ZIP con MCP y la revisión del directorio de Codex quedan pendientes de
verificación. [Contrato del servidor](../../knowledge/contracts/plugin-public-receipt-mcp.md) · [Catálogo](../../knowledge/contracts/plugin-public-receipt-catalog.md)

## Consulta desde Codex

La prueba usó Codex 0.144.1 en Windows sobre la implementación
[`660cf7f`](https://github.com/MauricioPerera/KDD/commit/660cf7fd4c30f2175ad9e7831887a8a8ef5509c6).
El cliente inició un hilo efímero en `codex app-server`, descubrió las
herramientas con `mcpServerStatus/list` y las invocó mediante
`mcpServer/tool/call`. La primera conexión agotó la espera mientras Codex
cargaba otros MCP configurados. La consulta completó con una configuración
por proceso para el piloto. [Servidor probado](https://github.com/MauricioPerera/KDD/blob/660cf7fd4c30f2175ad9e7831887a8a8ef5509c6/examples/plugin-remote-mcp/server.py)

Para repetir la consulta, ejecuta desde la raíz del checkout:

```text
python -B examples/plugin-remote-mcp/server.py --bundle-root . --port 0
```

Registra en Codex la URL `http://127.0.0.1:PUERTO/mcp` que imprime el servidor.
En el ensayo se usó el nombre `kdd_receipt_pilot`. Usa estos argumentos:

| Herramienta | Argumentos | Resultado observado |
| --- | --- | --- |
| `get_contract` | `{"task_id":"TASK-006"}` | Ficha con las huellas del contrato y del oráculo. Resume el vínculo del ZIP con el commit aceptado y las dos instalaciones limpias antes de activarlo. |
| `get_verification_evidence` | `{"task_id":"TASK-006","tested_commit":"4d9e582711556bd2d4f493412c8bcbddd79c98e1"}` | Dos recibos proyectados con las huellas, enlaces y resultados de ambas pasadas por obligación. |
| `get_verification_evidence` | `TASK-006` y otro SHA completo, válido y ausente del catálogo | `isError: true` con `{"code":"not_found"}`. |

El SHA `4d9e582711556bd2d4f493412c8bcbddd79c98e1` identifica el commit probado
del **banco**. Los enlaces de los recibos fijan el SHA de **KDD** que publica
sus bytes, `8766a14e6fef08a465a607346fb58703ee5291b0`. Codex devolvió la
referencia aprobada histórica del banco,
`ef416b5d264d6ad480df55fa6b5f9c56611a3516`, y la consulta cotejó las huellas con
los dos archivos originales.

| Sistema | SHA-256 del recibo original | Aceptación histórica | Fuente |
| --- | --- | --- | --- |
| Ubuntu | `806b37f5e46dbc10914a13b8ef8109f6cf8b935c9655ec2513224e600acf6092` | 42 obligaciones, dos pasadas de 245 ejecuciones acumuladas cada una | [Recibo](https://github.com/MauricioPerera/KDD/blob/8766a14e6fef08a465a607346fb58703ee5291b0/docs/reports/task-006-board-recovery/ubuntu-receipt.json) |
| Windows | `9049a074d33ec0fcf8e60c0c82de736e58fb260b61f0ee9efaec9852b4c805f8` | 42 obligaciones, dos pasadas de 245 ejecuciones acumuladas cada una | [Recibo](https://github.com/MauricioPerera/KDD/blob/8766a14e6fef08a465a607346fb58703ee5291b0/docs/reports/task-006-board-recovery/windows-receipt.json) |

Cada recibo registra además siete casos del oráculo de la tarea. Las 245
ejecuciones de cada pasada suman casos por obligación y pueden repetir un
ID. El servidor coteja ambos archivos antes de iniciar y devuelve solo los
campos del catálogo. Consultar el recibo tampoco vuelve a ejecutar el
banco ni emite una aprobación. [Evidencia del cierre y de la recuperación](KDD-BANCO-REGRESIONES-LECCIONES.md)

## Verificación en main tras el PR #239

El PR se fusionó en `15a07501c65e8ca1eb90d15219d219b977afb1a6` con sus tres
commits originales tras la aprobación de Entire Gates. El [baseline
`1507450`](https://github.com/MauricioPerera/KDD/commit/1507450492884e93a36aa71613bacbf4e045de06)
fijó los contratos y los oráculos antes de la implementación.
[Entire Gates](https://entire.com/gh/mauricioperera/-/trails/103/changes/KDD/101) · [Merge en main](https://github.com/MauricioPerera/KDD/commit/15a07501c65e8ca1eb90d15219d219b977afb1a6)

- **CI.** Dos pasadas en Ubuntu y dos en Windows sobre el merge, todas con los
  mismos **2.822 IDs** y cero fallos o errores. La primera pasada registró
  cobertura de líneas de **72,40 % en Ubuntu** y **74,37 % en Windows**.
  El post-init de Windows completó las dos particiones en una ventana común
  de **314 s** frente al límite de **600 s** con el runtime `39e402e`.
  [CI de main](https://github.com/MauricioPerera/KDD/actions/runs/48324071824)
- **Pages.** El despliegue del mismo SHA validó los inventarios de ambos
  sistemas. El sitio público respondió HTTP 200 y mostró los 2.822 casos con
  un enlace al CI de ese SHA.
  [Despliegue](https://github.com/MauricioPerera/KDD/actions/runs/48332826708) · [Sitio público](https://mauricioperera.github.io/KDD/)
