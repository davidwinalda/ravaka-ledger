import email.message
import json
import tempfile
import time
import unittest
import urllib.error
from pathlib import Path

from ravaka_ledger.agent import Agent, AgentConfig
from ravaka_ledger.context import check_budget, to_messages
from ravaka_ledger.demo import run_demo
from ravaka_ledger.eval import RecallQuestion, normalize
from ravaka_ledger.events import Ledger, LedgerError
from ravaka_ledger.savant import read_dotenv
from ravaka_ledger.rag import BM25, chunk_events
from ravaka_ledger.receipts import parse_receipt, validate_receipt, validate_receipts
from ravaka_ledger.savant import MockSavant, TokenPacer, retry_delay
from ravaka_ledger.tools import ToolError, Workspace


class LedgerTest(unittest.TestCase):
    def test_dotenv_reader(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / ".env"
            path.write_text('SUBQ_API_KEY="abc"\n# comment\nOTHER=1\n', encoding="utf-8")
            self.assertEqual(read_dotenv(path), {"SUBQ_API_KEY": "abc", "OTHER": "1"})

    def test_append_reload_and_chain(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "ledger.jsonl"
            ledger = Ledger.create(path, session_id="test-session")
            first = ledger.append("user", "user", "hello")
            second = ledger.append("observation", "screen", "world")
            self.assertEqual(first.id, "E000001")
            self.assertEqual(second.prev_hash, first.hash)

            reopened = Ledger(path)
            self.assertEqual(len(reopened), 2)
            self.assertEqual(reopened.session_id, "test-session")
            self.assertEqual(reopened.verify(), [])
            self.assertEqual(reopened.get("E000002").content, "world")

    def test_tamper_is_detected(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "ledger.jsonl"
            ledger = Ledger.create(path)
            ledger.append("user", "user", "original")
            ledger.append("assistant", "agent", "reply")
            raw = path.read_text(encoding="utf-8").splitlines()
            data = json.loads(raw[0])
            data["content"] = "tampered"
            raw[0] = json.dumps(data)
            path.write_text("\n".join(raw) + "\n", encoding="utf-8")
            with self.assertRaises(LedgerError):
                Ledger(path)

    def test_create_refuses_existing(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "ledger.jsonl"
            Ledger.create(path)
            with self.assertRaises(LedgerError):
                Ledger.create(path)


class ReceiptTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.ledger = Ledger.create(Path(self.tmp.name) / "ledger.jsonl")
        self.event = self.ledger.append("observation", "workspace", "alpha\nbeta\ngamma")

    def tearDown(self):
        self.tmp.cleanup()

    def test_parse(self):
        self.assertEqual(parse_receipt("E000001").event_id, "E000001")
        self.assertEqual(parse_receipt("E000001:L2-L3").start, 2)
        self.assertIsNone(parse_receipt("nope"))
        self.assertIsNone(parse_receipt("E000001:L5-L2"))

    def test_validate(self):
        check = validate_receipt(parse_receipt(f"{self.event.id}:L2-L3"), self.ledger)
        self.assertTrue(check.ok)
        self.assertEqual(check.excerpt, "beta\ngamma")
        self.assertFalse(validate_receipt(parse_receipt(f"{self.event.id}:L4"), self.ledger).ok)
        self.assertFalse(validate_receipt(parse_receipt("E999999"), self.ledger).ok)

    def test_validate_all_flags_malformed(self):
        checks = validate_receipts([self.event.id, "garbage"], self.ledger)
        self.assertEqual([check.ok for check in checks], [True, False])


class ContextTest(unittest.TestCase):
    def test_prefix_is_stable_when_appending(self):
        with tempfile.TemporaryDirectory() as tmp:
            ledger = Ledger.create(Path(tmp) / "ledger.jsonl")
            ledger.append("user", "user", "one")
            ledger.append("assistant", "agent", "two")
            before = to_messages(ledger.events())
            ledger.append("observation", "workspace", "three")
            after = to_messages(ledger.events())
            self.assertEqual(before, after[: len(before)])

    def test_budget_raises_instead_of_dropping(self):
        messages = [{"role": "user", "content": "x" * 4000}]
        with self.assertRaises(Exception):
            check_budget(messages, max_tokens=10)


class WorkspaceTest(unittest.TestCase):
    def test_path_escape_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            workspace = Workspace(tmp)
            (Path(tmp) / "ok.txt").write_text("fine", encoding="utf-8")
            self.assertEqual(workspace.read_file("ok.txt").output, "fine")
            with self.assertRaises(ToolError):
                workspace.read_file("../outside.txt")

    def test_shell(self):
        with tempfile.TemporaryDirectory() as tmp:
            workspace = Workspace(tmp)
            result = workspace.shell('python3 -c "print(6*7)"')
            self.assertFalse(result.is_error)
            self.assertIn("42", result.output)
            self.assertEqual(result.meta["exit_code"], 0)

    def test_write_then_read(self):
        with tempfile.TemporaryDirectory() as tmp:
            workspace = Workspace(tmp)
            workspace.write_file("nested/file.txt", "a\nb\n")
            self.assertEqual(workspace.read_file("nested/file.txt").output, "a\nb")


class AgentTest(unittest.TestCase):
    def test_finish_rejects_bad_receipts_then_accepts_good_ones(self):
        with tempfile.TemporaryDirectory() as tmp:
            ledger = Ledger.create(Path(tmp) / "ledger.jsonl")
            workspace = Workspace(Path(tmp) / "ws")
            workspace.write_file("note.txt", "hello")

            def call(call_id, name, args):
                return {
                    "tool_calls": [
                        {
                            "id": call_id,
                            "type": "function",
                            "function": {"name": name, "arguments": json.dumps(args)},
                        }
                    ]
                }

            def read(messages, tools):
                return call("c1", "read_file", {"path": "note.txt", "start_line": None, "end_line": None})

            def bad_finish(messages, tools):
                return call("c2", "finish", {"summary": "done", "receipts": ["E999999"]})

            def good_finish(messages, tools):
                receipt = next(e.id for e in ledger.events() if e.kind == "tool_result")
                return call("c3", "finish", {"summary": "done", "receipts": [receipt]})

            agent = Agent(
                ledger,
                MockSavant([read, bad_finish, good_finish]),
                workspace,
                AgentConfig(max_steps=5),
            )
            outcome = agent.run("do the thing")
            self.assertTrue(outcome.finished)
            rejected = [
                event
                for event in ledger.events()
                if event.kind == "tool_result" and "finish was rejected" in event.content
            ]
            self.assertEqual(len(rejected), 1)


class RagTest(unittest.TestCase):
    def test_retrieves_planted_fact(self):
        with tempfile.TemporaryDirectory() as tmp:
            ledger = Ledger.create(Path(tmp) / "ledger.jsonl")
            for index in range(20):
                ledger.append("observation", "workspace", f"filler event {index}\n" * 20)
            target = ledger.append(
                "observation",
                "workspace",
                "the carrier retry window is thirty seven seconds",
            )
            chunks = chunk_events(list(ledger.events()), lines_per_chunk=30, overlap=5)
            hits = BM25(chunks).search("how long is the carrier retry window", k=5)
            self.assertIn(target.id, [chunk.event_id for _, chunk in hits])


class EvalTest(unittest.TestCase):
    def test_numeric_normalization(self):
        question = RecallQuestion("q", "price?", (("99.9",),))
        self.assertEqual(question.score("The total is 99.90."), 1.0)
        self.assertEqual(normalize("RETRY_WINDOW = 37"), "retry_window = 37")

    def test_partial_groups(self):
        question = RecallQuestion("q", "bug?", (("invoice_total",), ("discount",), ("tax",)))
        self.assertAlmostEqual(question.score("invoice_total: applied tax too early"), 2 / 3)


class DemoTest(unittest.TestCase):
    def test_mock_demo_end_to_end(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = run_demo(live=False, runs_dir=tmp, verbose=False)
            self.assertTrue(result["outcome"].finished)
            self.assertTrue(result["report_path"].exists())
            modes = {}
            for answer in result["recall"]:
                modes.setdefault(answer.mode, []).append(answer)
            full = sum(a.score for a in modes["full"]) / len(modes["full"])
            rag = sum(a.score for a in modes["rag"]) / len(modes["rag"])
            self.assertGreater(full, rag)
            self.assertTrue(all(a.error == "" for a in modes["full"]))


class ResumeTest(unittest.TestCase):
    """A session that stops must continue from its ledger, not from memory."""

    def test_agent_continues_an_existing_ledger(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            run_demo(live=False, runs_dir=root, verbose=False)  # builds a workspace
            source = next(root.iterdir()) / "workspace"

            path = root / "resume" / "ledger.jsonl"
            ledger = Ledger.create(path, session_id="resume-session")
            workspace = Workspace(source)
            # Pretend the first attempt died after the goal was recorded.
            ledger.append("user", "user", "half-finished attempt")

            agent = Agent(
                ledger,
                MockSavant(lambda messages, tools: {"content": "still going"}),
                workspace,
                AgentConfig(max_steps=1),
            )
            self.assertEqual(agent.run("goal").steps, 1)
            self.assertEqual(
                [event.kind for event in ledger.events()].count("user"),
                1,
                "the goal must not be appended twice on resume",
            )

    def test_completed_ledger_is_not_rerun(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            run_demo(live=False, runs_dir=root, verbose=False)
            run_dir = next(root.iterdir())
            ledger = Ledger(run_dir / "ledger.jsonl")

            agent = Agent(
                ledger,
                MockSavant(lambda messages, tools: {"content": "still going"}),
                Workspace(run_dir / "workspace"),
            )
            outcome = agent.run("goal")
            self.assertTrue(outcome.finished)
            self.assertEqual(outcome.stop_reason, "already finished")
            self.assertEqual(len(ledger), len(Ledger(run_dir / "ledger.jsonl")))


class PacingTest(unittest.TestCase):
    """One 1M-token ledger per turn means the token-per-minute limit is real."""

    def test_bucket_waits_once_the_minute_is_spent(self):
        # 600k tokens a minute refills at 10k a second, so a 20k request with
        # only 10k left has to wait about a second.
        pacer = TokenPacer(tokens_per_minute=600_000, safety=1.0, verbose=False)
        self.assertEqual(pacer.wait(590_000), 0.0)
        delay = pacer.wait(20_000)
        self.assertGreater(delay, 0.8)
        self.assertLess(delay, 1.4)

    def test_retry_after_header_wins(self):
        headers = email.message.Message()
        headers["Retry-After"] = "7"
        error = urllib.error.HTTPError("url", 429, "too many", headers, None)
        self.assertEqual(retry_delay(error, attempt=0), 7.0)


if __name__ == "__main__":
    unittest.main()
