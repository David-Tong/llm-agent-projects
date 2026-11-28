import json
import importlib.util
import sqlite3
import tempfile
from contextlib import closing
import unittest
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "framework"))
from scenario_engine import load_json, run
from skill_runner import run_skill
from event_store import Store

SKILLS = Path(__file__).resolve().parent.parent / "skills"
NORMAL = {
    "kubernetes": {"scheduling": {"scheduling_state": "scheduled"}, "container_exit": {"container_state": "running"}, "readiness": {"readiness_state": "ready"}, "endpoints": {"endpoint_state": "ready_endpoints"}},
    "mongodb": {"connections": {"current": 10, "effective_limit": 100, "risk_ratio": 0.9}, "replica_health": {"replica_state": "healthy"}, "operation_latency": {"latency_ms": 10, "latency_limit_ms": 100}},
    "postgresql": {"connection_pressure": {"connections": 10, "effective_limit": 100, "risk_ratio": 0.9}, "blocking": {"blocked_sessions": 0, "blocked_limit": 0}, "replication": {"replication_state": "healthy"}},
    "oracle": {"availability": {"availability_state": "available"}, "resource_pressure": {"utilization": 10, "effective_limit": 100, "risk_ratio": 0.9}, "blocking": {"blocked_sessions": 0, "blocked_limit": 0}, "data_guard": {"role": "standby", "data_fresh": True, "lag_seconds": 1, "lag_limit_seconds": 10}},
}
ABNORMAL = {
    "kubernetes": {"scheduling": {"scheduling_state": "unschedulable"}, "container_exit": {"container_state": "crash_loop"}, "readiness": {"readiness_state": "not_ready"}, "endpoints": {"endpoint_state": "no_ready_endpoints"}},
    "mongodb": {"connections": {"current": 92, "effective_limit": 100, "risk_ratio": 0.9}, "replica_health": {"replica_state": "unhealthy"}, "operation_latency": {"latency_ms": 120, "latency_limit_ms": 100}},
    "postgresql": {"connection_pressure": {"connections": 92, "effective_limit": 100, "risk_ratio": 0.9}, "blocking": {"blocked_sessions": 2, "blocked_limit": 0}, "replication": {"replication_state": "unhealthy"}},
    "oracle": {"availability": {"availability_state": "unavailable"}, "resource_pressure": {"utilization": 92, "effective_limit": 100, "risk_ratio": 0.9}, "blocking": {"blocked_sessions": 2, "blocked_limit": 0}, "data_guard": {"role": "standby", "data_fresh": True, "lag_seconds": 100, "lag_limit_seconds": 10}},
}


def evaluator_for(name):
    path = SKILLS / (name + "-troubleshooting") / "agent" / "checks.py"
    spec = importlib.util.spec_from_file_location(name + "_test_checks", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.evaluate


class EngineTests(unittest.TestCase):
    def test_every_agent_scenario_and_missing_data(self):
        for name in ("kubernetes", "mongodb", "postgresql", "oracle"):
            folder = SKILLS / (name + "-troubleshooting") / "agent"
            runbook, fixture = load_json(folder / "runbook.json"), load_json(folder / "fixture.json")
            for scenario, steps in runbook["scenarios"].items():
                with self.subTest(skill=name, scenario=scenario):
                    fixture["request"]["scenario"] = scenario
                    fixture["checks"] = {step["id"]: {"start": fixture["request"]["start"], "end": fixture["request"]["end"], "source": "fixture://test", **NORMAL[name][step["id"]]} for step in steps}
                    result = run(runbook, fixture, ":memory:", evaluator_for(name))
                    self.assertEqual((result["state"], result["outcome"]), ("PENDING", "diagnosis_reported"))
                    self.assertTrue(all(c["assessment"] == "refuted" for c in result["checks"]))
                    for step in steps:
                        fixture["checks"][step["id"]].update(ABNORMAL[name][step["id"]])
                    result = run(runbook, fixture, ":memory:", evaluator_for(name))
                    self.assertTrue(all(c["assessment"] == "supported" for c in result["checks"]))
                    fixture["checks"] = {}
                    result = run(runbook, fixture, ":memory:", evaluator_for(name))
                    self.assertEqual((result["state"], result["outcome"]), ("PENDING", "needs_review"))
                    self.assertTrue(all(c["assessment"] == "unknown" for c in result["checks"]))

    def test_authorization_and_incomplete_window(self):
        folder = SKILLS / "postgresql-troubleshooting" / "agent"
        runbook, fixture = load_json(folder / "runbook.json"), load_json(folder / "fixture.json")
        fixture["authorized"] = False
        result = run(runbook, fixture, ":memory:", evaluator_for("postgresql"))
        self.assertEqual((result["state"], result["outcome"]), ("PENDING", "needs_review"))
        self.assertEqual(result["checks"], [])
        fixture["authorized"] = True
        fixture["checks"]["connection_pressure"]["start"] = "2026-01-01T10:10:00Z"
        self.assertEqual(run(runbook, fixture, ":memory:", evaluator_for("postgresql"))["checks"][0]["reason"], "insufficient_window")

    def test_boundaries_and_missing_evidence(self):
        pg = evaluator_for("postgresql")
        self.assertEqual(pg("connection_pressure", {"connections": 90, "effective_limit": 100, "risk_ratio": 0.9})[0], "supported")
        self.assertEqual(pg("connection_pressure", {"connections": 90, "effective_limit": 100})[0], "unknown")
        self.assertEqual(pg("blocking", {"blocked_sessions": 1, "blocked_limit": 0})[0], "supported")
        oracle = evaluator_for("oracle")
        self.assertEqual(oracle("data_guard", {"role": "primary", "data_fresh": True, "lag_seconds": 100, "lag_limit_seconds": 5})[0], "unknown")
        self.assertEqual(oracle("data_guard", {"role": "standby", "data_fresh": False, "lag_seconds": 100, "lag_limit_seconds": 5})[0], "unknown")
        self.assertEqual(oracle("data_guard", {"role": "standby", "data_fresh": True, "lag_seconds": 100, "lag_limit_seconds": 5})[0], "supported")
        self.assertEqual(evaluator_for("kubernetes")("endpoints", {"endpoint_state": "no_ready_endpoints"})[0], "supported")
        self.assertEqual(evaluator_for("mongodb")("operation_latency", {"latency_ms": 120, "latency_limit_ms": 100})[0], "supported")

    def test_each_skill_metadata_dispatches_its_tool(self):
        for name in ("kubernetes", "mongodb", "postgresql", "oracle"):
            with self.subTest(skill=name):
                directory = SKILLS / (name + "-troubleshooting")
                fixture = load_json(directory / "agent" / "fixture.json")
                result = run_skill(fixture["request"], db_path=":memory:", skill_path=directory / "SKILL.md")
                self.assertEqual(result["skill"], name + "-troubleshooting")
                self.assertEqual(result["tool"], "diagnose_" + name)
                self.assertEqual(result["result"]["state"], "PENDING")
                self.assertGreater(len(result["result"]["hypotheses"]), 0)

    def test_all_skills_share_store_and_executor_contract(self):
        with tempfile.TemporaryDirectory() as folder:
            database = Path(folder) / "events.sqlite3"
            names = ("database-connection", "kubernetes", "mongodb", "postgresql", "oracle")
            event_ids = []
            for name in names:
                directory = SKILLS / (name + "-troubleshooting")
                fixture = load_json(directory / "agent" / "fixture.json")
                report = run_skill(fixture["request"], db_path=database, skill_path=directory / "SKILL.md")["result"]
                self.assertEqual(report["state"], "PENDING")
                self.assertIn("hypotheses", report)
                event_ids.append(report["event_id"])
            with closing(sqlite3.connect(database)) as db:
                self.assertEqual(db.execute("SELECT count(*) FROM events").fetchone()[0], len(names))
                self.assertEqual(len(set(event_ids)), len(names))

    def test_old_scenario_database_is_preserved(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "old.sqlite3"
            with closing(sqlite3.connect(path)) as db:
                db.execute("CREATE TABLE events (id TEXT PRIMARY KEY, state TEXT, request TEXT, runbook TEXT)")
                db.execute("INSERT INTO events VALUES ('old', 'PENDING', '{}', '{}')")
                db.commit()
            with self.assertRaisesRegex(ValueError, "use a new database"):
                Store(path)
            with closing(sqlite3.connect(path)) as db:
                self.assertEqual(db.execute("SELECT id FROM events").fetchone()[0], "old")


if __name__ == "__main__":
    unittest.main()
