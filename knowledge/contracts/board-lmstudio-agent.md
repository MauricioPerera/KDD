---
type: 'Task Contract'
title: 'Adaptador LM Studio para encargos de Board'
description: 'Convertir un encargo efimero de Board en una propuesta local de un archivo.'
tags: ['board', 'agent', 'lmstudio']
task: board-lmstudio-agent
intent: 'Proponer una implementacion del contrato aprobado mediante la API local de LM Studio.'
target: scripts/board_lmstudio_agent.py
signature: 'def main(argv=None)'
test_command: 'python -m unittest tests.test_board_lmstudio_agent'
test_runner: python-unittest
test_scope: infrastructure
test_timeout: 90
tests: tests/test_board_lmstudio_agent.py
tests_sha256: '45ea49915f1482ac9e3e0820d97729a50573c46da02c0b2472b8cc33e6393852'
oracle_files: ['tests/test_board_lmstudio_agent.py', 'tests/__init__.py']
touch_only: ['scripts/board_lmstudio_agent.py']
budget:
  cyclomatic_max: 12
  nesting_max: 4
  lines_max: 100
  params_max: 5
deps_allowed: ['stdlib', 'task_git', 'validate_contracts']
forbids: ['network-outside-loopback', 'model-tool-execution', 'model-controlled-paths']
---

## Intent

Reutilizar el [encargo efimero de Board](board-ephemeral-assignment.md) como
entrada a la API local de LM Studio. El coordinador conserva la integracion
por SHA y la [aceptacion](board-lmstudio-acceptance.md).

## Interface

- El operador configura `KDD_BOARD_AGENT_ARGV` como
  `[PYTHON_ABSOLUTO, ADAPTADOR_ABSOLUTO, "--model", "thinkingmachines/inkling-2-mini"]`.
  Admite `--port` entero de 1 a 65535 y usa 1234 por defecto.
  Consume exactamente el sufijo de argumentos actual de Board y su JSON v1 por stdin.
  Si el objetivo depende de un auxiliar, permite exactamente un archivo con
  `--context-file RUTA` y `--context-sha256 SHA256`. La ruta debe figurar en
  `oracle_files` y la huella debe coincidir con los bytes. Las dos opciones
  proceden del operador.
- Lee del checkout aislado el contrato fijado por `contract_sha256`.
  Reutiliza el frontmatter KDD. Requiere un `target` existente y una ruta
  `tests` sellada. El target debe estar autorizado literalmente en ambos
  `touch_only`, el del contrato y el del paquete. Conserva los demas archivos.
- Emite un POST a `http://127.0.0.1:PUERTO/v1/chat/completions`. Usa el modelo
  fijado, `stream: false` y `max_tokens` entre 1 y 4096. Envia dos mensajes
  `system` y `user`. El contenido de usuario es un objeto JSON serializado
  con `task_id`, `target`, `contract`, `source` y `oracle` como strings.
  Cuando el operador fija el auxiliar, agrega `context`, un objeto con
  `path`, `sha256` y `content` correspondientes al auxiliar verificado.
- Lee una sola respuesta terminada del modelo solicitado. Su contenido es un
  objeto JSON con dos strings, `path` igual al target autorizado y `content`
  con el reemplazo completo. Rechaza claves duplicadas y datos ambiguos.
  Solo el adaptador materializa el reemplazo. Sale con 0 tras escribirlo.
  Las entradas invalidas, respuestas invalidas y los fallos HTTP salen con 2
  y, respectivamente, `LMSTUDIO_INPUT`, `LMSTUDIO_RESPONSE` o `LMSTUDIO_HTTP`
  en stderr. Los errores excluyen el prompt, la respuesta y las credenciales.

## Invariants

- Solo loopback directo, sin proxy, redireccion, herramientas ni reintentos.
  El checkout recibe texto del modelo mediante una escritura validada.
  El adaptador no ejecuta comandos, pruebas o codigo de la propuesta.
- Rutas canonicas relativas de archivos UTF-8 regulares. Rechazar directorios,
  enlaces, rutas privadas, el oraculo o contrato como target y hashes
  invalidos. Verificar el contrato con los bytes del paquete, y el oraculo
  con el sello KDD normalizado a LF antes de enviar HTTP.
- Limitar tamanos de stdin, archivos y respuesta y acotar la espera HTTP.
  Ante rechazo, conservar el target. No incorporar el vault, el entorno ni
  los tokens en el mensaje. La sesion comienza con los dos mensajes nuevos.

## Examples

- El agente devuelve el reemplazo completo de un unico target aprobado.
- Una propuesta que apunta a `tests/` falla antes de escribirla.

## Do / Don't

Reutilizar la frontera de checkout y la comprobacion de ruta de KDD. El
resultado del modelo es una propuesta, con aplicacion limitada al checkout.

## Tests

Subprocesos Python y servidor HTTP local real. Contrastar cuerpo y rutas del
POST, huellas, aislamiento de secretos, manejo de proxy y redireccion,
integridad del oraculo y rechazos sin escritura. El ensayo con Inkling
real se ejecuta aparte del CI.

## Constraints

Conservar la provision y el transporte del backend Codex habitual. El alcance
inicial cubre una ruta de producto existente y la prueba primaria sellada.
El ejecutor de aceptacion comprueba la matriz y los auxiliares aprobados.

PARAR y reportar si se necesita ampliar el perimetro o conectar a otra interfaz.
