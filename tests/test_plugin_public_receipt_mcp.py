"""Streamable HTTP integrations with an actual Python child and Board receipts."""

from contextlib import contextmanager
import hashlib
import http.client
import json
from pathlib import Path
import queue
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from urllib.parse import urlsplit

from tests.test_plugin_public_receipt_catalog import load_catalog

ROOT = Path(__file__).resolve().parents[1]
SERVER = ROOT / "examples/plugin-remote-mcp/server.py"
RECEIPTS = Path("docs/reports/task-006-board-recovery")
TESTED = "4d9e582711556bd2d4f493412c8bcbddd79c98e1"
EVIDENCE = {"task_id": "TASK-006", "tested_commit": TESTED}
PROTOCOL = "2025-11-25"


class TestPluginPublicReceiptMcp(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.bundle = Path(directory.name)
        shutil.copytree(ROOT / RECEIPTS, self.bundle / RECEIPTS)

    @contextmanager
    def process(self):
        argv = [sys.executable, "-B", str(SERVER), "--bundle-root", str(self.bundle), "--port", "0"]
        with subprocess.Popen(
            argv, cwd=self.bundle, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            text=True, encoding="utf-8",
        ) as child:
            try:
                yield child
            finally:
                if child.poll() is None:
                    child.kill()
                child.wait(timeout=10)

    def first_line(self, child):
        lines = queue.Queue()
        reader = threading.Thread(target=lambda: lines.put(child.stdout.readline()), daemon=True)
        reader.start()
        try:
            return lines.get(timeout=12)
        except queue.Empty:
            self.fail("Server did not respond on stdout")

    @contextmanager
    def listener(self):
        with self.process() as child:
            endpoint = urlsplit(self.first_line(child).strip())
            self.assertEqual(endpoint.scheme, "http")
            self.assertEqual(endpoint.hostname, "127.0.0.1")
            self.assertEqual(endpoint.path, "/mcp")
            self.assertGreater(endpoint.port, 0)
            self.port = endpoint.port
            yield

    def http(self, verb, payload=None, headers=None):
        request_headers = {
            "Accept": "application/json, text/event-stream",
        }
        if not payload or payload.get("method") != "initialize":
            request_headers["MCP-Protocol-Version"] = PROTOCOL
        request_headers.update(headers or {})
        body = None
        if payload is not None:
            body = json.dumps(payload).encode()
            request_headers["Content-Type"] = "application/json"
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=8)
        try:
            connection.request(verb, "/mcp", body=body, headers=request_headers)
            response = connection.getresponse()
            return response.status, response.getheader("Content-Type"), response.read()
        finally:
            connection.close()

    def rpc(self, method, params=None):
        message = {"jsonrpc": "2.0", "id": 41, "method": method}
        if params is not None:
            message["params"] = params
        status, content_type, raw = self.http("POST", message)
        self.assertEqual(status, 200)
        self.assertTrue(content_type.startswith("application/json"))
        body = json.loads(raw)
        self.assertEqual(body["jsonrpc"], "2.0")
        self.assertEqual(body["id"], 41)
        return body

    def initialize(self):
        result = self.rpc("initialize", {
            "protocolVersion": PROTOCOL,
            "capabilities": {},
            "clientInfo": {"name": "kdd-contract-oracle", "version": "1"},
        })["result"]
        self.assertEqual(result["protocolVersion"], PROTOCOL)
        self.assertIn("tools", result["capabilities"])
        self.assertTrue(result["serverInfo"]["name"].strip())
        self.assertTrue(result["serverInfo"]["version"].strip())
        status, _, raw = self.http("POST", {"jsonrpc": "2.0", "method": "notifications/initialized"})
        self.assertEqual((status, raw), (202, b""))

    def call(self, name, arguments):
        return self.rpc("tools/call", {"name": name, "arguments": arguments})

    def structured(self, response, *, is_error=False):
        result = response["result"]
        self.assertIs(result.get("isError", False), is_error)
        data = result["structuredContent"]
        self.assertEqual(len(result["content"]), 1)
        self.assertEqual(result["content"][0]["type"], "text")
        self.assertEqual(json.loads(result["content"][0]["text"]), data)
        return data

    def test_discovery_can_only_advertise_the_two_read_tools(self):
        with self.listener():
            self.initialize()
            self.assertEqual(self.rpc("ping")["result"], {})
            advertised = self.rpc("tools/list")["result"]["tools"]
            self.assertEqual(len(advertised), 2)
            tools = {item["name"]: item for item in advertised}
            self.assertEqual(set(tools), {"get_contract", "get_verification_evidence"})
            for name, fields in (
                ("get_contract", {"task_id"}),
                ("get_verification_evidence", {"task_id", "tested_commit"}),
            ):
                annotations = tools[name]["annotations"]
                self.assertIs(annotations["readOnlyHint"], True)
                self.assertIs(annotations["destructiveHint"], False)
                schema = tools[name]["inputSchema"]
                self.assertEqual(schema["type"], "object")
                self.assertEqual(set(schema["required"]), fields)
                self.assertEqual(set(schema["properties"]), fields)
                self.assertIs(schema["additionalProperties"], False)
                for field in fields:
                    parameter = schema["properties"][field]
                    self.assertEqual(parameter["type"], "string")
                    self.assertIsNotNone(re.fullmatch(parameter["pattern"], EVIDENCE[field]))
                if "tested_commit" in fields:
                    sha = schema["properties"]["tested_commit"]["pattern"]
                    self.assertIsNone(re.fullmatch(sha, TESTED[:7]))
                    self.assertIsNone(re.fullmatch(sha, TESTED.upper()))

    def test_queries_match_published_blobs_and_repeat_without_writes(self):
        before = self.bundle_files()
        with self.listener():
            self.initialize()
            contract = self.structured(self.call("get_contract", {"task_id": "TASK-006"}))
            evidence = self.structured(self.call("get_verification_evidence", EVIDENCE))
            expected = load_catalog(self.bundle)
            self.assertEqual(contract, expected["contract"])
            self.assertEqual(evidence, expected["evidence"])
            self.assertEqual(evidence["tested_commit"], TESTED)
            self.assertEqual([p["platform"] for p in evidence["platforms"]], ["ubuntu", "windows"])
            for row in evidence["platforms"]:
                raw = before[RECEIPTS / (row["platform"] + "-receipt.json")]
                receipt = json.loads(raw)
                self.assertEqual(row["receipt_sha256"], hashlib.sha256(raw).hexdigest())
                self.assertEqual(contract["contract_sha256"], receipt["contract_sha256"])
                self.assertEqual(evidence["recorded_approved_ref"], receipt["approved_ref"])
                self.assertEqual(row["obligations"], 42)
                self.assertEqual(row["passes"], [
                    {"iteration": 1, "executed_by_obligation": 245},
                    {"iteration": 2, "executed_by_obligation": 245},
                ])
                self.assertNotIn("stderr", json.dumps(row))
            self.assertEqual(
                self.structured(self.call("get_verification_evidence", EVIDENCE)), evidence,
            )
        self.assertEqual(self.bundle_files(), before)

    def bundle_files(self):
        return {path.relative_to(self.bundle): path.read_bytes()
                for path in self.bundle.rglob("*") if path.is_file()}

    def test_unknown_task_and_commit_never_fall_back_to_the_demo_receipt(self):
        with self.listener():
            self.initialize()
            for name, args in (
                ("get_contract", {"task_id": "TASK-007"}),
                ("get_verification_evidence", {**EVIDENCE, "tested_commit": "a" * 40}),
            ):
                response = self.call(name, args)
                self.assertIs(response["result"]["isError"], True)
                self.assertEqual(self.structured(response, is_error=True), {"code": "not_found"})

    def test_invalid_arguments_and_other_tools_do_not_return_evidence(self):
        with self.listener():
            self.initialize()
            for args in (
                {"task_id": "TASK-006"},
                {**EVIDENCE, "tested_commit": TESTED[:7]},
                {**EVIDENCE, "source_url": "https://example.invalid/receipt.json"},
            ):
                response = self.call("get_verification_evidence", args)
                self.assertIs(response["result"]["isError"], True)
                self.assertEqual(self.structured(response, is_error=True), {"code": "invalid_arguments"})
            malformed = self.call("get_contract", ["TASK-006"])
            self.assertNotIn("result", malformed)
            self.assertEqual(malformed["error"]["code"], -32602)
            response = self.call("get_task_status", {"task_id": "TASK-006"})
            self.assertNotIn("result", response)
            self.assertIn("error", response)

    def test_transport_rejects_get_stream_when_sse_is_disabled(self):
        with self.listener():
            status, _, _ = self.http("GET")
            self.assertEqual(status, 405)

    def test_transport_rejects_unsupported_origin(self):
        with self.listener():
            message = {
                "jsonrpc": "2.0", "id": 4, "method": "tools/call",
                "params": {"name": "get_verification_evidence", "arguments": EVIDENCE},
            }
            headers = {"Origin": "https://example.invalid"}
            for verb, payload in (("POST", message), ("GET", None)):
                with self.subTest(verb=verb):
                    status, _, _ = self.http(verb, payload, headers)
                    self.assertEqual(status, 403)

    def test_transport_rejects_unsupported_protocol_header(self):
        with self.listener():
            status, _, _ = self.http(
                "POST", {"jsonrpc": "2.0", "id": 4, "method": "ping"},
                {"MCP-Protocol-Version": "1900-01-01"},
            )
            self.assertEqual(status, 400)

    def test_tampered_catalog_never_advertises_a_listener(self):
        path = self.bundle / RECEIPTS / "windows-receipt.json"
        path.write_bytes(path.read_bytes() + b"\n")
        with self.process() as child:
            self.assertEqual(self.first_line(child), "")
            self.assertNotEqual(child.wait(timeout=5), 0)
