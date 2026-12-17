import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from ravaka_ledger.events import Ledger

ROOT = Path(__file__).resolve().parents[1]


class MCPClient:
    """Minimal stdio client that talks to a real server subprocess."""

    def __init__(self, ledger_path: Path):
        env = dict(os.environ)
        env["PYTHONPATH"] = str(ROOT) + os.pathsep + env.get("PYTHONPATH", "")
        self.proc = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "ravaka_ledger.mcp",
                "--ledger",
                str(ledger_path),
            ],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            cwd=str(ROOT),
            env=env,
        )
        self._next_id = 0

    def __enter__(self) -> "MCPClient":
        return self

    def __exit__(self, *exc_info) -> None:
        self.close()

    def request(self, method: str, params: dict | None = None) -> dict:
        self._next_id += 1
        message: dict = {"jsonrpc": "2.0", "id": self._next_id, "method": method}
        if params is not None:
            message["params"] = params
        self.proc.stdin.write(json.dumps(message) + "\n")
        self.proc.stdin.flush()
        line = self.proc.stdout.readline()
        if not line:
            stderr = self.proc.stderr.read() if self.proc.stderr else ""
            raise AssertionError(f"server closed stdout; stderr={stderr!r}")
        return json.loads(line)

    def notify(self, method: str, params: dict | None = None) -> None:
        message: dict = {"jsonrpc": "2.0", "method": method}
        if params is not None:
            message["params"] = params
        self.proc.stdin.write(json.dumps(message) + "\n")
        self.proc.stdin.flush()

    def initialize(self) -> dict:
        response = self.request(
            "initialize",
            {
                "protocolVersion": "2025-06-18",
                "capabilities": {},
                "clientInfo": {"name": "test-client", "version": "1.0"},
            },
        )
        self.notify("notifications/initialized")
        return response

    def call_tool(self, name: str, arguments: dict | None = None) -> dict:
        response = self.request(
            "tools/call", {"name": name, "arguments": arguments or {}}
        )
        self.assert_no_rpc_error(response)
        return response["result"]

    def read_resource(self, uri: str) -> dict:
        response = self.request("resources/read", {"uri": uri})
        self.assert_no_rpc_error(response)
        return response["result"]

    @staticmethod
    def assert_no_rpc_error(response: dict) -> None:
        if "error" in response:
            raise AssertionError(f"unexpected JSON-RPC error: {response['error']}")

    def close(self) -> None:
        if self.proc.poll() is None:
            try:
                self.proc.stdin.close()
            except OSError:
                pass
            try:
                self.proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self.proc.kill()
                self.proc.wait(timeout=5)
        if self.proc.stderr:
            self.proc.stderr.read()
            self.proc.stderr.close()
        if self.proc.stdout:
            self.proc.stdout.close()


def text_of(result: dict) -> str:
    return result["content"][0]["text"]


class MCPProtocolTest(unittest.TestCase):
    def test_handshake_lists_tools_and_resources(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "ledger.jsonl"
            with MCPClient(path) as client:
                init = client.initialize()
                MCPClient.assert_no_rpc_error(init)
                result = init["result"]
                self.assertEqual(result["protocolVersion"], "2025-06-18")
                self.assertEqual(result["serverInfo"]["name"], "ravaka-ledger")
                self.assertIn("tools", result["capabilities"])
                self.assertIn("resources", result["capabilities"])
                self.assertIn("ledger_read", result["instructions"])

                # notifications/initialized produced no reply; ping still aligns.
                pong = client.request("ping")
                self.assertEqual(pong["result"], {})

                tools = client.request("tools/list")["result"]["tools"]
                names = {tool["name"] for tool in tools}
                self.assertEqual(
                    names,
                    {
                        "ledger_append",
                        "ledger_read",
                        "ledger_verify",
                        "ledger_receipt",
                    },
                )
                for tool in tools:
                    self.assertEqual(tool["inputSchema"]["type"], "object")
                append_schema = next(
                    tool for tool in tools if tool["name"] == "ledger_append"
                )["inputSchema"]
                self.assertEqual(set(append_schema["required"]), {"kind", "content"})

                resources = client.request("resources/list")["result"]["resources"]
                self.assertEqual([r["uri"] for r in resources], ["ledger://current"])
                templates = client.request("resources/templates/list")["result"][
                    "resourceTemplates"
                ]
                self.assertEqual(
                    [t["uriTemplate"] for t in templates],
                    ["ledger://event/{event_id}"],
                )

    def test_unknown_methods_and_tools_are_errors_without_crashing(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "ledger.jsonl"
            with MCPClient(path) as client:
                client.initialize()
                unknown_method = client.request("does/not/exist")
                self.assertEqual(unknown_method["error"]["code"], -32601)

                client.notify("notifications/unknown")
                self.assertEqual(client.request("ping")["result"], {})

                unknown_tool = client.request(
                    "tools/call", {"name": "nope", "arguments": {}}
                )
                self.assertEqual(unknown_tool["error"]["code"], -32602)

                missing = client.call_tool("ledger_append", {"kind": "user"})
                self.assertTrue(missing["isError"])
                self.assertIn("content", text_of(missing))

                bad_meta = client.call_tool(
                    "ledger_append",
                    {"kind": "note", "content": "x", "meta": ["not", "an", "object"]},
                )
                self.assertTrue(bad_meta["isError"])


class MCPLedgerTest(unittest.TestCase):
    def test_append_read_verify_and_receipt(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "ledger.jsonl"
            with MCPClient(path) as client:
                client.initialize()

                first = client.call_tool(
                    "ledger_append",
                    {
                        "kind": "user",
                        "content": "Retry window is 37 seconds.\nEscalate after 3 tries.",
                        "source": "user",
                    },
                )
                self.assertFalse(first["isError"])
                first_payload = json.loads(text_of(first))
                self.assertEqual(first_payload["event_id"], "E000001")
                self.assertEqual(first_payload["lines"], 2)
                self.assertEqual(len(first_payload["hash"]), 64)

                second = client.call_tool(
                    "ledger_append",
                    {"kind": "assistant", "content": "Noted."},
                )
                second_payload = json.loads(text_of(second))
                self.assertEqual(second_payload["event_id"], "E000002")
                self.assertEqual(second_payload["prev_hash"], first_payload["hash"])

                transcript = text_of(client.call_tool("ledger_read"))
                self.assertIn("[E000001]", transcript)
                self.assertIn("L1: Retry window is 37 seconds.", transcript)
                self.assertIn("L2: Escalate after 3 tries.", transcript)
                self.assertIn("[E000002]", transcript)
                self.assertIn("2 event(s)", transcript)
                self.assertIn("hash chain intact", transcript)

                sliced = text_of(
                    client.call_tool(
                        "ledger_read", {"start_event": 2, "end_event": 2}
                    )
                )
                self.assertNotIn("Retry window", sliced)
                self.assertIn("[E000002]", sliced)
                self.assertIn("showing E000002–E000002 (1 of 2 event(s))", sliced)

                verified = client.call_tool("ledger_verify")
                self.assertFalse(verified["isError"])
                verified_payload = json.loads(text_of(verified))
                self.assertTrue(verified_payload["ok"])
                self.assertEqual(verified_payload["events"], 2)
                self.assertEqual(verified_payload["last_hash"], second_payload["hash"])

                receipt = client.call_tool(
                    "ledger_receipt", {"receipt": "E000001:L2-L2"}
                )
                self.assertFalse(receipt["isError"])
                receipt_payload = json.loads(text_of(receipt))
                self.assertTrue(receipt_payload["ok"])
                self.assertEqual(receipt_payload["excerpt"], "Escalate after 3 tries.")
                self.assertEqual(receipt_payload["line_count"], 2)

                whole = json.loads(
                    text_of(client.call_tool("ledger_receipt", {"receipt": "E000002"}))
                )
                self.assertTrue(whole["ok"])
                self.assertEqual(whole["excerpt"], "Noted.")

                bad_line = client.call_tool(
                    "ledger_receipt", {"receipt": "E000001:L9"}
                )
                self.assertTrue(bad_line["isError"])
                self.assertFalse(json.loads(text_of(bad_line))["ok"])

                malformed = client.call_tool(
                    "ledger_receipt", {"receipt": "not-a-receipt"}
                )
                self.assertTrue(malformed["isError"])
                self.assertIn("malformed", text_of(malformed))

                bad_range = client.call_tool(
                    "ledger_read", {"start_event": 3, "end_event": 1}
                )
                self.assertTrue(bad_range["isError"])

            # The file written through MCP is a normal, valid ledger.
            reopened = Ledger(path)
            self.assertEqual(len(reopened), 2)
            self.assertEqual(reopened.verify(), [])

    def test_two_agents_share_one_ledger_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / ".ravaka" / "ledger.jsonl"
            with MCPClient(path) as goose, MCPClient(path) as pi:
                goose.initialize()
                pi.initialize()

                one = json.loads(
                    text_of(
                        goose.call_tool(
                            "ledger_append", {"kind": "user", "content": "from goose"}
                        )
                    )
                )
                read_by_pi = text_of(pi.call_tool("ledger_read"))
                self.assertIn("[E000001]", read_by_pi)
                self.assertIn("from goose", read_by_pi)

                two = json.loads(
                    text_of(
                        pi.call_tool(
                            "ledger_append",
                            {"kind": "assistant", "content": "from pi"},
                        )
                    )
                )
                self.assertEqual(two["event_id"], "E000002")
                self.assertEqual(two["prev_hash"], one["hash"])
                verify = json.loads(text_of(goose.call_tool("ledger_verify")))
                self.assertTrue(verify["ok"])
                self.assertEqual(verify["events"], 2)

            reopened = Ledger(path)
            self.assertEqual([e.content for e in reopened.events()], ["from goose", "from pi"])
            self.assertEqual(reopened.verify(), [])

    def test_tampering_is_detected_by_tools_and_startup(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "ledger.jsonl"
            with MCPClient(path) as client:
                client.initialize()
                client.call_tool(
                    "ledger_append", {"kind": "user", "content": "original fact"}
                )
                client.call_tool(
                    "ledger_append", {"kind": "assistant", "content": "reply"}
                )

                rows = path.read_text(encoding="utf-8").splitlines()
                data = json.loads(rows[0])
                data["content"] = "edited fact"
                rows[0] = json.dumps(data)
                path.write_text("\n".join(rows) + "\n", encoding="utf-8")

                verify = client.call_tool("ledger_verify")
                self.assertTrue(verify["isError"])
                payload = json.loads(text_of(verify))
                self.assertFalse(payload["ok"])
                self.assertTrue(payload["problems"])
                self.assertIn("E000001", payload["problems"][0])

                read = client.call_tool("ledger_read")
                self.assertTrue(read["isError"])
                self.assertIn("Ledger error", text_of(read))

                append = client.call_tool(
                    "ledger_append", {"kind": "note", "content": "should not extend"}
                )
                self.assertTrue(append["isError"])

            # A fresh server refuses to start against the tampered file.
            result = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "ravaka_ledger.mcp",
                    "--ledger",
                    str(path),
                ],
                input="",
                capture_output=True,
                text=True,
                cwd=str(ROOT),
                timeout=10,
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("cannot open ledger", result.stderr)
            self.assertEqual(result.stdout, "")

    def test_resources_expose_the_ledger(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "ledger.jsonl"
            with MCPClient(path) as client:
                client.initialize()
                empty = client.read_resource("ledger://current")
                self.assertIn("empty", empty["contents"][0]["text"])

                client.call_tool(
                    "ledger_append",
                    {"kind": "note", "content": "line one\nline two"},
                )
                current = client.read_resource("ledger://current")
                self.assertEqual(current["contents"][0]["uri"], "ledger://current")
                self.assertIn("L2: line two", current["contents"][0]["text"])

                event = client.read_resource("ledger://event/E000001")
                self.assertIn("[E000001]", event["contents"][0]["text"])
                self.assertIn("L1: line one", event["contents"][0]["text"])

                missing = client.request(
                    "resources/read", {"uri": "ledger://event/E999999"}
                )
                self.assertEqual(missing["error"]["code"], -32002)


if __name__ == "__main__":
    unittest.main()
