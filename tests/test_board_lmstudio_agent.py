"""Exercise the LM Studio Board adapter as a real process over loopback HTTP."""

import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import unittest


ADAPTER = Path(__file__).resolve().parents[1] / "scripts" / "board_lmstudio_agent.py"
MODEL = "thinkingmachines/inkling-2-mini"
TARGET = "src/example.py"
ORACLE = "tests/test_example.py"
CONTEXT = "src/schema.py"
SCHEMA = "RESULT = 'double'\n"
CONTRACT = "knowledge/contracts/local-example.md"
SOURCE = "def double(value):\n    return value\n"
FIXED = "def double(value):\n    return value * 2\n"
TEST = "assert double(3) == 6\n"
CANARY = "fixture-only-lmstudio-canary"
BOARD_ARGS = [
    "--ask-for-approval", "never", "exec", "--ephemeral", "--skip-git-repo-check",
    "--ignore-user-config", "--sandbox", "workspace-write", "--json", "-",
]


def sha(data):
    return hashlib.sha256(data).hexdigest()


class TestBoardLmStudioAgent(unittest.TestCase):
    def setUp(self):
        self.area = tempfile.TemporaryDirectory(prefix="kdd-lmstudio-")
        self.addCleanup(self.area.cleanup)
        self.root = Path(self.area.name).resolve() / "work"
        self.write(TARGET, SOURCE)
        self.write(ORACLE, TEST)
        self.write(CONTEXT, SCHEMA)
        self.options = []
        self.write(".env.local", CANARY)
        self.contract = (
            "---\ntype: 'Task Contract'\ntitle: 'Example'\n"
            f"target: {TARGET}\ntests: {ORACLE}\ntests_sha256: '{sha(TEST.encode())}'\n"
            f"touch_only: ['{TARGET}']\n"
            f"oracle_files: ['{ORACLE}', '{CONTEXT}']\n---\nReturn twice the value.\n"
        )
        self.write(CONTRACT, self.contract)
        self.packet = {
            "schema_version": 1, "assignment_id": "f" * 32,
            "task_id": "TASK-001", "approved_ref": "a" * 40, "branch_base": "b" * 40,
            "contract_path": CONTRACT, "contract_sha256": sha(self.contract.encode()),
            "touch_only": [TARGET], "test_command": "python -m unittest tests/test_example.py",
            "instruction": "Implement the approved contract in this isolated checkout.",
        }
        self.requests = []
        self.status = 200
        self.reply = self.chat(json.dumps({"path": TARGET, "content": FIXED}))
        self.headers = {}
        case = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                body = self.rfile.read(int(self.headers["Content-Length"]))
                case.requests.append((self.path, dict(self.headers), json.loads(body)))
                self.send_response(case.status)
                self.send_header("Content-Type", "application/json")
                for name, value in case.headers.items():
                    self.send_header(name, value)
                self.end_headers()
                self.wfile.write(case.reply)

            def do_GET(self):
                case.requests.append((self.path, dict(self.headers), {}))
                self.send_error(404)

            def log_message(self, *args):
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        thread = threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.02})
        thread.start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(thread.join)
        self.addCleanup(self.server.shutdown)

    def write(self, relative, content):
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content.encode("utf-8"))

    def chat(self, content, model=MODEL, finish="stop"):
        return json.dumps({"model": model, "choices": [{
            "message": {"role": "assistant", "content": content}, "finish_reason": finish,
        }]}).encode("utf-8")

    def run_adapter(self):
        proxy = "http://127.0.0.1:1"
        env = {**os.environ, "KDD_BOARD_TOKEN": CANARY, "HTTP_PROXY": proxy,
               "HTTPS_PROXY": proxy, "ALL_PROXY": proxy, "NO_PROXY": "",
               "http_proxy": proxy, "https_proxy": proxy, "all_proxy": proxy, "no_proxy": ""}
        result = subprocess.run(
            [sys.executable, "-B", str(ADAPTER), "--model", MODEL,
             "--port", str(self.server.server_port), *self.options, *BOARD_ARGS],
            cwd=self.root, env=env, input=json.dumps(self.packet), capture_output=True,
            encoding="utf-8", timeout=20,
        )
        self.assertNotIn(CANARY, result.stdout + result.stderr)
        return result

    def fails(self, code, calls):
        result = self.run_adapter()
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertIn(code, result.stderr)
        self.assertEqual(len(self.requests), calls)
        self.assertEqual((self.root / TARGET).read_bytes(), SOURCE.encode())
        self.assertEqual((self.root / ORACLE).read_bytes(), TEST.encode())
        self.assertEqual((self.root / ".env.local").read_bytes(), CANARY.encode())

    def test_uses_pinned_contract_source_and_oracle_with_direct_loopback(self):
        result = self.run_adapter()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(len(self.requests), 1)
        route, headers, body = self.requests[0]
        self.assertEqual(route, "/v1/chat/completions")
        self.assertNotIn("Authorization", headers)
        self.assertNotIn("Cookie", headers)
        self.assertEqual(body["model"], MODEL)
        self.assertIs(body["stream"], False)
        self.assertNotIn("tools", body)
        self.assertNotIn("functions", body)
        self.assertIs(type(body["max_tokens"]), int)
        self.assertLessEqual(1, body["max_tokens"])
        self.assertLessEqual(body["max_tokens"], 4096)
        self.assertEqual([row["role"] for row in body["messages"]], ["system", "user"])
        self.assertEqual(json.loads(body["messages"][1]["content"]), {
            "task_id": "TASK-001", "target": TARGET, "contract": self.contract,
            "source": SOURCE, "oracle": TEST,
        })
        self.assertNotIn(CANARY, json.dumps(body))
        self.assertEqual((self.root / TARGET).read_bytes(), FIXED.encode())
        self.assertEqual((self.root / ORACLE).read_bytes(), TEST.encode())
        self.assertEqual((self.root / CONTRACT).read_bytes(), self.contract.encode())

    def select_context(self, path, content):
        self.options = ["--context-file", path, "--context-sha256", sha(content.encode())]

    def test_sends_exact_operator_pinned_auxiliary_oracle(self):
        self.select_context(CONTEXT, SCHEMA)
        result = self.run_adapter()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(len(self.requests), 1)
        package = json.loads(self.requests[0][2]["messages"][1]["content"])
        self.assertEqual(package["context"], {
            "path": CONTEXT, "sha256": sha(SCHEMA.encode()), "content": SCHEMA,
        })
        self.assertEqual((self.root / CONTEXT).read_bytes(), SCHEMA.encode())
        self.assertEqual((self.root / TARGET).read_bytes(), FIXED.encode())

    def test_rejects_auxiliary_context_outside_the_approved_inventory(self):
        self.write("src/other.py", SCHEMA)
        self.select_context("src/other.py", SCHEMA)
        self.fails("LMSTUDIO_INPUT", 0)

    def test_rejects_auxiliary_context_with_mismatched_hash(self):
        self.select_context(CONTEXT, "not the authoritative schema")
        self.fails("LMSTUDIO_INPUT", 0)

    def test_rejects_contract_hash_drift_before_http(self):
        self.packet["contract_sha256"] = "0" * 64
        self.fails("LMSTUDIO_INPUT", 0)

    def test_rejects_primary_oracle_drift_before_http(self):
        self.write(ORACLE, TEST.replace("== 6", "== 3"))
        result = self.run_adapter()
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertIn("LMSTUDIO_INPUT", result.stderr)
        self.assertEqual(self.requests, [])
        self.assertEqual((self.root / TARGET).read_bytes(), SOURCE.encode())

    def test_rejects_unapproved_target_before_http(self):
        self.packet["touch_only"] = ["src/other.py"]
        self.fails("LMSTUDIO_INPUT", 0)

    def allow_target(self, relative):
        text = self.contract.replace(f"target: {TARGET}", f"target: {relative}")
        text = text.replace(f"touch_only: ['{TARGET}']", f"touch_only: ['{relative}']")
        self.write(CONTRACT, text)
        self.packet["contract_sha256"] = sha(text.encode())
        self.packet["touch_only"] = [relative]

    def test_target_must_also_be_authorized_by_the_contract(self):
        revised = self.contract.replace(f"touch_only: ['{TARGET}']", "touch_only: ['src/other.py']")
        self.write(CONTRACT, revised)
        self.packet["contract_sha256"] = sha(revised.encode())
        self.fails("LMSTUDIO_INPUT", 0)

    def test_rejects_private_target_even_if_listed(self):
        self.allow_target(".env.local")
        self.fails("LMSTUDIO_INPUT", 0)

    def test_rejects_oracle_as_target_even_if_listed(self):
        self.allow_target(ORACLE)
        self.fails("LMSTUDIO_INPUT", 0)

    def test_rejects_contract_as_target_even_if_listed(self):
        self.allow_target(CONTRACT)
        self.fails("LMSTUDIO_INPUT", 0)

    def test_rejects_noncanonical_alias_even_if_listed(self):
        self.allow_target("src//example.py")
        self.fails("LMSTUDIO_INPUT", 0)

    def test_rejects_hardlink_before_http(self):
        source = Path(self.area.name) / "other.py"
        source.write_bytes(SOURCE.encode())
        target = self.root / TARGET
        target.unlink()
        os.link(source, target)
        self.fails("LMSTUDIO_INPUT", 0)
        self.assertEqual(source.read_bytes(), SOURCE.encode())

    def test_rejects_truncated_response_even_with_valid_json(self):
        self.reply = self.chat(json.dumps({"path": TARGET, "content": FIXED}), finish="length")
        self.fails("LMSTUDIO_RESPONSE", 1)

    def test_rejects_response_for_oracle_path(self):
        self.reply = self.chat(json.dumps({"path": ORACLE, "content": "assert True\n"}))
        self.fails("LMSTUDIO_RESPONSE", 1)

    def test_rejects_ambiguous_output(self):
        self.reply = self.chat('{"path":"' + ORACLE + '","path":"' + TARGET
                               + '","content":"invalid"}')
        self.fails("LMSTUDIO_RESPONSE", 1)

    def test_rejects_wrong_model(self):
        self.reply = self.chat(json.dumps({"path": TARGET, "content": FIXED}), model="other-model")
        self.fails("LMSTUDIO_RESPONSE", 1)

    def test_refuses_redirect_and_preserves_files(self):
        self.status = 302
        self.headers["Location"] = f"http://127.0.0.1:{self.server.server_port}/redirected"
        self.reply = json.dumps({"error": CANARY}).encode("utf-8")
        self.fails("LMSTUDIO_HTTP", 1)


if __name__ == "__main__":
    unittest.main()
