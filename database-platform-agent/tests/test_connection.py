import copy
import json
import subprocess
import sys
import socket
import tempfile
import unittest
from unittest.mock import Mock
from urllib.error import HTTPError, URLError
from pathlib import Path

PROJECT = Path(__file__).resolve().parent.parent
HERE = PROJECT / "skills" / "database-connection-troubleshooting" / "agent"
FRAMEWORK = PROJECT / "framework"
sys.path[:0] = [str(HERE), str(FRAMEWORK)]
from checks import FixtureTools, Store, execute_check, connection_next_step
from runbook_executor import RunbookExecutor
from tool import diagnose_database_connection
from skill_runner import run_skill
from diagnostic_tools import DiagnosticTools, HttpReadOnlySource


class AgentTests(unittest.TestCase):
    def setUp(self):
        self.fixture = json.loads((HERE / "fixture.json").read_text(encoding="utf-8"))
        self.runbook = json.loads((HERE / "runbook.json").read_text(encoding="utf-8"))
        self.store = Store(":memory:")
        self.addCleanup(self.store.db.close)

    def run_agent(self):
        return self.executor().start(self.fixture["request"], self.runbook)

    def executor(self):
        return RunbookExecutor(self.store, FixtureTools(self.fixture), execute_check, connection_next_step)

    def test_timeout_is_unknown_and_escalates(self):
        report = self.run_agent()
        results = {x["step_id"]: x for x in report["hypotheses"]}
        self.assertEqual((report["state"], report["outcome"]), ("PENDING", "needs_review"))
        self.assertEqual(results["capacity"]["assessment"], "supported")
        self.assertEqual(results["health"]["assessment"], "refuted")
        self.assertEqual(results["network"]["assessment"], "unknown")
        self.assertEqual(results["network"]["execution"], "failed")

    def test_full_evidence_reports_and_resume_is_idempotent(self):
        self.fixture["checks"]["network_path"] = {"start": "2026-01-01T10:00:00Z", "end": "2026-01-01T10:15:00Z", "abnormal": False, "source": "fixture://network/1"}
        agent = self.executor()
        report = agent.start(self.fixture["request"], self.runbook)
        self.assertEqual((report["state"], report["outcome"]), ("PENDING", "diagnosis_reported"))
        self.assertEqual(agent.resume(report["event_id"]), report)
        self.assertEqual(self.store.db.execute("SELECT COUNT(*) FROM checks").fetchone()[0], 3)

    def test_denied_target_runs_no_checks(self):
        self.fixture["authorized"] = False
        report = self.run_agent()
        self.assertEqual((report["state"], report["outcome"]), ("PENDING", "needs_review"))
        self.assertEqual(report["hypotheses"], [])

    def test_invalid_runbook_does_not_create_event_or_run_checks(self):
        for steps in ([], [self.runbook["steps"][0], self.runbook["steps"][0]], [{**self.runbook["steps"][0], "required": False}]):
            with self.subTest(steps=steps), self.assertRaises(ValueError):
                self.executor().start(self.fixture["request"], {**self.runbook, "steps": steps})
        self.assertEqual(self.store.db.execute("SELECT count(*) FROM events").fetchone()[0], 0)

    def test_incomplete_window_cannot_refute(self):
        self.fixture["checks"]["instance_health"]["start"] = "2026-01-01T10:10:00Z"
        report = self.run_agent()
        health = next(x for x in report["hypotheses"] if x["step_id"] == "health")
        self.assertEqual(health["assessment"], "unknown")
        self.assertEqual(health["reason"], "insufficient_window")

    def test_interrupted_run_uses_pinned_runbook(self):
        event_id = self.store.create(self.fixture["request"], copy.deepcopy(self.runbook))
        self.store.transition(event_id, "CHECKING", "simulated interruption")
        report = self.executor().resume(event_id)
        self.assertEqual(report["runbook"]["version"], "1.0.0-demo")
        self.assertEqual(len(report["hypotheses"]), 3)

    def test_legacy_terminal_events_remain_readable(self):
        agent = self.executor()
        report = agent.start(self.fixture["request"], self.runbook)
        self.store.transition(report["event_id"], "ESCALATED", "legacy event")
        resumed = agent.resume(report["event_id"])
        self.assertEqual((resumed["state"], resumed["outcome"]), ("PENDING", "needs_review"))
        self.assertEqual(resumed["hypotheses"], report["hypotheses"])

    def test_skill_tool_calls_agent_with_user_arguments(self):
        report = diagnose_database_connection(self.fixture["request"], db_path=":memory:")
        self.assertEqual(report["request"], self.fixture["request"])
        self.assertEqual((report["state"], report["outcome"]), ("PENDING", "needs_review"))
        self.assertEqual(report["runbook"]["id"], "database-connection-timeout")
        self.assertEqual(len(report["hypotheses"]), 3)

    def test_skill_tool_rejects_missing_or_extra_fields(self):
        with self.assertRaises(ValueError):
            diagnose_database_connection({"target": "orders-db"}, db_path=":memory:")
        with self.assertRaises(ValueError):
            diagnose_database_connection({**self.fixture["request"], "password": "not-accepted"}, db_path=":memory:")

    def test_skill_runner_end_to_end_and_persistence(self):
        with tempfile.TemporaryDirectory() as folder:
            db_path = Path(folder) / "events.sqlite3"
            process = subprocess.run([sys.executable, "-B", str(FRAMEWORK / "skill_runner.py"), "--db", str(db_path)],
                                     input=json.dumps(self.fixture["request"]), text=True, encoding="utf-8",
                                     capture_output=True, check=True)
            response = json.loads(process.stdout)
            self.assertEqual(response["skill"], "database-connection-troubleshooting")
            self.assertEqual(response["tool"], "diagnose_database_connection")
            self.assertEqual((response["result"]["state"], response["result"]["outcome"]), ("PENDING", "needs_review"))
            persisted = Store(db_path)
            _, _, state, checks = persisted.load(response["result"]["event_id"])
            self.assertEqual(state, "PENDING")
            self.assertEqual(checks["network"]["assessment"], "unknown")
            persisted.db.close()

    def test_skill_runner_refuses_unregistered_tool(self):
        with tempfile.TemporaryDirectory() as folder:
            skill = Path(folder) / "SKILL.md"
            skill.write_text("---\nname: database-connection-troubleshooting\ntool: unknown\n---\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "not registered"):
                run_skill(self.fixture["request"], db_path=":memory:", skill_path=skill)

    def test_three_tools_dispatch_to_data_source(self):
        source = Mock()
        source.authorized.return_value = True
        source.fetch.side_effect = lambda name, request: {"name": name}
        tools = DiagnosticTools(source)
        for name in ("instance_health", "connection_capacity", "network_path"):
            self.assertEqual(tools.read(name, self.fixture["request"]), {"name": name})
            source.fetch.assert_called_with(name, self.fixture["request"])
        with self.assertRaises(ValueError):
            tools.read("arbitrary_tool", self.fixture["request"])

    def test_https_source_used_by_full_diagnostic(self):
        fixture = self.fixture
        opener = Mock()
        paths = {"/instance-health": "instance_health", "/connection-capacity": "connection_capacity", "/network-path": "network_path"}
        def open_request(request, timeout):
            from urllib.parse import urlsplit
            key = paths[urlsplit(request.full_url).path]
            data = {**fixture["checks"][key], "target": fixture["target"], "environment": fixture["environment"]}
            response = Mock()
            response.__enter__ = Mock(return_value=response)
            response.__exit__ = Mock(return_value=False)
            response.read.return_value = json.dumps(data).encode("utf-8")
            return response
        opener.open.side_effect = open_request
        source = HttpReadOnlySource("https://diagnostics.example", lambda request: True, opener=opener)
        report = diagnose_database_connection(fixture["request"], db_path=":memory:", source=source)
        self.assertEqual(opener.open.call_count, 3)
        self.assertEqual(report["outcome"], "needs_review")
        self.assertEqual([r["assessment"] for r in report["hypotheses"]], ["refuted", "supported", "unknown"])

    def test_https_source_scope_and_authorization_fail_closed(self):
        opener = Mock()
        source = HttpReadOnlySource("https://diagnostics.example", lambda request: False, opener=opener)
        report = diagnose_database_connection(self.fixture["request"], db_path=":memory:", source=source)
        self.assertEqual(report["outcome"], "needs_review")
        self.assertEqual(report["hypotheses"], [])
        opener.open.assert_not_called()
        with self.assertRaises(ValueError):
            HttpReadOnlySource("http://diagnostics.example", lambda request: True)
        response = Mock()
        response.__enter__ = Mock(return_value=response)
        response.__exit__ = Mock(return_value=False)
        response.read.return_value = b'{"target":"wrong","environment":"demo"}'
        opener.open.return_value = response
        source = HttpReadOnlySource("https://diagnostics.example", lambda request: True, opener=opener)
        self.assertEqual(source.fetch("instance_health", self.fixture["request"]), {"error": "response_scope_mismatch"})

    def test_https_failures_are_unknown_and_never_success(self):
        opener = Mock()
        source = HttpReadOnlySource("https://diagnostics.example", lambda request: True, opener=opener)
        for error, reason in ((URLError(socket.timeout()), "timeout"), (HTTPError("https://diagnostics.example", 403, "denied", {}, None), "authorization_denied")):
            with self.subTest(reason=reason):
                opener.open.side_effect = error
                report = diagnose_database_connection(self.fixture["request"], db_path=":memory:", source=source)
                self.assertTrue(all(item["assessment"] == "unknown" and item["reason"] == reason for item in report["hypotheses"]))
                self.assertEqual(report["outcome"], "needs_review")


if __name__ == "__main__":
    unittest.main()
