---
type: 'Task Contract'
title: 'Consulta remota de evidencia KDD por MCP'
description: 'Publicar dos herramientas de consulta sobre el catalogo publico del piloto.'
tags: ['plugin', 'mcp', 'evidence']
task: plugin-public-receipt-mcp
intent: 'Servir evidencia historica de TASK-006 mediante dos herramientas MCP de solo lectura.'
target: examples/plugin-remote-mcp/server.py
signature: 'main() -> None'
test_command: 'python -m unittest tests.test_plugin_public_receipt_mcp'
test_runner: python-unittest
test_timeout: 90
budget:
  cyclomatic_max: 12
  nesting_max: 4
tests: tests/test_plugin_public_receipt_mcp.py
tests_sha256: 'f000060e97a98fdb943f8e5e05e9b6156bc0cb99f1115f1ac402d74cbc858b7b'
oracle_files: ['tests/test_plugin_public_receipt_mcp.py', 'tests/test_plugin_public_receipt_catalog.py', 'tests/__init__.py', 'docs/reports/task-006-board-recovery/.gitattributes', 'docs/reports/task-006-board-recovery/ubuntu-receipt.json', 'docs/reports/task-006-board-recovery/windows-receipt.json']
touch_only: ['examples/plugin-remote-mcp/server.py']
deps_allowed: ['stdlib', 'catalog']
forbids: ['subprocess', 'llm']
---

## Intent

Exponer el [catalogo](plugin-public-receipt-catalog.md) a clientes MCP.
Este piloto local comprueba el transporte remoto y sus datos. El HTTPS
publico, el dominio y el ZIP del directorio corresponden a otra entrega.

## Interface

`python -B examples/plugin-remote-mcp/server.py --bundle-root DIR --port 0`
escucha en `127.0.0.1`. La primera linea de stdout es
`http://127.0.0.1:PUERTO/mcp` con el puerto ya reservado. Salir con codigo
distinto de cero sin anunciar un endpoint si el catalogo no es valido.

El endpoint usa [MCP Streamable HTTP](https://modelcontextprotocol.io/specification/2025-11-25/basic/transports),
JSON-RPC 2.0, sin sesiones ni SSE. Admite inicializacion MCP `2025-11-25`
sin encabezado de version y devuelve `serverInfo` con nombre y version.
Un encabezado `MCP-Protocol-Version` no soportado recibe HTTP 400.
Admite
`notifications/initialized` (HTTP 202 sin cuerpo) y `ping`. `GET /mcp`
responde 405 si no ofrece SSE. Rechazar con 403 los `Origin` presentes
en este perfil sin origen de navegador; sin `Origin` el cliente nativo
puede consultar. `tools/list` publica exactamente estas dos herramientas
con `readOnlyHint: true`, `destructiveHint: false` y esquemas de tipo
objeto cerrados. Cada argumento anuncia tipo string y un patron que
admite el ID o SHA documentado. El del SHA excluye abreviaturas y mayusculas.

| Herramienta | Argumentos requeridos | Resultado estructurado |
| --- | --- | --- |
| `get_contract` | `task_id` | `contract` del catalogo |
| `get_verification_evidence` | `task_id`, `tested_commit` completo de 40 hex minusculos | `evidence` del catalogo |

Ambas devuelven `structuredContent` y exactamente un elemento de texto JSON
equivalente. El resultado exitoso omite `isError` o lo fija en false.
Una tarea o commit valido pero ausente devuelve `isError: true` y solo
`{"code":"not_found"}` en `structuredContent`. Argumentos que sean un
objeto pero incumplan el esquema devuelven `isError: true` con solo
`{"code":"invalid_arguments"}`. Un mensaje `tools/call` mal formado devuelve
error JSON-RPC `-32602`. Una herramienta desconocida devuelve un error
JSON-RPC sin ficha ni recibo.

## Invariants

- Solo TASK-006 y el SHA del banco `4d9e582711556bd2d4f493412c8bcbddd79c98e1`.
  No aceptar ruta, URL, token, comandos ni acceso a repositorios del usuario.
- Cargar y comprobar ambos recibos antes de servir. Una consulta solo lee
  la proyeccion aprobada, no escribe en disco ni intercambia datos con
  servicios externos. Sin autorizacion, aprobacion, cambios en Git o Board.
- Como consulta publica, el servidor no solicita identidad, login, secretos
  ni telemetria. El futuro alojamiento declarara cuales registros conserva.

## Examples

- `get_verification_evidence` con el SHA completo devuelve dos plataformas.
- Una abreviatura del mismo SHA se rechaza como argumento invalido.

## Do / Don't

- DO publicar los esquemas de las dos operaciones de lectura.
- DON'T convertir campos de solicitud en rutas, URL o nombres de comandos.

## Tests

Subproceso Python y conexion TCP reales. Cotejar respuestas con ambos
recibos originales, comprobar herramientas, entradas invalidas, lectura
repetible, rechazo de catalogo alterado y frontera del origen HTTP.

## Constraints

El piloto preserva la skill, el MCP local por stdio, el lock del validador
y los workflows existentes. Cualquier dependency de servidor que se adopte
mas adelante requiere un entorno aislado y una revision de su pin antes
de incorporar la dependencia a este alcance.

PARAR y reportar si el piloto requiere ejecutar pruebas del banco o cambiar la aprobacion humana.
