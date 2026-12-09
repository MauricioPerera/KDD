"""Run the read-only TASK-006 MCP pilot on local Streamable HTTP."""

import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import re

from catalog import load_catalog


CURRENT_VERSION = "2025-11-25"
VERSIONS = {CURRENT_VERSION, "2025-06-18", "2025-03-26"}
TASK_PATTERN = r"^TASK-[0-9]{3,}$"
COMMIT_PATTERN = r"^[a-f0-9]{40}$"
MAX_REQUEST_BYTES = 64 * 1024
METHODS = {
    "get_contract": ("contract", "Read the public TASK-006 contract summary.",
                     {"task_id": TASK_PATTERN}),
    "get_verification_evidence": ("evidence", "Read both public receipts for an exact TASK-006 commit.",
                                  {"task_id": TASK_PATTERN, "tested_commit": COMMIT_PATTERN}),
}


def _tool_schema(name, description, arguments):
    return {
        "name": name,
        "description": description,
        "annotations": {
            "readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False,
        },
        "inputSchema": {
            "type": "object",
            "properties": {key: {"type": "string", "pattern": pattern} for key, pattern in arguments.items()},
            "required": list(arguments),
            "additionalProperties": False,
        },
    }


def _text_result(data, is_error=False):
    result = {
        "structuredContent": data,
        "content": [{"type": "text", "text": json.dumps(data, separators=(",", ":"))}],
    }
    if is_error:
        result["isError"] = True
    return result


def _error(code, message):
    return {"error": {"code": code, "message": message}}


def _valid_arguments(arguments, patterns):
    if arguments.keys() != patterns.keys():
        return False
    return all(isinstance(arguments[key], str) and re.fullmatch(pattern, arguments[key])
               for key, pattern in patterns.items())


def _call(params, catalog):
    name = params.get("name")
    arguments = params.get("arguments", {})
    if not isinstance(name, str) or not isinstance(arguments, dict):
        return _error(-32602, "Malformed tool call")
    if name not in METHODS:
        return _error(-32602, "Unknown tool")
    section, _, patterns = METHODS[name]
    if not _valid_arguments(arguments, patterns):
        return {"result": _text_result({"code": "invalid_arguments"}, is_error=True)}
    data = catalog[section]
    if any(data[key] != value for key, value in arguments.items()):
        return {"result": _text_result({"code": "not_found"}, is_error=True)}
    return {"result": _text_result(data)}


def _dispatch(method, params, catalog):
    if method == "initialize":
        version = params.get("protocolVersion")
        if not isinstance(version, str):
            return _error(-32602, "Missing protocol version")
        return {"result": {
            "protocolVersion": version if version in VERSIONS else CURRENT_VERSION,
            "serverInfo": {"name": "kdd-public-receipts", "version": "0.1.0"},
            "capabilities": {"tools": {}},
        }}
    if method == "tools/list":
        return {"result": {"tools": [_tool_schema(name, description, fields)
                                     for name, (_, description, fields) in METHODS.items()]}}
    if method == "tools/call":
        return _call(params, catalog)
    if method == "ping":
        return {"result": {}}
    return _error(-32601, "Method not found")


def _rpc_message(message, catalog):
    if not isinstance(message, dict) or message.get("jsonrpc") != "2.0":
        return _error(-32600, "Invalid request")
    method = message.get("method")
    params = message.get("params", {})
    if not isinstance(method, str) or ("id" in message and type(message["id"]) not in (str, int)):
        return _error(-32600, "Invalid request")
    if not isinstance(params, dict):
        return _error(-32602, "Invalid parameters")
    if "id" not in message:
        if method.startswith("notifications/"):
            return None
        return _error(-32600, "Request requires an ID")
    return _dispatch(method, params, catalog)


def _request_id(message):
    if isinstance(message, dict) and type(message.get("id")) in (int, str):
        return message["id"]
    return None


class ReceiptHandler(BaseHTTPRequestHandler):
    timeout = 10

    def log_message(self, format, *args):
        # Requests and arguments are not retained by the pilot.
        pass

    def _respond(self, status, document=None):
        data = b"" if document is None else json.dumps(document, separators=(",", ":")).encode()
        self.send_response(status)
        if document is not None:
            self.send_header("Content-Type", "application/json")
        if status == 405:
            self.send_header("Allow", "GET, POST")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        if data:
            self.wfile.write(data)

    def _boundary(self):
        if "Origin" in self.headers:
            return 403
        if self.path != "/mcp":
            return 404
        if self.headers.get("MCP-Protocol-Version", CURRENT_VERSION) not in VERSIONS:
            return 400
        return None

    def do_GET(self):
        self._respond(self._boundary() or 405)

    def do_DELETE(self):
        self._respond(self._boundary() or 405)

    def do_POST(self):
        boundary = self._boundary()
        if boundary:
            self._respond(boundary)
            return
        lengths = self.headers.get_all("Content-Length", [])
        if len(lengths) != 1 or not re.fullmatch(r"[0-9]{1,5}", lengths[0]):
            self._respond(400)
            return
        length = int(lengths[0])
        if length > MAX_REQUEST_BYTES:
            self._respond(413)
            return
        if self.headers.get_content_type() != "application/json":
            self._respond(415)
            return
        self._receive(length)

    def _receive(self, length):
        try:
            payload = json.loads(self.rfile.read(length).decode("utf-8"))
        except (ValueError, TimeoutError, RecursionError):
            self._respond(400, {"jsonrpc": "2.0", "id": None, **_error(-32700, "Invalid JSON")})
            return
        result = _rpc_message(payload, self.server.catalog)
        if result is None:
            self._respond(202)
        else:
            self._respond(200, {"jsonrpc": "2.0", "id": _request_id(payload), **result})


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--bundle-root", type=Path, required=True)
    parser.add_argument("--port", type=int, default=0)
    args = parser.parse_args()
    try:
        catalog = load_catalog(args.bundle_root)
    except ValueError as error:
        parser.exit(1, str(error) + "\n")
    with ThreadingHTTPServer(("127.0.0.1", args.port), ReceiptHandler) as server:
        server.catalog = catalog
        print(f"http://127.0.0.1:{server.server_port}/mcp", flush=True)
        server.serve_forever()


if __name__ == "__main__":
    main()
